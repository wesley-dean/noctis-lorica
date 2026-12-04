"""Verify decoded project and bootstrap settings using synthetic identities."""

import copy
import json
import unittest
from pathlib import Path

from noctis_lorica.project_configuration import (
    ProjectConfigurationError, validate_bootstrap_mappings, validate_project_settings,
)

PROJECT = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class ProjectConfigurationTests(unittest.TestCase):
    """Exercise identity ownership, references and closed override shapes."""

    def setUp(self) -> None:
        """Read the published deployment, project and bootstrap examples."""
        root = Path(__file__).resolve().parents[2] / "doc"
        self.deployment = json.loads((root / "deployment-v1.multi.json").read_bytes())
        self.project = json.loads((root / "project-v1.example.json").read_bytes())
        self.bootstrap = json.loads((root / "bootstrap-v1.example.json").read_bytes())

    def validate_project(self, value: dict) -> None:
        """Check settings against independent synthetic identity context.

        :param value: Project settings document.
        """
        validate_project_settings(value, deployment=self.deployment, expected_project_id=PROJECT)

    def validate_bootstrap(self, value: dict) -> None:
        """Check bootstrap mapping settings against the deployment fixture.

        :param value: Bootstrap mapping document.
        """
        validate_bootstrap_mappings(value, deployment=self.deployment)

    def test_examples_and_inheritance(self) -> None:
        """Accept an empty inherited skeleton and unchanged explicit overrides."""
        original = copy.deepcopy(self.project)
        self.validate_project(self.project)
        self.assertEqual(self.project, original)
        self.project["overrides"] = {
            "enabled": False, "workers": 1, "preferred_name": "example",
            "scanners": {"scanner-one": {"timeout_seconds": 300}},
            "consumers": {"consumer-one": {"enabled": False}},
        }
        original = copy.deepcopy(self.project)
        self.validate_project(self.project)
        self.assertEqual(self.project, original)
        self.assertEqual(self.deployment["instances"][3]["configuration"]["config_path"],
                         "/etc/noctis/megalinter.yml")

    def test_project_ownership_and_version(self) -> None:
        """Reject malformed, nil, foreign and noncanonical UUIDs and versions."""
        for invalid in (None, "sentinel", PROJECT.upper(), "00000000-0000-0000-0000-000000000000",
                        "f5ca3918-ea18-43d3-b5ba-05031525f35a"):
            with self.subTest(invalid=invalid), self.assertRaises(ProjectConfigurationError):
                self.validate_project(dict(self.project, project_id=invalid))
        for version in (True, 1.0, 2, None):
            with self.subTest(version=version), self.assertRaises(ProjectConfigurationError):
                self.validate_project(dict(self.project, schema_version=version))
        with self.assertRaisesRegex(ProjectConfigurationError, "deployment mismatch"):
            self.validate_project(dict(self.project, deployment_id="other-deployment"))

    def test_closed_identity_and_settings_boundary(self) -> None:
        """Prevent registry binding, credential or central configuration replacement."""
        for field in ("native_id", "forge_instance_id", "allocated_name", "lifecycle", "bindings"):
            with self.subTest(field=field), self.assertRaises(ProjectConfigurationError):
                self.validate_project(dict(self.project, **{field: "sentinel"}))
        for override in ({"project_id": PROJECT}, {"credential_id": "sentinel"},
                         {"scanners": {"scanner-one": {"configuration": {"config_path": "other.yml"}}}},
                         {"consumers": {"consumer-one": {"credential_id": "sentinel"}}}):
            with self.subTest(override=override), self.assertRaises(ProjectConfigurationError) as caught:
                self.validate_project(dict(self.project, overrides=override))
            self.assertNotIn("sentinel", str(caught.exception))

    def test_invalid_instance_references_and_limits(self) -> None:
        """Reject wrong kinds, missing instances, malformed maps and explicit nulls."""
        invalid = ({"scanners": {"consumer-one": {}}}, {"consumers": {"missing": {}}},
                   {"scanners": []}, {"scanners": {"scanner-one": None}},
                   {"workers": True}, {"workers": 257}, {"enabled": None},
                   {"timeout_seconds": 86401}, {"preferred_name": " bad "},
                   {"scanners": {"scanner-one": {"enabled": "false"}}})
        for override in invalid:
            with self.subTest(override=override), self.assertRaises(ProjectConfigurationError):
                self.validate_project(dict(self.project, overrides=override))

    def test_bootstrap_composite_identity(self) -> None:
        """Accept equal native IDs across distinct installations without mutation."""
        original = copy.deepcopy(self.bootstrap)
        self.validate_bootstrap(self.bootstrap)
        self.assertEqual(self.bootstrap, original)
        self.validate_bootstrap(dict(self.bootstrap, mappings=[]))

    def test_bootstrap_invalid_mappings(self) -> None:
        """Reject duplicate identities, explicit name conflicts and unknown installations."""
        first, second = self.bootstrap["mappings"]
        for mappings in ([first, dict(first, preferred_name="other")],
                         [first, dict(second, preferred_name=first["preferred_name"])],
                         [dict(first, forge_instance_id="forge-one")],
                         [dict(first, forge_instance_id="missing")],
                         [dict(first, native_id=1)], [dict(first, native_id="")],
                         [dict(first, preferred_name="\nsecret-sentinel")],
                         [dict(first, project_id=PROJECT)], None):
            with self.subTest(mappings=mappings), self.assertRaises(ProjectConfigurationError) as caught:
                self.validate_bootstrap(dict(self.bootstrap, mappings=mappings))
            self.assertNotIn("secret-sentinel", str(caught.exception))
        with self.assertRaisesRegex(ProjectConfigurationError, "deployment mismatch"):
            self.validate_bootstrap(dict(self.bootstrap, deployment_id="other-deployment"))
        with self.assertRaises(ProjectConfigurationError):
            self.validate_bootstrap(dict(self.bootstrap, schema_version=2))
