"""Exercise real inert plugin discovery and phase-specific local prerequisites."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.local_plugin_preflight import preflight_local
from noctis_lorica.storage_preflight import MARKER_NAME, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class LocalPluginPreflightTests(unittest.TestCase):
    """Verify selected contracts and local tools without executing plugins."""

    def setUp(self) -> None:
        """Prepare isolated storage, executable paths and deployment configuration."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "storage"
        self.workspace = self.base / "workspace"
        self.plugins = self.base / "plugins"
        self.tools = self.base / "tools"
        for path in (self.root, self.workspace, self.plugins, self.tools):
            path.mkdir(mode=0o700)
        self.location = self.base / "deployment.json"
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings["enabled"] = True
        self.settings["storage"].update(root=str(self.root), workspace_root=str(self.workspace))
        self.settings["plugins"].update(search_paths=[str(self.plugins)], excluded_roots=[])
        for item in self.settings["instances"]:
            item["configuration"] = {}
        (self.root / MARKER_NAME).write_bytes(storage_marker(self.settings["deployment_id"], STORAGE))

    def install(self, plugin: str, kind: str, capabilities: list[str], tools: list[str]) -> None:
        """Install a synthetic inert manifest and executable that must not run.

        :param plugin: Installed implementation identifier.
        :param kind: Manifest kind.
        :param capabilities: Declared capabilities.
        :param tools: Declared external executable tokens.
        """
        directory = self.plugins / plugin
        directory.mkdir(mode=0o700)
        marker = self.base / "executed"
        executable = directory / "plugin"
        executable.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
        executable.chmod(0o700)
        manifest = {"schema_version": 1, "id": plugin, "name": "Fixture", "version": "1",
                    "type": kind, "contract_version": 1, "entrypoint": "plugin",
                    "capabilities": capabilities, "requirements": {"executables": tools}}
        location = directory / "plugin.json"
        location.write_text(json.dumps(manifest), encoding="utf-8")
        location.chmod(0o600)

    def check(self, phase: str, paths=None):
        """Invoke the actual local composition without binding any credentials."""
        self.location.write_text(json.dumps(self.settings), encoding="utf-8")
        return preflight_local(phase, self.location, storage_id=STORAGE, loader=JsonDeploymentLoader(),
                               executable_paths=(self.tools,) if paths is None else paths)

    def test_only_relevant_bindings_and_no_execution(self) -> None:
        """Consumer absence does not block discovery; scanning needs both kinds."""
        self.install("example-forge", "forge", ["discover_repositories", "resolve_revision", "checkout"], [])
        self.assertTrue(self.check("discovery").passed)
        self.assertFalse(self.check("scan").passed)
        self.assertFalse(self.check("consume").passed)
        self.install("example-scanner", "scanner", ["scan"], [])
        self.assertTrue(self.check("scan").passed)
        self.install("example-consumer", "consumer", ["consume_sarif"], [])
        self.assertTrue(self.check("consume").passed)
        self.assertFalse((self.base / "executed").exists())

    def test_explicit_tool_availability(self) -> None:
        """Reject absent dependencies even when ambient PATH contains the tool."""
        self.install("example-consumer", "consumer", ["consume_sarif"], ["fixture-tool"])
        self.assertFalse(self.check("consume").passed)
        executable = self.tools / "fixture-tool"
        executable.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        executable.chmod(0o700)
        with patch.dict("os.environ", {"PATH": str(self.tools), "NOCTIS_SECRET_DD": "synthetic-secret"}):
            self.assertFalse(self.check("consume", paths=()).passed)
            report = self.check("consume")
        self.assertTrue(report.passed)
        self.assertNotIn("synthetic-secret", repr(report))
        self.assertNotIn(str(self.base), repr(report))
        self.assertFalse((self.base / "executed").exists())

    def test_incompatible_contract_and_invalid_search_path(self) -> None:
        """Reject wrong capabilities and unsuitable dependency search paths."""
        self.install("example-consumer", "consumer", ["other"], [])
        report = self.check("consume")
        self.assertFalse(report.passed)
        self.assertFalse(next(check for check in report.checks if check.code == "plugin_contract").passed)
        report = self.check("consume", paths=(Path("relative"),))
        self.assertFalse(report.passed)
        self.assertEqual(report.checks[-1].code, "executable_paths")
