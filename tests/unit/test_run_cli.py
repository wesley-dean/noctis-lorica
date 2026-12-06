"""Exercise complete-run CLI and explicit original-phase resume without live integrations."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from noctis_lorica import cli
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.run_cli import ProtectedRunControl
from noctis_lorica.run_header import _canonical, _hash, new_run_id
from noctis_lorica.run_orchestration import PhaseSelection
import test_consumer_cli
import test_phase_cli
import test_run_orchestration


class RunCliTests(unittest.TestCase):
    """Use actual application composition and separately tested protected control records."""

    def fixture(self, *, partial=False):
        """Prepare actual offline new-run fixture and explicit configuration."""
        self.f = test_run_orchestration.RunOrchestrationTests()
        self.f.prepare(partial=partial)
        self.addCleanup(self.f.doCleanups)
        f = self.f.f
        self.config = f.root / "deployment.json"
        f.write(self.config, f.f.settings)
        self.control = f.root / "run-control"
        self.control.mkdir(mode=0o700)
        scope = self.f.new_scope
        return ["run", "--config", str(self.config), "--deployment-id", scope.deployment_id,
                "--storage-id", scope.storage_id, "--registry-id", scope.registry_id,
                "--run-id", scope.run_id, "--scanner", "scanner-one", "--consumer", "dd",
                "--authority", str(self.f.discovery.authority_path),
                "--authority-sha256", self.f.discovery.authority_sha256,
                "--evidence-directory", str(self.f.discovery.evidence_directory),
                "--control-directory", str(self.control), "--controller-id", "fixture-controller",
                "--supervision-directory", str(self.f.fixture.supervision),
                "--implementation", "example-scanner=megalinter"]

    def invoke(self, argv):
        """Capture safe CLI results with only the selected fictional credential."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch.dict(os.environ, {"NOCTIS_SECRET_PERSONAL": "synthetic-value-first-one-personal"}, clear=True),
              patch("noctis_lorica.run_cli._now", return_value=datetime(2026, 12, 5, 21, tzinfo=timezone.utc)),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                status = cli.main(argv)
            except SystemExit as error:
                status = error.code
        self.assertNotIn("synthetic-value-first-one-personal", stdout.getvalue())
        self.assertNotIn("synthetic-value-first-one-personal", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())
        return status, stdout.getvalue(), stderr.getvalue()

    def run_with_fixture_controls(self, argv):
        """Use actual orchestrator with synthetic issuer and delivery application port."""
        f = self.f
        control = SimpleNamespace(protected=lambda: not f.lost,
            authorize_run=lambda header: header.run_id == f.new_scope.run_id,
            authorize_inventory=lambda header, attempt: header.run_id == f.new_scope.run_id,
            authorize_generation=lambda header, generation: header.run_id == generation.run_id == f.new_scope.run_id,
            handoff=f.handoff, select_scan=f.select_scan, select_consumer=f.select_consumer,
            verify_plan=lambda *_: True)
        with (patch("noctis_lorica.run_cli.ProtectedRunControl", return_value=control),
              patch("noctis_lorica.run_cli.ProtectedScanSupervisor", return_value=f.fixture.supervise),
              patch("noctis_lorica.run_orchestration.ConsumerRuntime", side_effect=f.deliver)):
            return self.invoke(argv)

    def test_complete_new_run_cli(self):
        """Execute actual new run and return safe complete evidence."""
        argv = self.fixture()
        status, stdout, stderr = self.run_with_fixture_controls(argv)
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(result["run_id"], self.f.new_scope.run_id)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["summary"]["checkpoint_counts"]["success"], 3)
        self.assertNotIn(str(self.f.f.identity.root), stdout)

    def test_partial_run_retains_failure_status(self):
        """A complete independent delivery does not erase earlier scan failure."""
        argv = self.fixture(partial=True)
        status, stdout, stderr = self.run_with_fixture_controls(argv)
        self.assertEqual(status, 1)
        self.assertIn("complete run incomplete", stderr)
        result = json.loads(stdout)
        self.assertEqual((result["status"], result["scan_status"], result["consumer_status"]),
                         ("failure", "failure", "success"))
        self.assertEqual(result["summary"]["scan_checkpoint_counts"]["failed"], 1)
        self.assertGreater(result["summary"]["delivery_checkpoint_counts"]["success"], 0)

    def test_missing_control_and_invalid_phase_range(self):
        """An empty protected control directory grants no work; invalid selectors fail."""
        argv = self.fixture()
        status, stdout, stderr = self.invoke(argv)
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(stdout)["discovery_status"], "not_started")
        self.assertFalse((self.f.f.identity.root / "runs" / self.f.new_scope.run_id).exists())
        for invalid in (["resume"], ["resume", "scan", "consume"],
                        ["resume", "discover", "--new-run"], argv + ["--force"],
                        argv[:argv.index("--run-id")] + argv[argv.index("--run-id") + 2:]):
            with self.subTest(invalid=invalid[:3]):
                status, stdout, stderr = self.invoke(invalid)
                self.assertEqual((status, stdout), (2, ""))
                self.assertTrue(stderr)

    def test_explicit_scan_resume(self):
        """Use original inventory and actual selected scan through the existing phase port."""
        f = test_phase_cli.PhaseCliTests()
        self.addCleanup(f.doCleanups)
        f.fixture(scan=True)
        status, stdout, stderr = f.invoke(["resume", *f.arguments()], scan=True)
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["phase"], "scan")

    def test_consume_only_resume_never_repeats_success(self):
        """Use the actual native consumer fixture and retain confirmed original work."""
        f = test_consumer_cli.ConsumeCliTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        status, stdout, stderr = f.invoke(["resume", *f.arguments()])
        self.assertEqual((status, stderr), (0, ""))
        checkpoint = f.f.store.load(f.fixture.work.unit.key)
        f.e.value["streams"][0].update(checkpoint_sha256=checkpoint.sha256, native_test_id=30)
        f.f.f.connection.request.reset_mock()
        status, stdout, stderr = f.invoke(["resume", *f.arguments()])
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["streams"][0]["checkpoint_sha256"], checkpoint.sha256)
        f.f.f.connection.request.assert_not_called()


class ProtectedRunControlTests(unittest.TestCase):
    """Exercise actual local protected query-keyed record selection."""

    def setUp(self):
        """Select a protected independent directory and fixed original scope."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name).resolve()
        self.scope = PhaseScope("deployment", new_run_id(), new_run_id(), new_run_id(), "discovery", None)
        self.control = ProtectedRunControl(self.directory, scope=self.scope, scanner="scanner",
            consumer="dd", controller="controller", discovery_digest="a" * 64,
            runtime_roots=(), clock=lambda: datetime(2026, 12, 5, 21, tzinfo=timezone.utc))

    def publish(self, claim, detail, selection=None, **changes):
        """Publish independently selected fictional record for exact query."""
        query = {"scope": asdict(self.scope), "scanner": "scanner", "consumer": "dd",
                 "controller_id": "controller", "discovery_authority_sha256": "a" * 64,
                 "claim": claim, "detail": detail}
        record = {"schema_version": 1, "query": query, "record_id": "fixture",
                  "observed_at": "2026-12-05T21:00:00Z", "expires_at": "2026-12-05T21:04:00Z",
                  "established": True, "selection": selection}
        record.update(changes)
        path = self.directory / (_hash(_canonical(query)) + ".json")
        path.write_bytes(_canonical(record))
        path.chmod(0o600)
        return path

    def test_exact_current_protection_and_selection(self):
        """Reject missing, stale, long-lived, changed or unprotected observations."""
        self.assertFalse(self.control.protected())
        path = self.publish("protection", None)
        self.assertTrue(self.control.protected())
        path.chmod(0o666)
        self.assertFalse(self.control.protected())
        self.publish("protection", None, expires_at="2026-12-05T21:06:00Z")
        self.assertFalse(self.control.protected())
        self.publish("protection", None, observed_at="2026-12-05T20:55:00Z",
                     expires_at="2026-12-05T20:59:00Z")
        self.assertFalse(self.control.protected())
        self.publish("protection", None, established=False)
        self.assertFalse(self.control.protected())
        self.publish("protection", None)
        self.assertTrue(self.control.protected())
        header = SimpleNamespace(deployment_id=self.scope.deployment_id,
            storage_id=self.scope.storage_id, run_id=self.scope.run_id, sha256="b" * 64)
        evidence = SimpleNamespace(header=header, inventory=None, checkpoints=(), manifests=())
        detail = {"phase": "scan", "evidence": {"header_sha256": header.sha256,
                  "inventory_sha256": None, "checkpoints": [], "manifests": []},
                  "offers_sha256": _hash(_canonical([]))}
        selection = {"authority_path": "/independent/authority.json",
                     "authority_sha256": "c" * 64, "evidence_directory": "/independent/evidence"}
        self.publish("handoff", detail, selection)
        self.assertTrue(self.control.handoff("scan", evidence, ()))
        scan_scope = PhaseScope(self.scope.deployment_id, self.scope.storage_id, self.scope.registry_id,
                                self.scope.run_id, "scan", header.sha256)
        self.assertEqual(self.control.select_scan(scan_scope, evidence),
            PhaseSelection(Path(selection["authority_path"]), selection["authority_sha256"],
                           Path(selection["evidence_directory"])))
        self.publish("handoff", detail, dict(selection, authority_sha256="d" * 64))
        self.assertFalse(self.control.handoff("scan", evidence, ()))
        self.assertFalse(self.control.authorize_run(header))
        self.publish("read_run", {"header_sha256": header.sha256})
        self.assertTrue(self.control.authorize_run(header))
