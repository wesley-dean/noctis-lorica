"""Exercise deterministic configuration resolution and deny precedence offline."""

import copy
import json
import unittest
from pathlib import Path

from noctis_lorica.configuration_resolution import ConfigurationResolutionError, resolve_configuration
from noctis_lorica.errors import ConfigurationError

PROJECT = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class ConfigurationResolutionTests(unittest.TestCase):
    """Exercise explicit layers without real credentials or integrations."""

    def setUp(self) -> None:
        """Load synthetic deployment and project documents with enabled deployment."""
        root = Path(__file__).resolve().parents[2] / "doc"
        self.deployment = json.loads((root / "deployment-v1.multi.json").read_bytes())
        self.deployment["enabled"] = True
        self.project = json.loads((root / "project-v1.example.json").read_bytes())

    def resolve(self, **kwargs) -> dict:
        """Resolve the independently selected synthetic project.

        :param kwargs: Optional explicit environment/runtime override layers.
        :returns: Resolved deployment settings.
        """
        return resolve_configuration(self.deployment, project=self.project,
                                     expected_project_id=PROJECT, **kwargs).settings

    def test_numeric_precedence_and_inheritance(self) -> None:
        """Use the highest present numeric layer and inherit changed defaults."""
        self.assertEqual(self.resolve()["instances"][3]["timeout_seconds"], 900)
        self.project["overrides"] = {"timeout_seconds": 500, "scanners": {"scanner-one": {"timeout_seconds": 400}}}
        for env, runtime, expected in (({}, {}, 400), ({"NOCTIS_TIMEOUT_SECONDS": "300"}, {}, 300),
                                        ({"NOCTIS_TIMEOUT_SECONDS": "300"}, {"timeout_seconds": 200}, 200)):
            with self.subTest(expected=expected):
                self.assertEqual(self.resolve(environment=env, runtime=runtime)["instances"][3]["timeout_seconds"], expected)
        self.project["overrides"] = {}
        self.deployment["execution"]["workers"] = 5
        self.assertEqual(self.resolve()["instances"][0]["workers"], 5)
        self.assertEqual(self.resolve()["instances"][2]["workers"], 1)

    def test_disable_cannot_be_overridden(self) -> None:
        """Apply deployment, project, instance and environment denials monotonically."""
        self.deployment["enabled"] = False
        self.project["overrides"] = {"enabled": True}
        value = self.resolve(environment={"NOCTIS_ENABLED": "true"}, runtime={"enabled": True})
        self.assertFalse(value["enabled"])
        self.assertFalse(any(item["enabled"] for item in value["instances"]))
        self.deployment["enabled"] = True
        self.assertFalse(self.resolve(environment={"NOCTIS_ENABLED": "false"}, runtime={"enabled": True})["enabled"])
        self.project["overrides"] = {"enabled": False}
        self.assertFalse(self.resolve(runtime={"enabled": True})["enabled"])
        self.project["overrides"] = {"scanners": {"scanner-one": {"enabled": True}}}
        self.deployment["instances"][3]["enabled"] = False
        self.assertFalse(self.resolve()["instances"][3]["enabled"])
        self.assertFalse(self.resolve()["instances"][1]["enabled"])

    def test_consumer_lists_and_discovery_scope(self) -> None:
        """Replace rather than union lists, preserving all prior authorization denials."""
        another = dict(self.deployment["instances"][2], id="consumer-two")
        self.deployment["instances"].append(another)
        self.deployment["policy"]["allowed_consumers"] = ["consumer-one", "consumer-two"]
        value = self.resolve(runtime={"allowed_consumers": ["consumer-two", "consumer-one"]})
        self.assertEqual(value["policy"]["allowed_consumers"], ["consumer-two", "consumer-one"])
        value = self.resolve(environment={"NOCTIS_ALLOWED_CONSUMERS": "[]"},
                             runtime={"allowed_consumers": ["consumer-one"], "include_forks": True})
        self.assertEqual(value["policy"]["allowed_consumers"], [])
        self.assertFalse(value["instances"][2]["enabled"])
        self.assertFalse(value["policy"]["include_forks"])
        self.assertEqual(value["instances"][0]["accounts"], self.deployment["instances"][0]["accounts"])
        self.deployment["policy"]["allowed_consumers"] = ["consumer-one"]
        value = self.resolve(runtime={"allowed_consumers": ["consumer-two"]})
        self.assertEqual(value["policy"]["allowed_consumers"], [])
        self.assertFalse(value["instances"][-1]["enabled"])

    def test_invalid_overrides(self) -> None:
        """Reject explicit null, empty scalar, invalid list and unknown field values."""
        for env in ({"NOCTIS_ENABLED": ""}, {"NOCTIS_WORKERS": "0"}, {"NOCTIS_WORKERS": "01"},
                    {"NOCTIS_ALLOWED_CONSUMERS": "null"}, {"NOCTIS_ALLOWED_CONSUMERS": "[[]]"},
                    {"NOCTIS_ALLOWED_CONSUMERS": "[\"sentinel\"]"}):
            with self.subTest(env=env), self.assertRaises(ConfigurationResolutionError) as caught:
                self.resolve(environment=env)
            self.assertNotIn("sentinel", str(caught.exception))
        for runtime in ({"enabled": None}, {"workers": True}, {"timeout_seconds": 86401},
                        {"allowed_consumers": ["consumer-one", "consumer-one"]}, {"credential_id": "sentinel"},
                        {"include_private": "false"}):
            with self.subTest(runtime=runtime), self.assertRaises(ConfigurationResolutionError) as caught:
                self.resolve(runtime=runtime)
            self.assertNotIn("sentinel", str(caught.exception))

    def test_fresh_results_and_explicit_context(self) -> None:
        """Do not mutate inputs or consult unrelated environment values."""
        self.project["overrides"] = {"preferred_name": "requested-name"}
        before = copy.deepcopy((self.deployment, self.project))
        result = resolve_configuration(self.deployment, project=self.project, expected_project_id=PROJECT,
                                       environment={"UNRELATED_TOKEN": "sentinel"})
        self.assertEqual(result.preferred_name, "requested-name")
        self.assertEqual(result.project_id, PROJECT)
        self.assertNotIn("requested-name", repr(result))
        self.assertNotIn("sentinel", str(result.settings))
        result.settings["instances"][3]["configuration"].clear()
        self.assertEqual((self.deployment, self.project), before)
        self.assertIsNone(resolve_configuration(self.deployment).project_id)
        with self.assertRaises(ConfigurationError):
            resolve_configuration(self.deployment, project=self.project)
        with self.assertRaises(ConfigurationError):
            resolve_configuration(self.deployment, project=self.project,
                                  expected_project_id="f5ca3918-ea18-43d3-b5ba-05031525f35a")
