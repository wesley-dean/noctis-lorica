"""Verify protected snapshot identity and redacted configuration inspection."""

import hashlib
import json
import unittest
from pathlib import Path

from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import (
    ConfigurationSnapshotError, capture_configuration_snapshot, inspect_configuration,
)
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.errors import ConfigurationError

PROJECT = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
SECRET = "synthetic-secret-value"


class ConfigurationSnapshotTests(unittest.TestCase):
    """Exercise deterministic records and explicit safe-data boundaries."""

    def setUp(self) -> None:
        """Load nonsecret published fixtures and independent project identity."""
        root = Path(__file__).resolve().parents[2] / "doc"
        self.deployment = json.loads((root / "deployment-v1.multi.json").read_bytes())
        self.project = json.loads((root / "project-v1.example.json").read_bytes())
        self.base = Path("/etc/noctis")

    @staticmethod
    def validate_plugin(plugin: str, kind: str, settings: dict) -> None:
        """Enforce the exact synthetic nonsecret integration settings contract.

        :param plugin: Synthetic implementation identifier.
        :param kind: Configured plugin kind.
        :param settings: Independent settings copy.
        :raises ValueError: Unexpected fixture content.
        """
        expected = {
            ("example-forge", "forge"): {"server_url": "https://forge.example.invalid"},
            ("example-consumer", "consumer"): {"server_url": "https://consumer.example.invalid", "api_path": "/api/v2/"},
            ("example-scanner", "scanner"): {"image": "example/scanner", "tag": "reviewed-tag",
                                             "config_path": "/etc/noctis/megalinter.yml"},
        }
        if settings != expected.get((plugin, kind)):
            raise ValueError(SECRET)

    def resolve(self, **kwargs):
        """Resolve validated synthetic data without reading ambient credentials.

        :param kwargs: Explicit optional resolver inputs.
        :returns: Effective project configuration.
        """
        validate_deployment(self.deployment, validate_plugin_settings=self.validate_plugin)
        return resolve_configuration(self.deployment, project=self.project, expected_project_id=PROJECT, **kwargs)

    def capture(self, effective, base=None):
        """Capture a protected record through the trusted synthetic schema.

        :param effective: Resolved configuration.
        :param base: Optional alternative resolved base directory.
        :returns: Canonical snapshot and digest.
        """
        return capture_configuration_snapshot(effective, base_directory=self.base if base is None else base,
                                              validate_plugin_settings=self.validate_plugin)

    def test_canonical_record_and_changes(self) -> None:
        """Equivalent member order gives identical bytes; changed inputs do not."""
        effective = self.resolve(environment={"NOCTIS_CREDENTIAL": SECRET})
        first = self.capture(effective)
        self.deployment = json.loads(json.dumps(self.deployment, sort_keys=True))
        second = self.capture(self.resolve())
        self.assertEqual(first, second)
        self.assertEqual(first.sha256, hashlib.sha256(first.record).hexdigest())
        self.assertNotIn(SECRET.encode(), first.record)
        self.assertNotIn("forge-personal", repr(first))
        record = json.loads(first.record)
        self.assertEqual(record["deployment"], effective.settings)
        self.assertEqual(record["project_id"], PROJECT)
        self.assertEqual(record["base_directory"], str(self.base))
        self.assertNotEqual(first.sha256, self.capture(self.resolve(runtime={"workers": 3})).sha256)
        self.assertNotEqual(first.sha256, self.capture(effective, Path("/elsewhere")).sha256)
        self.project["overrides"]["preferred_name"] = "requested"
        self.assertNotEqual(first.sha256, self.capture(self.resolve()).sha256)

    def test_redacted_projection(self) -> None:
        """Show effective policy and limits but omit all opaque metadata."""
        effective = self.resolve(runtime={"workers": 4, "allowed_consumers": []},
                                 environment={"NOCTIS_CREDENTIAL": SECRET})
        result = inspect_configuration(effective, validate_plugin_settings=self.validate_plugin)
        encoded = json.dumps(result)
        for value in (SECRET, "example-deployment", PROJECT, "forge-personal", "consumer-reference",
                      "scanner-one", "example-scanner", "/etc/noctis", "https://forge.example.invalid"):
            self.assertNotIn(value, encoded)
        self.assertTrue(result["redacted"])
        self.assertEqual(result["execution"]["workers"], 4)
        self.assertEqual(result["policy"]["allowed_consumer_count"], 0)
        self.assertEqual(result["instances"][0]["credential_reference_count"], 2)
        self.assertEqual(result["instances"][3]["workers"], 4)
        self.assertFalse(result["instances"][2]["enabled"])

    def test_fail_closed_after_mutation(self) -> None:
        """Reject unvalidated settings, secret fields and inconsistent resolution."""
        effective = self.resolve()
        with self.assertRaises(ConfigurationError):
            capture_configuration_snapshot(effective, base_directory=self.base)
        for mutation in (lambda value: value.settings["instances"][3]["configuration"].update(token=SECRET),
                         lambda value: value.settings["instances"][3]["configuration"].update(config_path=SECRET),
                         lambda value: value.settings["instances"][3]["configuration"].update(config_path=float("nan")),
                         lambda value: value.settings["instances"][3]["configuration"].update(loop=value.settings),
                         lambda value: value.settings["instances"][0].pop("workers"),
                         lambda value: value.settings["instances"][0].update(enabled=True)):
            effective = self.resolve()
            mutation(effective)
            with self.subTest(mutation=mutation), self.assertRaises(ConfigurationError) as caught:
                self.capture(effective)
            self.assertNotIn(SECRET, str(caught.exception))
        with self.assertRaises(ConfigurationSnapshotError):
            self.capture(self.resolve(), Path("relative"))

    def test_disclosure_guard_in_protected_snapshot(self) -> None:
        """Reject known credential values in otherwise valid project metadata."""
        self.project["overrides"]["preferred_name"] = SECRET
        effective = self.resolve()
        with self.assertRaises(ConfigurationSnapshotError) as caught:
            capture_configuration_snapshot(effective, base_directory=self.base,
                                           validate_plugin_settings=self.validate_plugin,
                                           known_credentials=(SECRET,))
        self.assertNotIn(SECRET, str(caught.exception))
        self.project["overrides"] = {}
        snapshot = capture_configuration_snapshot(self.resolve(), base_directory=self.base,
                                                  validate_plugin_settings=self.validate_plugin,
                                                  known_credentials=(SECRET,))
        self.assertNotIn(SECRET.encode(), snapshot.record)
