"""Exercise real independent phase CLI boundaries with offline synthetic providers."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import cli
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.run_header import _hash, build_run_header
from noctis_lorica.run_store import RunStore
from test_managed_discovery import TIME

import test_discovery_runtime
import test_scan_runtime


class PhaseCliTests(unittest.TestCase):
    """Verify parser, real runtime wiring and disclosure-safe phase results."""

    def fixture(self, *, scan=False, partial=False, severe=False, partial_scan=False):
        """Prepare actual protected original state and independent synthetic authority."""
        if scan:
            fixture = test_scan_runtime.ScanRuntimeTests()
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
            fixture.prepare(partial_discovery=partial, severe=severe, partial_scan=partial_scan,
                            multiple=partial_scan)
        else:
            fixture = test_discovery_runtime.DiscoveryRuntimeTests()
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
            if partial:
                fixture.f.f.settings["instances"][0]["accounts"][0]["namespaces"].append("broken")
                fixture.f.value = fixture.f.discovery_selection()
        self.fixture_state = fixture
        self.f = fixture.f
        self.config = self.f.root / "deployment.json"
        self.f.write(self.config, self.f.f.settings)
        return fixture

    def arguments(self):
        """Pin explicit independently selected phase authority and original identity."""
        self.f.build()
        scope = self.f.scope
        command = "scan" if scope.phase == "scan" else "discover"
        argv = [command, "--config", str(self.config),
                "--deployment-id", scope.deployment_id, "--storage-id", scope.storage_id,
                "--registry-id", scope.registry_id, "--run-id", scope.run_id,
                "--authority", str(self.f.authority), "--authority-sha256", _hash(self.f.authority.read_bytes()),
                "--evidence-directory", str(self.f.evidence),
                "--implementation", "example-scanner=megalinter"]
        if scope.header_sha256 is None:
            argv.append("--new-run")
        else:
            argv.extend(("--header-sha256", scope.header_sha256))
        if command == "scan":
            argv.extend(("--supervision-directory", str(self.fixture_state.supervision)))
        return argv

    def invoke(self, argv, *, scan=False):
        """Run actual CLI with explicit fixture-only secret and capture safe output."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch.dict(os.environ, {"NOCTIS_SECRET_PERSONAL": self.f.environment.value,
                                    "UNRELATED_SENTINEL": "not-for-child"}, clear=True),
              patch("noctis_lorica.phase_cli._now", return_value=self.f.now),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                if scan:
                    # Only the external observation producer is simulated.
                    # The actual scan runtime, checkout, scanner and storage run.
                    with patch("noctis_lorica.phase_cli.ProtectedScanSupervisor",
                               return_value=self.fixture_state.supervise) as supervisor:
                        status = cli.main(argv)
                        supervisor.assert_called_once_with(self.fixture_state.supervision)
                else:
                    status = cli.main(argv)
            except SystemExit as error:
                status = error.code
        for value in (stdout.getvalue(), stderr.getvalue()):
            self.assertNotIn(self.f.environment.value, value)
            self.assertNotIn("not-for-child", value)
            self.assertNotIn("Traceback", value)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_new_discovery_and_explicit_pending_run(self):
        """Publish actual original inventory, then separately execute exact pending selection."""
        fixture = self.fixture()
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual((status, stderr), (0, ""))
        document = json.loads(stdout)
        checkpoint = fixture.checkpoint()
        self.assertEqual(document["phase"], "discovery")
        self.assertEqual(document["run_id"], self.f.scope.run_id)
        self.assertEqual(document["status"], "success")
        self.assertEqual(document["checkpoint_sha256"], checkpoint.sha256)
        self.assertEqual(document["header_sha256"], checkpoint.header_sha256)
        self.assertEqual(document["inventory_sha256"], checkpoint.current["discovery_evidence"]["inventory_sha256"])
        self.assertNotIn("observation", document)
        self.assertNotIn("configuration", document)
        self.assertNotIn(str(self.f.identity.root), stdout)
        header = RunStore(self.f.identity, validate_plugin_settings=self.f.f.validate_settings).load(self.f.scope.run_id)
        self.assertEqual(header.document()["configuration"]["snapshot"]["base_directory"], str(self.config.parent))
        fixture.next_run()
        scope = self.f.scope
        original = build_run_header(
            storage_id=self.f.identity.storage_id, created_at=TIME,
            configuration=capture_configuration_snapshot(self.f.f.effective(),
                base_directory=self.config.parent, validate_plugin_settings=self.f.f.validate_settings),
            plugins=capture_run_identity(self.f.registry, deployment_id=scope.deployment_id, run_id=scope.run_id),
            phases=("discovery", "scan", "consume"), inventory_run_id=scope.run_id, inventory_sha256=None,
            validate_plugin_settings=self.f.f.validate_settings)
        RunStore(self.f.identity, validate_plugin_settings=self.f.f.validate_settings).create(original)
        prior = self.f.store.create(CheckpointKey(scope.deployment_id, scope.run_id, "discovery", "phase"),
                                    header_sha256=original.sha256, timestamp=TIME, schema_version=3)
        self.f.scope = replace(scope, header_sha256=original.sha256)
        self.f.value = self.f.discovery_selection()
        self.f.value["selection"]["discovery"].update(
            checkpoint_sha256=prior.sha256, new_run_audit_id=None, new_checkpoint_audit_id=None)
        status, stdout, stderr = self.invoke(self.arguments() + ["--format", "text"])
        self.assertEqual((status, stderr), (0, ""))
        self.assertIn(original.sha256, stdout)
        self.assertEqual(fixture.checkpoint().document()["history"][0], prior.current)

    def test_partial_discovery_has_nonzero_status_and_retained_inventory(self):
        """Return verified useful discovery evidence even when required work failed."""
        self.fixture(partial=True)
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual(status, 1)
        self.assertIn("independent phase work incomplete", stderr)
        document = json.loads(stdout)
        self.assertEqual(document["disposition"], "partial")
        self.assertEqual(document["status"], "failure")
        self.assertEqual(document["checkpoint_state"], "failed")
        self.assertIsNotNone(document["inventory_sha256"])
        self.assertEqual(document["checkpoint_sha256"], self.fixture_state.checkpoint().sha256)

    def test_direct_scan_without_previous_workspace(self):
        """Use original inventory and actual synthetic scanner through independent CLI."""
        fixture = self.fixture(scan=True)
        workspace = self.f.current()["storage"]["workspace_root"]
        self.assertEqual(list(Path(workspace).iterdir()), [])
        status, stdout, stderr = self.invoke(self.arguments(), scan=True)
        self.assertEqual((status, stderr), (0, ""))
        document = json.loads(stdout)
        self.assertEqual(document["phase"], "scan")
        self.assertEqual(document["status"], "success")
        self.assertEqual(document["header_sha256"], self.f.scope.header_sha256)
        self.assertEqual(document["scanner_instance_id"], "scanner-one")
        project, = document["projects"]
        checkpoint = fixture.checkpoint(project["project_id"])
        self.assertEqual(project["checkpoint_sha256"], checkpoint.sha256)
        self.assertEqual(project["outcome"], "complete")
        self.assertEqual(checkpoint.current["scan_evidence"]["analyzers"][0]["findings_count"], 0)
        self.assertEqual(project["generation_id"], checkpoint.current["generation"]["generation_id"])
        self.assertNotIn(workspace, stdout)
        self.assertNotIn("source", project)
        self.assertNotIn("diagnostic_code", project)
        self.assertTrue(any(item["claim"] == "quiescent" for item in fixture.claims))

    def test_complete_severe_finding_and_expected_analyzer_exclusion(self):
        """Complete authorized observation succeeds despite severe findings and expected exclusion."""
        fixture = self.fixture(scan=True, severe=True)
        status, stdout, stderr = self.invoke(self.arguments(), scan=True)
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual((result["status"], result["portfolio_status"]), ("success", "success"))
        project, = result["projects"]
        checkpoint = fixture.checkpoint(project["project_id"])
        analyzers = checkpoint.current["scan_evidence"]["analyzers"]
        self.assertEqual([(row["status"], row["findings_count"]) for row in analyzers],
                         [("complete", 1), ("excluded", None)])
        generation = self.f.identity.root / "reports" / project["project_id"] / self.f.scope.run_id / project["generation_id"]
        report = json.loads((generation / "megalinter-reports" / "sarif" / "REPOSITORY_TRIVY.sarif").read_text())
        self.assertEqual(report["runs"][0]["results"][0]["properties"]["security-severity"], "9.8")
        self.assertNotIn("synthetic severe finding", stdout)
        self.assertNotIn("security-severity", stdout)

    def test_partial_scan_retains_successful_independent_project(self):
        """A failed analyzer and successful independent project yield nonzero JSON status."""
        fixture = self.fixture(scan=True, partial_scan=True)
        status, stdout, stderr = self.invoke(self.arguments(), scan=True)
        self.assertEqual(status, 1)
        self.assertIn("independent phase work incomplete", stderr)
        result = json.loads(stdout)
        self.assertEqual((result["status"], result["portfolio_status"]), ("failure", "failure"))
        self.assertFalse(result["stopped"])
        self.assertEqual({row["outcome"] for row in result["projects"]}, {"local_partial", "complete"})
        self.assertEqual([fixture.checkpoint(row["project_id"]).state for row in fixture.rows],
                         ["failed", "success"])

    def test_unavailable_storage_fails_before_discovery(self):
        """Missing required storage identity is a nonzero configuration failure."""
        self.fixture()
        argv = self.arguments()
        (self.f.identity.root / ".noctis-storage-identity").unlink()
        with patch("noctis_lorica.phase_cli.DiscoveryRuntime") as discovery:
            status, stdout, stderr = self.invoke(argv)
        self.assertEqual((status, stdout), (3, ""))
        self.assertIn("invalid configuration", stderr)
        discovery.assert_not_called()

    def test_scan_preserves_partial_discovery_failure(self):
        """Report complete independent scan but incomplete combined original obligations."""
        self.fixture(scan=True, partial=True)
        status, stdout, stderr = self.invoke(self.arguments(), scan=True)
        self.assertEqual(status, 1)
        self.assertIn("independent phase work incomplete", stderr)
        result = json.loads(stdout)
        self.assertEqual(result["status"], "failure")
        self.assertEqual(result["portfolio_status"], "success")
        self.assertEqual(result["discovery"]["disposition"], "partial")
        self.assertEqual(result["projects"][0]["outcome"], "complete")

    def test_scan_missing_original_evidence_does_not_execute(self):
        """Deny missing original header or inventory, never rediscover."""
        fixture = self.fixture(scan=True)
        argv = self.arguments()
        root = self.f.identity.root / "runs" / self.f.scope.run_id
        header = root / "header.json"
        inventory = root / ("inventory-" + fixture.inventory.attempt_id + ".json")
        for path in (header, inventory):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.unlink()
                status, stdout, stderr = self.invoke(argv, scan=True)
                self.assertEqual((status, stdout), (1, ""))
                self.assertTrue(stderr)
                self.assertEqual(fixture.claims, [])
                path.write_bytes(original)
                path.chmod(0o600)

    def test_explicit_selection_syntax_and_configuration(self):
        """Help and rejected selectors do not invoke any phase runtime."""
        self.fixture()
        argv = self.arguments()
        with (patch("noctis_lorica.phase_cli.DiscoveryRuntime") as discovery,
              patch("noctis_lorica.phase_cli.ScanRuntime") as scan,
              patch("noctis_lorica.consumer_cli.ConsumerRuntime") as consumer):
            for command in ("discover", "scan"):
                status, stdout, stderr = self.invoke([command, "--help"])
                self.assertEqual((status, stderr), (0, ""))
                self.assertIn("--run-id", stdout)
            for changed, expected in (
                (argv[:-1], 2),
                (argv + ["--header-sha256", "a" * 64], 2),
                (argv + ["--implementation", "example-scanner=github"], 3),
                (argv + ["--authority-sha256", "synthetic-secret"], 3),
                (argv + ["--authority", "relative"], 3),
                (argv + ["--credential", "synthetic-secret"], 2),
            ):
                with self.subTest(expected=expected):
                    status, stdout, stderr = self.invoke(changed)
                    self.assertEqual((status, stdout), (expected, ""))
                    self.assertNotIn("synthetic-secret", stderr)
            discovery.assert_not_called()
            scan.assert_not_called()
            consumer.assert_not_called()
