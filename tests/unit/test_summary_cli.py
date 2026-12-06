"""Exercise historical run summary CLI against real protected durable evidence."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import cli
from noctis_lorica.run_header import _hash, new_run_id
from noctis_lorica.run_summary import SummaryExpectation
import test_resume_evidence


class SummaryCliTests(unittest.TestCase):
    """Verify safe independent administrative output and presentation-only filters."""

    def fixture(self, cls):
        """Prepare an existing protected original run and separate issuer directory."""
        self.f = cls()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name).resolve() / "summary.json"
        self.scope = {"deployment_id": self.f.header.deployment_id,
                      "storage_id": self.f.identity.storage_id,
                      "run_id": self.f.header.run_id, "header_sha256": self.f.header.sha256}
        self.selection = {"schema_version": 1, "scope": self.scope,
                          "issued_at": "2026-12-05T20:00:00Z",
                          "expires_at": "2026-12-06T00:00:00Z",
                          "historical_headers": {}, "inventory": None,
                          "expected_coverage": True, "expected": []}
        return self.f

    def arguments(self, expected=None):
        """Select exact independently supplied evidence and its raw digest."""
        if expected is not None:
            self.selection["expected"] = [asdict(row) for row in expected]
        raw = json.dumps(self.selection).encode()
        self.path.write_bytes(raw)
        self.path.chmod(0o600)
        return ["summary", "--storage-root", str(self.f.identity.root),
                "--deployment-id", self.scope["deployment_id"],
                "--storage-id", self.scope["storage_id"], "--run-id", self.scope["run_id"],
                "--header-sha256", self.scope["header_sha256"],
                "--selection", str(self.path), "--selection-sha256", _hash(raw),
                "--confirm-quiescent", "--format", "json"]

    def invoke(self, argv):
        """Run the real console boundary at a fixed valid administrative time."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch("noctis_lorica.summary_cli._now",
                    return_value=datetime(2026, 12, 5, 21, tzinfo=timezone.utc)),
              patch("noctis_lorica.cli.execute_phase") as phase,
              patch("noctis_lorica.cli.execute_consume") as consumer,
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                status = cli.main(argv)
            except SystemExit as error:
                status = error.code
            phase.assert_not_called()
            consumer.assert_not_called()
        self.assertNotIn("Traceback", stderr.getvalue())
        self.assertNotIn(str(self.f.identity.root), stdout.getvalue())
        self.assertNotIn(str(self.path), stdout.getvalue())
        return status, stdout.getvalue(), stderr.getvalue()

    def pin(self, inventory):
        """Bind the independently selected original inventory reference."""
        self.selection["inventory"] = {"run_id": inventory.run_id,
                                      "attempt_id": inventory.attempt_id, "sha256": inventory.sha256}

    def test_complete_inspection_and_partial_run_are_distinct(self):
        """Report completed inspection independently of historical operational status."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        with patch.object(f.f, "dispatch", return_value=f.f.dispatch()):
            inventory, terminal = f.publish()
        self.pin(inventory)
        argv = self.arguments((SummaryExpectation(f.key, True),))
        before = {p: p.read_bytes() for p in f.identity.root.joinpath("runs").rglob("*.json")}
        status, stdout, stderr = self.invoke(argv)
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["inspection"], "completed")
        self.assertIsNone(result["original_invocation_status"])
        self.assertEqual(result["summary"]["status"], "success")
        self.assertEqual(result["summary"]["operations"][0]["checkpoint_sha256"], terminal.sha256)
        self.assertEqual(result["summary"]["operations"][0]["first_observed_terminal_state"], "success")
        self.assertEqual(result["recovered_operations"], 0)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.selection["expected_coverage"] = False
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertFalse(result["summary"]["plan_verified"])
        self.assertEqual(result["summary"]["status"], "failure")

    def test_partial_discovery_and_text_projection(self):
        """Preserve actual failed account coverage in both output formats."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        inventory, _ = f.publish()
        self.pin(inventory)
        argv = self.arguments((SummaryExpectation(f.key, True),))
        status, stdout, stderr = self.invoke(argv)
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(result["summary"]["discovery"]["disposition"], "partial")
        self.assertEqual(result["summary"]["status"], "failure")
        self.assertEqual(result["summary"]["operations"][0]["first_observed_terminal_state"], "failed")
        status, stdout, stderr = self.invoke(argv + ["--format", "text"])
        self.assertEqual((status, stderr), (0, ""))
        self.assertIn('status: "failure"', stdout)
        self.assertIn("operation: ", stdout)
        self.assertNotIn("credential_id", stdout)

    def test_recovered_scan_and_filters_preserve_complete_run_status(self):
        """Expose prior failed analyzer history without filtering evidence verification."""
        f = self.fixture(test_resume_evidence.ResumeScanTests)
        _, failed = f.publish(partial=True)
        _, success = f.publish(failed)
        argv = self.arguments((SummaryExpectation(f.f.f.key, True), SummaryExpectation(f.f.key, True)))
        status, stdout, stderr = self.invoke(argv + ["--project-id", f.f.key.project_id,
                                                     "--analyzer-id", "OTHER"])
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(result["total_operations"], 2)
        self.assertEqual(result["displayed_operations"], 1)
        self.assertEqual(result["recovered_operations"], 1)
        self.assertEqual(result["summary"]["status"], "failure")
        self.assertEqual(result["summary"]["checkpoint_counts"]["pending"], 1)
        row, = result["summary"]["operations"]
        self.assertEqual(row["first_observed_terminal_state"], "failed")
        self.assertTrue(row["recovered_success_observed"])
        self.assertEqual(row["checkpoint_sha256"], success.sha256)
        self.assertEqual(row["phase_help"], "noctis scan --help")
        self.assertNotIn("findings_count", stdout)
        status, stdout, stderr = self.invoke(argv + ["--analyzer-id", "private-unmatched-selector"])
        self.assertEqual((status, stderr), (0, ""))
        result = json.loads(stdout)
        self.assertEqual(result["displayed_operations"], 0)
        self.assertEqual(result["summary"]["status"], "failure")
        self.assertNotIn("private-unmatched-selector", stdout)
        # A display filter cannot conceal corruption in a different record.
        checkpoint_path = f.identity.root / "runs" / f.header.run_id / f.f.key.filename
        checkpoint_path.write_bytes(b"{}")
        status, stdout, stderr = self.invoke(argv + ["--project-id", new_run_id()])
        self.assertEqual((status, stdout), (1, ""))
        self.assertTrue(stderr)

    def test_unknown_run_and_changed_selection_are_explicit_failures(self):
        """Reject unknown originals, invalid inventory pins and changed selection bytes."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        inventory, _ = f.publish()
        self.pin(inventory)
        argv = self.arguments((SummaryExpectation(f.key, True),))
        self.path.write_bytes(b"{}")
        status, stdout, stderr = self.invoke(argv)
        self.assertEqual((status, stdout), (3, ""))
        self.assertTrue(stderr)
        self.selection["inventory"]["sha256"] = "0" * 64
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual((status, stdout), (1, ""))
        self.assertTrue(stderr)
        self.scope["run_id"] = new_run_id()
        self.selection["inventory"] = None
        status, stdout, stderr = self.invoke(self.arguments(()))
        self.assertEqual((status, stdout), (1, ""))
        self.assertTrue(stderr)

    def test_invalid_expired_and_unprotected_selection(self):
        """Keep syntax and administrative selection errors fixed and nonreflecting."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        argv = self.arguments((SummaryExpectation(f.key, True),))
        status, stdout, stderr = self.invoke([item for item in argv if item != "--confirm-quiescent"])
        self.assertEqual((status, stdout), (2, ""))
        status, stdout, stderr = self.invoke(argv + ["--private", "private-value"])
        self.assertEqual((status, stdout), (2, ""))
        self.assertNotIn("private-value", stderr)
        self.path.chmod(0o666)
        status, stdout, stderr = self.invoke(argv)
        self.assertEqual((status, stdout), (3, ""))
        self.selection["expires_at"] = "2026-12-05T20:30:00Z"
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual((status, stdout), (3, ""))
        self.assertTrue(stderr)
