"""Verify reference MegaLinter configuration without a scanner or network."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import (
    MegaLinterSettingsError, parse_megalinter_settings, resolve_megalinter_settings,
    validate_megalinter_settings,
)
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.preflight_authority import PreflightAuthority

PROJECT = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class MegaLinterConfigurationTests(unittest.TestCase):
    """Exercise closed schema, effective overrides and central-path isolation."""

    def setUp(self) -> None:
        """Prepare fictional operator and repository configuration files."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "workspace"
        self.storage = self.root / "storage"
        self.untrusted = self.root / "source"
        for directory in (self.workspace, self.storage, self.untrusted):
            directory.mkdir(mode=0o700)
        self.central = self.root / "central.yml"
        self.central.write_text("fixture: true\n", encoding="utf-8")
        self.central.chmod(0o600)
        self.local = self.workspace / ".mega-linter.yml"
        self.local.write_text("fixture: false\n", encoding="utf-8")
        self.local.chmod(0o600)
        self.config = {"image": "example/scanner", "tag": "reviewed-tag", "config_path": str(self.central)}
        fixtures = Path(__file__).resolve().parents[2] / "doc"
        self.deployment = json.loads((fixtures / "deployment-v1.multi.json").read_bytes())
        self.deployment["enabled"] = True
        self.deployment["storage"].update(root=str(self.storage), workspace_root=str(self.workspace))
        self.deployment["plugins"]["excluded_roots"] = [str(self.untrusted)]
        for instance in self.deployment["instances"]:
            instance["configuration"] = {}
        self.deployment["instances"][3]["configuration"] = self.config
        self.project = json.loads((fixtures / "project-v1.example.json").read_bytes())
        self.authority = PreflightAuthority({"schema_version": 1, "implementations": {
            "example-scanner": "megalinter"}, "defectdojo_paths": {}, "probes": []}, environment={})

    def selected(self, **kwargs):
        """Resolve through the governed deployment and project configuration layers."""
        validate_deployment(self.deployment, validate_plugin_settings=self.authority.validate_settings)
        effective = resolve_configuration(self.deployment, project=self.project,
                                           expected_project_id=PROJECT, **kwargs)
        return resolve_megalinter_settings(effective, instance_id="scanner-one", plugin_id="example-scanner")

    def test_defaults_and_digest(self) -> None:
        """Retain legacy tag declarations and accept one explicit digest instead."""
        original = copy.deepcopy(self.config)
        parsed = parse_megalinter_settings(self.config)
        self.assertEqual(parsed.image_reference, "example/scanner:reviewed-tag")
        self.assertEqual(parsed.network, "none")
        self.assertEqual(dict(parsed.mounts), {"source": "read-only", "configuration": "read-only",
                                               "reports": "read-write"})
        self.assertEqual((parsed.resources.cpu_count, parsed.resources.memory_mib, parsed.resources.pids_limit),
                         (2, 4096, 256))
        self.assertIsNone(parsed.execution_identity)
        self.assertEqual(self.config, original)
        digest = "sha256:" + "a" * 64
        selected = parse_megalinter_settings({"image": "registry.example:5000/team/scanner",
                                             "digest": digest, "config_path": str(self.central),
                                             "execution_identity": {"uid": 1000, "gid": 1001}})
        self.assertEqual(selected.image_reference, "registry.example:5000/team/scanner@" + digest)
        self.assertEqual((selected.execution_identity.uid, selected.execution_identity.gid), (1000, 1001))
        validate_megalinter_settings(self.config)

    def test_resource_and_image_rejections(self) -> None:
        """Reject ambiguous image selectors and unsupported runtime controls."""
        for change in (
                {"image": "example/scanner:tag"}, {"image": "https://example/scanner"},
                {"image": "-option"}, {"image": "host:99999/scanner"}, {"tag": "latest"},
                {"tag": None}, {"tag": "bad tag"}, {"digest": "sha256:" + "a" * 64},
                {"network": "host"}, {"network": None}, {"privileged": True},
                {"mounts": {"source": "read-write", "configuration": "read-only", "reports": "read-write"}},
                {"mounts": {"docker": "/var/run/docker.sock"}},
                {"resources": {"cpu_count": True, "memory_mib": 4096, "pids_limit": 256}},
                {"resources": {"cpu_count": 1, "memory_mib": 0, "pids_limit": 256}},
                {"resources": {"cpu_count": 1, "memory_mib": 4096}},
                {"execution_identity": {"uid": 0, "gid": 1000}},
                {"execution_identity": {"uid": 1000, "gid": "1000"}},
                {"execution_identity": {"uid": 1000, "gid": 1000, "name": "scanner"}},
                {"timeout_seconds": 600}, {"config_path": "relative.yml"},
                {"config_path": "/etc/../central.yml"}, {"config_path": "/etc//central.yml"}):
            with self.subTest(change=change), self.assertRaises(MegaLinterSettingsError):
                parse_megalinter_settings(dict(self.config, **change))
        for digest in (None, "sha256:" + "0" * 64, "sha256:" + "A" * 64, "sha512:" + "a" * 128):
            value = {"image": self.config["image"], "config_path": self.config["config_path"], "digest": digest}
            with self.subTest(digest=digest), self.assertRaises(MegaLinterSettingsError):
                parse_megalinter_settings(value)

    def test_effective_limits_and_no_repository_override(self) -> None:
        """Only trusted policy resolves execution limits; repository YAML is ignored."""
        self.project["overrides"] = {"workers": 3, "scanners": {"scanner-one": {"timeout_seconds": 400}}}
        selected = self.selected(environment={"NOCTIS_TIMEOUT_SECONDS": "300"}, runtime={"workers": 4})
        self.assertEqual((selected.workers, selected.timeout_seconds), (4, 300))
        self.assertEqual(selected.central_yaml, self.central)
        self.assertEqual(selected.settings.image_reference, "example/scanner:reviewed-tag")
        self.assertNotIn(str(self.central), repr(selected))
        self.project["overrides"]["scanners"]["scanner-one"]["configuration"] = {"config_path": str(self.local)}
        with self.assertRaises(ConfigurationError):
            self.selected()
        self.project["overrides"] = {}
        with self.assertRaises(ConfigurationError):
            self.selected(runtime={"timeout_seconds": 0})
        self.deployment["instances"][3]["enabled"] = False
        with self.assertRaises(MegaLinterSettingsError):
            self.selected()

    def test_central_path_safety(self) -> None:
        """Fail closed for missing, empty, writable, unreadable or aliased files."""
        self.assertEqual(self.selected().central_yaml, self.central)
        for root in (self.workspace, self.storage, self.untrusted):
            forbidden = root / "central.yml"
            forbidden.write_text("fixture: true\n", encoding="utf-8")
            forbidden.chmod(0o600)
            self.config["config_path"] = str(forbidden)
            with self.subTest(root=root), self.assertRaises(MegaLinterSettingsError):
                self.selected()
        self.config["config_path"] = str(self.central)
        for mode in (0o000, 0o666, 0o620):
            self.central.chmod(mode)
            with self.subTest(mode=mode), self.assertRaises(MegaLinterSettingsError):
                self.selected()
        self.central.chmod(0o600)
        alias = self.root / "alias.yaml"
        alias.symlink_to(self.central)
        self.config["config_path"] = str(alias)
        with self.assertRaises(MegaLinterSettingsError):
            self.selected()
        self.config["config_path"] = str(self.central)
        self.central.write_bytes(b"")
        with self.assertRaises(MegaLinterSettingsError):
            self.selected()
        self.central.unlink()
        with self.assertRaises(MegaLinterSettingsError):
            self.selected()
