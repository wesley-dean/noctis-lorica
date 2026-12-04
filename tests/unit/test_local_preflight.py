"""Exercise phase-local selection, actual configuration and storage checks."""

import json
import tempfile
import unittest
from pathlib import Path

from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.local_preflight import LocalCheck, run_local_preflight
from noctis_lorica.storage_preflight import MARKER_NAME, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class LocalPreflightTests(unittest.TestCase):
    """Verify phase selection and fixed local outcomes with synthetic inputs."""

    def setUp(self) -> None:
        """Prepare actual temporary configuration, workspace and marked root."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "storage"
        self.root.mkdir(mode=0o700)
        self.workspace = self.base / "workspace"
        self.workspace.mkdir(mode=0o700)
        self.location = self.base / "deployment.json"
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings["enabled"] = True
        self.settings["storage"].update(root=str(self.root), workspace_root=str(self.workspace))
        for item in self.settings["instances"]:
            item["configuration"] = {}
        (self.root / MARKER_NAME).write_bytes(storage_marker(self.settings["deployment_id"], STORAGE))
        self.calls = []

    def check_plugins(self, settings: dict, phase: str) -> tuple[LocalCheck, ...]:
        """Record the selected phase without performing any credential lookup.

        :param settings: Effective configuration passed by the use case.
        :param phase: Selected phase.
        :returns: Synthetic local plugin check.
        """
        self.calls.append(phase)
        return (LocalCheck("plugin", True, "synthetic plugin check"),)

    def run_phase(self, phase: str, **kwargs):
        """Write the fixture and invoke the actual local use case."""
        self.location.write_text(json.dumps(self.settings), encoding="utf-8")
        options = {"storage_id": STORAGE, "loader": JsonDeploymentLoader(), "check_plugins": self.check_plugins}
        options.update(kwargs)
        return run_local_preflight(phase, self.location, **options)

    def test_phase_selection_and_workspace(self) -> None:
        """Only scan needs the workspace; storage is checked for every phase."""
        self.workspace.rmdir()
        for phase in ("discovery", "scan", "consume"):
            report = self.run_phase(phase)
            self.assertEqual(report.exit_status, 1 if phase == "scan" else 0)
            self.assertEqual("workspace" in {check.code for check in report.checks}, phase == "scan")
        self.assertEqual(self.calls, ["discovery", "scan", "consume"])
        self.assertEqual(list(self.root.iterdir()), [self.root / MARKER_NAME])

    def test_configuration_failure_stops(self) -> None:
        """Invalid configuration produces a fixed error and no plugin checks."""
        self.settings["schema_version"] = 99
        report = self.run_phase("discovery")
        self.assertEqual(report.exit_status, 3)
        self.assertEqual(len(report.checks), 1)
        self.assertEqual(self.calls, [])
        self.assertNotIn(str(self.base), repr(report))
        with self.assertRaises(ConfigurationError):
            self.run_phase("invalid")

    def test_wrong_storage_and_missing_plugins(self) -> None:
        """Do not report readiness on missing storage or failed plugin checks."""
        report = self.run_phase("consume", storage_id="f5ca3918-ea18-43d3-b5ba-05031525f35a")
        self.assertFalse(report.passed)
        self.assertFalse(next(check for check in report.checks if check.code == "storage").passed)
        report = self.run_phase("scan", check_plugins=lambda *_: ())
        self.assertEqual(report.exit_status, 1)
        self.assertEqual(report.checks[-1].code, "plugins")

    def test_disabled_phase_stops(self) -> None:
        """An empty effective phase is not a successful empty inventory."""
        report = self.run_phase("consume", runtime={"allowed_consumers": []})
        self.assertEqual(report.exit_status, 1)
        self.assertEqual(self.calls, [])
        self.assertEqual([check.code for check in report.checks], ["configuration", "phase_selection"])
        self.settings["enabled"] = False
        self.assertFalse(self.run_phase("scan").passed)
