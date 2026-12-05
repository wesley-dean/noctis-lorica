"""Verify live first-import completion without writing bindings or checkpoints."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from noctis_lorica.adapters.defectdojo_client import AcceptedSubmission
from noctis_lorica.adapters.defectdojo_reconciliation import ImportReconciler
from noctis_lorica.checkpoint import new_attempt_id
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment
from test_defectdojo_client import response
from test_defectdojo_empirical import _events
import test_defectdojo_test


def _page(rows):
    """Return a synthetic complete page."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class InitialImportVerificationTests(unittest.TestCase):
    """Exercise exact running intent, empirical response and native readback."""

    def setUp(self):
        """Prepare actual durable synthetic running intent and isolated parents."""
        self.t = test_defectdojo_test.NativeTestBindingTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.f = self.t.f
        self.plan = self.t.plan
        self.verifier = ImportReconciler(self.t.bindings)
        pending = self.t.pending
        self.running = self.t.store.update(
            self.t.key, expected_sha256=pending.sha256,
            event=dict(pending.current, state="running", reason="started",
                       attempt_id=new_attempt_id(), generation=self.t.generation,
                       bindings={"project": "42", "context": "7", "stream": None}))
        self.attempt = self.running.current["attempt_id"]
        self.records = self.f.fixture.reader.read().records
        journal = _events("observations.jsonl")
        original = next(row["response"] for row in journal
                        if row["event"] == "import_response" and row["label"] == "trivy-initial")
        self.payload = dict(original, build_id=self.attempt, product_id=42,
                            engagement_id=7, test=30, test_id=30)
        self.detail = dict(self.t.row, build_id=self.attempt)
        self.history = [{"id": 9, "test": 30, "build_id": self.attempt,
                         "type": "import", "findings_affected": [4]}]
        self.findings = [{"id": 4, "test": 30, "active": True, "duplicate": False,
                          "false_p": False, "is_mitigated": False, "out_of_scope": False,
                          "risk_accepted": False, "verified": False}]
        self.authorize = Mock(return_value=True)
        self.authenticate = Mock(return_value=True)

    def replies(self, *, detail=None, history=None, findings=None):
        """Supply synthetic independent exact native GET responses."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row), response(self.t.e.row),
            response(self.detail) if detail is None else detail,
            response(_page(self.history)) if history is None else history,
            response(_page(self.findings)) if findings is None else findings]

    def observe(self, **changes):
        """Hold required locks and verify read-only behavior."""
        args = dict(submission=AcceptedSubmission(201, self.payload.copy()),
                    artifact_sha256=self.t.generation["artifact_sha256"],
                    observed_version="3.5.400", test_type_id=395,
                    authorize=self.authorize, verify_submission=self.authenticate)
        args.update(changes)
        with self.t.bindings.project_lock(self.plan):
            with self.f.provisioner._coordinator.acquire(self.plan.stream.lock_key, timeout_seconds=0):
                result = self.verifier.observe_initial_locked(self.plan, self.running, **args)
        self.assertEqual(self.t.store.load(self.t.key), self.running)
        self.assertEqual(self.f.fixture.reader.read().records, self.records)
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))
        return result

    def test_confirmed(self):
        """Require explicit completion and independent current native evidence."""
        self.replies()
        result = self.observe()
        self.assertEqual(result.assessment, RemoteAssessment("confirmed", ("42", "7", "30"), "9"))
        self.assertEqual(self.authenticate.call_count, 2)
        self.assertEqual(self.authorize.call_count, 2)
        self.assertEqual([call.args[1:3] for call in self.f.factory.call_args_list],
                         [("GET", "product_types/2/"), ("GET", "products/42/"),
                          ("GET", "engagements/7/"), ("GET", "tests/30/"),
                          ("GET", "test_imports/"), ("GET", "findings/")])

    def test_response_and_artifact_rejection(self):
        """Never interpret acceptance or unqualified response as completion."""
        for changes in ({"deduplication_complete": False}, {"deduplication_complete": 1},
                        {"deduplication_execution_mode": "async_wait"}, {"build_id": "other"},
                        {"product_type_id": 3}, {"product_id": 41}, {"engagement_id": 8},
                        {"test": 31}, {"test_id": True}, {"scan_type": "other"}):
            with self.subTest(changes=changes):
                result = self.observe(submission=AcceptedSubmission(201, dict(self.payload, **changes)))
                self.assertEqual(result.assessment, RemoteAssessment("uncertain"))
        missing = self.payload.copy()
        del missing["deduplication_complete"]
        for submission in (None, AcceptedSubmission(202, self.payload),
                           AcceptedSubmission(400, self.payload), AcceptedSubmission(201, missing)):
            self.assertEqual(self.observe(submission=submission).assessment, RemoteAssessment("uncertain"))
        self.assertEqual(self.observe(artifact_sha256="d" * 64).assessment, RemoteAssessment("uncertain"))
        self.assertEqual(self.observe(observed_version="3.5.401").assessment, RemoteAssessment("uncertain"))
        self.f.factory.assert_not_called()

    def test_history_and_findings(self):
        """Reject missing, duplicate, unrelated or incomplete native observations."""
        for rows in ([], self.history * 2, self.history + [dict(self.history[0], id=10, build_id="old")],
                     [dict(self.history[0], type="reimport")], [dict(self.history[0], test=31)]):
            self.replies(history=response(_page(rows)))
            self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        for rows in ([], self.findings * 2, [dict(self.findings[0], test=31)]):
            self.replies(findings=response(_page(rows)))
            self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        self.replies(history=TimeoutError("private transport detail"))
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))

    def test_test_identity(self):
        """Reject inconsistent independently retrieved Test/type/attempt identity."""
        for changes in ({"id": 31}, {"engagement": 8}, {"test_type": 396},
                        {"test_type_name": "other"}, {"title": "other"}, {"build_id": "other"}):
            self.replies(detail=response(dict(self.detail, **changes)))
            self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))

    def test_current_authority_and_authenticity(self):
        """Require independent authentication and current authority before and after reads."""
        self.authorize.return_value = False
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        self.authorize.return_value = True
        self.authenticate.return_value = False
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        self.f.factory.assert_not_called()
        self.authenticate.side_effect = [True, False]
        self.replies()
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        self.authenticate.side_effect = None
        self.authenticate.return_value = True
        self.authorize.side_effect = [True, False]
        self.replies()
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))

    def test_existing_reservation(self):
        """Do not confirm a new initial stream if the native Test is already reserved."""
        binding = ConsumerBinding("dd", "stream", "30", "scanner", self.plan.stream.analyzer_id)
        with self.f.fixture.writer.transaction() as transaction:
            record = transaction.snapshot.by_id(self.plan.stream.project_id)
            transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))
        self.records = self.f.fixture.reader.read().records
        self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))
        self.f.factory.assert_not_called()

    def test_recovery_entry_point_rejects_running(self):
        """Keep the established indeterminate recovery API restricted to its own state."""
        with self.t.bindings.project_lock(self.plan):
            with self.f.provisioner._coordinator.acquire(self.plan.stream.lock_key, timeout_seconds=0):
                result = self.verifier.observe_locked(
                    self.plan, self.running, test_id=30, test_type_id=395,
                    authorize=self.authorize, verify_completion=self.authenticate)
        self.assertEqual(result.assessment, RemoteAssessment("uncertain"))
        self.f.factory.assert_not_called()
