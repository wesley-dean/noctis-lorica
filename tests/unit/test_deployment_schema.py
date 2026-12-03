"""Verify the decoded deployment contract with synthetic settings only."""

import json
import unittest
from pathlib import Path

from noctis_lorica.deployment_schema import (
    DeploymentCompatibilityError, DeploymentSchemaError, validate_deployment,
)


class DeploymentSchemaTests(unittest.TestCase):
    """Exercise version, identities, references and plugin validation boundaries."""

    def fixture(self, name: str = "multi") -> dict:
        """Load a fresh published configuration fixture.

        :param name: Minimal or multi-instance fixture suffix.
        :returns: Decoded fixture.
        """
        root = Path(__file__).resolve().parents[2]
        return json.loads((root / f"doc/deployment-v1.{name}.json").read_bytes())

    @staticmethod
    def synthetic_validator(plugin: str, kind: str, settings: dict) -> None:
        """Represent a trusted test-only plugin schema, not an actual integration.

        :param plugin: Fixture implementation ID.
        :param kind: Fixture kind.
        :param settings: Independent copy of settings.
        :raises ValueError: Unexpected synthetic settings.
        """
        expected = {
            ("example-forge", "forge"): {"server_url": "https://forge.example.invalid"},
            ("example-scanner", "scanner"): {"image": "example/scanner", "tag": "reviewed-tag",
                                            "config_path": "/etc/noctis/megalinter.yml"},
            ("example-consumer", "consumer"): {"server_url": "https://consumer.example.invalid",
                                              "api_path": "/api/v2/"},
        }
        if settings != expected.get((plugin, kind)):
            raise ValueError("invalid synthetic settings")

    def validate(self, value: dict) -> None:
        """Validate a fixture with its explicit synthetic collaborator.

        :param value: Synthetic decoded deployment.
        """
        validate_deployment(value, validate_plugin_settings=self.synthetic_validator)

    def test_published_examples(self) -> None:
        """Accept minimal and multi-instance examples without changing input."""
        validate_deployment(self.fixture("minimal"))
        fixture = self.fixture()
        self.validate(fixture)
        self.assertEqual(fixture, self.fixture())

    def test_versions_and_required_fields(self) -> None:
        """Reject unsupported versions, invalid representations and missing fields."""
        value = self.fixture("minimal")
        for version in (2, 999):
            with self.assertRaises(DeploymentCompatibilityError):
                validate_deployment(dict(value, schema_version=version))
        for version in (True, 1.0, "1", 0, None):
            with self.assertRaises(DeploymentSchemaError):
                validate_deployment(dict(value, schema_version=version))
        for key in value:
            with self.subTest(key=key), self.assertRaises(DeploymentSchemaError):
                validate_deployment({k: v for k, v in value.items() if k != key})
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(dict(value, extra=True))

    def test_duplicates_and_destination_references(self) -> None:
        """Reject duplicate identities across kinds and unknown approved consumers."""
        for index, field, other in ((1, "id", "forge-one"),
                                    (0, "forge_instance_id", "installation-two")):
            value = self.fixture()
            value["instances"][index][field] = other
            with self.assertRaises(DeploymentSchemaError):
                self.validate(value)
        value = self.fixture()
        value["policy"]["allowed_consumers"] = ["forge-one"]
        with self.assertRaises(DeploymentSchemaError):
            self.validate(value)

    def test_accounts_and_credentials(self) -> None:
        """Reject bad account scopes, duplicate accounts and invalid credential IDs."""
        for field, invalid in (("credential_id", "Bearer synthetic-secret"),
                               ("namespaces", ["*"]), ("namespaces", []),
                               ("namespaces", ["org/../other"])):
            value = self.fixture()
            value["instances"][0]["accounts"][0][field] = invalid
            with self.subTest(field=field), self.assertRaises(DeploymentSchemaError) as error:
                self.validate(value)
            self.assertNotIn("synthetic-secret", str(error.exception))
        value = self.fixture()
        accounts = value["instances"][0]["accounts"]
        accounts.append(dict(accounts[0]))
        with self.assertRaises(DeploymentSchemaError):
            self.validate(value)
        value = self.fixture()
        value["instances"][2]["credential_id"] = "invalid credential value"
        with self.assertRaises(DeploymentSchemaError):
            self.validate(value)

    def test_plugin_settings_fail_closed(self) -> None:
        """Require an explicit validator and reject conventional secret fields."""
        with self.assertRaisesRegex(DeploymentSchemaError, "validation required"):
            validate_deployment(self.fixture())
        value = self.fixture()
        value["instances"][0]["configuration"]["nested"] = [{"Access-Token": "synthetic-secret"}]
        with self.assertRaisesRegex(DeploymentSchemaError, "prohibited"):
            validate_deployment(value, validate_plugin_settings=lambda *args: None)
        value = self.fixture()
        value["instances"][0]["configuration"]["server_url"] = "https://user:synthetic-secret@example.invalid"
        with self.assertRaises(DeploymentSchemaError) as error:
            self.validate(value)
        self.assertNotIn("synthetic-secret", str(error.exception))

    def test_storage_and_plugin_roots(self) -> None:
        """Reject lexical overlap, unsafe paths and missing search roots."""
        for paths in (["/"], ["relative"], ["/opt/../unsafe"], [],
                      ["/var/lib/noctis/data/plugins"], ["/opt/plugins", "/opt/plugins/child"]):
            value = self.fixture("minimal")
            value["plugins"]["search_paths"] = paths
            with self.subTest(paths=paths), self.assertRaises(DeploymentSchemaError):
                validate_deployment(value)
        value = self.fixture("minimal")
        value["storage"]["workspace_root"] = value["storage"]["root"]
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(value)

    def test_limits_and_inheritance_shape(self) -> None:
        """Accept absent overrides and explicit false, reject null and invalid limits."""
        value = self.fixture()
        value["enabled"] = False
        value["instances"][0]["enabled"] = False
        self.validate(value)
        for bad in (None, True, 0, 86401, 1.0):
            value = self.fixture()
            value["instances"][0]["timeout_seconds"] = bad
            with self.assertRaises(DeploymentSchemaError):
                self.validate(value)

    def test_plugin_validator_cannot_mutate_input(self) -> None:
        """Pass independent copies to a collaborator after core validation."""
        value = self.fixture()
        validate_deployment(value, validate_plugin_settings=lambda plugin, kind, settings: settings.clear())
        self.assertEqual(value, self.fixture())
