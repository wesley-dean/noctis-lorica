"""Exercise structured summaries against actual protected original evidence."""

import unittest
from dataclasses import replace
from unittest.mock import patch

from noctis_lorica.checkpoint import CheckpointKey, abandoned_event
from noctis_lorica.run_header import new_run_id
from noctis_lorica.run_summary import RunSummaryError, SummaryExpectation, inspect_run_summary
import test_checkpoint
import test_resume_evidence


class RunSummaryTests(unittest.TestCase):
    """Keep original coverage, missing work, history and unknown provenance distinct."""

    def fixture(self, cls):
        """Provision real protected durable evidence through existing fixtures."""
        fixture = cls()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture

    def summarize(self, fixture, expected, **changes):
        """Observe actual original state with explicit fictional read authority."""
        options = dict(header_sha256=fixture.header.sha256, expected=expected,
                       verify_plan=lambda *_: True, historical_headers={}, inventory_attempt_id=None,
                       authorize_run=lambda _: True, authorize_inventory=lambda *_: True,
                       authorize_generation=lambda *_: True, integrity_verified=lambda: True,
                       quiescent=lambda: True)
        options.update(changes)
        return inspect_run_summary(fixture.identity, fixture.header.run_id, **options)

    def test_partial_discovery_and_missing_or_excluded_work(self):
        """Preserve failed account, excluded scope and missing required checkpoint."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        inventory, terminal = f.publish()
        missing = CheckpointKey(f.header.deployment_id, f.header.run_id, "scan", "scan",
                                project_id=new_run_id(), instance_id="scanner-one")
        excluded = replace(missing, project_id=new_run_id())
        expected = (SummaryExpectation(f.key, True), SummaryExpectation(missing, True),
                    SummaryExpectation(excluded, False, "policy_excluded"))
        before = {p: p.read_bytes() for p in f.identity.root.joinpath("runs").rglob("*.json")}
        result = self.summarize(f, expected).document()
        self.assertEqual(result["status"], "failure")
        self.assertTrue(result["plan_verified"])
        self.assertEqual(result["discovery"]["inventory_sha256"], inventory.sha256)
        self.assertEqual(result["discovery"]["disposition"], "partial")
        self.assertEqual([row["status"] for row in result["discovery"]["coverage"]],
                         ["complete_empty", "failed", "excluded"])
        self.assertIsNone(result["discovery"]["new_registrations"])
        self.assertEqual(result["checkpoint_counts"]["missing"], 2)
        discovery, absent, skip = result["operations"]
        self.assertEqual(discovery["checkpoint_sha256"], terminal.sha256)
        self.assertTrue(absent["failed"])
        self.assertEqual(absent["retry_context"], "verify_missing_state")
        self.assertFalse(skip["failed"])
        self.assertEqual(skip["retry_context"], "expected_exclusion")
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_partial_analyzers_multiple_attempts_and_indeterminate_import(self):
        """Keep original partial attempt, later success and unresolved delivery separate."""
        f = self.fixture(test_resume_evidence.ResumeScanTests)
        older, failed = f.publish(partial=True)
        newer, success = f.publish(failed)
        key = CheckpointKey(f.header.deployment_id, f.header.run_id, "consume", "consume_sarif",
                            project_id=f.f.key.project_id, instance_id="consumer-one",
                            scanner_instance_id=f.f.key.instance_id, analyzer_id="SEMGREP")
        pending = f.store.create(key, header_sha256=f.header.sha256, timestamp=test_checkpoint.TIME)
        artifact = success.current["scan_evidence"]["analyzers"][0]["artifact"]
        generation = dict(success.current["generation"], artifact_path=artifact["path"],
                          artifact_sha256=artifact["sha256"])
        running = f.store.update(key, expected_sha256=pending.sha256,
                                 event=test_checkpoint.start(pending, generation=generation,
                                     bindings={"project": "10", "context": "20", "stream": "30"}))
        uncertain = f.store.update(key, expected_sha256=running.sha256,
                                   event=abandoned_event(running, test_checkpoint.TIME))
        expected = (SummaryExpectation(f.f.f.key, True), SummaryExpectation(f.f.key, True),
                    SummaryExpectation(key, True))
        summary = self.summarize(f, expected)
        result = summary.document()
        self.assertEqual(result["status"], "failure")
        self.assertIsNone(result["discovery"])
        discovery, scan, delivery = result["operations"]
        self.assertEqual(discovery["state"], "pending")
        self.assertEqual(scan["state"], "success")
        self.assertEqual(scan["attempt_count"], 2)
        old = next(event for event in scan["history"] if event["state"] == "failed")
        self.assertEqual(old["generation"]["manifest_sha256"], older.sha256)
        self.assertEqual(old["scan"]["outcome"], "partial")
        self.assertEqual([row["status"] for row in old["scan"]["analyzers"]], ["complete", "failed"])
        self.assertEqual(scan["history"][-1]["generation"]["manifest_sha256"], newer.sha256)
        self.assertFalse(scan["failed"])
        self.assertEqual(delivery["checkpoint_sha256"], uncertain.sha256)
        self.assertEqual(delivery["retry_context"], "reconciliation_required")
        self.assertTrue(delivery["history"][-1]["delivery"]["product_binding_recorded"])
        self.assertIsNone(delivery["history"][-1]["delivery"]["provisioning_outcome"])
        self.assertNotIn(b"findings_count", summary.record)
        self.assertNotIn(b"artifact_path", summary.record)
        self.assertNotIn(b'"bindings"', summary.record)
        self.assertNotIn(b'"remote_operation_id"', summary.record)
        self.assertNotIn(str(f.identity.root).encode(), summary.record)
        self.assertEqual(f.store.load(key), uncertain)

    def test_unverified_or_unexpected_scope_never_reports_success(self):
        """A missing independent work plan is not an empty successful run."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        f.publish()
        result = self.summarize(f, (), verify_plan=lambda *_: False).document()
        self.assertFalse(result["plan_verified"])
        self.assertEqual(result["status"], "failure")
        self.assertEqual(len(result["operations"]), 1)
        self.assertFalse(result["operations"][0]["expected"])
        self.assertEqual(result["operations"][0]["retry_context"], "verify_expected_scope")
        excluded = SummaryExpectation(f.key, False, "not_applicable")
        result = self.summarize(f, (excluded,)).document()
        self.assertFalse(result["plan_verified"])
        self.assertTrue(result["operations"][0]["failed"])
        with self.assertRaises(RunSummaryError):
            self.summarize(f, (excluded, excluded))

    def test_corruption_revocation_and_disclosure_guard(self):
        """Fail closed on unavailable original bytes or protection and bounded output."""
        f = self.fixture(test_resume_evidence.ResumeDiscoveryTests)
        inventory, _ = f.publish()
        expected = (SummaryExpectation(f.key, True),)
        for changes in ({"authorize_inventory": lambda *_: False},
                        {"quiescent": lambda: False},
                        {"known_credentials": ("forge-one",)}):
            with self.subTest(changes=tuple(changes)), self.assertRaises(RunSummaryError):
                self.summarize(f, expected, **changes)
        with patch("noctis_lorica.run_summary.MAX_SUMMARY_BYTES", 1), self.assertRaises(RunSummaryError):
            self.summarize(f, expected)
        path = f.identity.root / "runs" / f.header.run_id / f"inventory-{inventory.attempt_id}.json"
        path.write_bytes(inventory.record + b"\n")
        with self.assertRaises(RunSummaryError):
            self.summarize(f, expected)
