"""Exercise original import evidence using durable state and synthetic HTTPS."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from noctis_lorica.adapters.defectdojo_reconciliation import ImportCompletion, ImportReconciler
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment
from test_defectdojo_client import response
from test_defectdojo_empirical import _events
import test_defectdojo_test


def _page(rows):
    """Return one synthetic complete DRF page."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class ImportReconciliationTests(unittest.TestCase):
    """Preserve indeterminate effects unless exact independent evidence agrees."""

    def setUp(self):
        """Reuse real isolated parent bindings, run and ordering fixtures."""
        self.t = test_defectdojo_test.NativeTestBindingTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.f = self.t.f
        self.plan = self.t.plan
        self.reconciler = ImportReconciler(self.t.bindings)
        self.authorize = Mock(return_value=True)
        self.verify = Mock(return_value=True)

    def tearDown(self):
        """The evidence component must never mutate remote or durable state."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))

    def prepare(self, *, recurring=False, published=False):
        """Create exact indeterminate durable intent with optional existing Test."""
        if recurring or published:
            binding = ConsumerBinding("dd", "stream", "30", "scanner", self.plan.stream.analyzer_id)
            with self.f.fixture.writer.transaction() as transaction:
                record = transaction.snapshot.by_id(self.plan.stream.project_id)
                transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))
        with self.t.bindings.project_lock(self.plan):
            self.checkpoint = self.t.wrapper.execute(
                self.t.key, expected_sha256=self.t.pending.sha256, generation=self.t.generation,
                bindings={"project": "42", "context": "7", "stream": "30" if recurring else None},
                authorize=lambda _: True, freshness=lambda _: True, invoke=lambda _: object(),
                verify=lambda *_: RemoteAssessment("uncertain"))
        self.assertEqual(self.checkpoint.state, "indeterminate")
        self.records = self.f.fixture.reader.read().records
        self.attempt = self.checkpoint.current["attempt_id"]
        self.test = dict(self.t.row, build_id="earlier-build" if recurring else self.attempt)
        self.history = [{"id": 9, "test": 30, "build_id": self.attempt,
                         "type": "reimport" if recurring else "import", "findings_affected": [4]}]
        if recurring:
            self.history.append({"id": 8, "test": 30, "build_id": "earlier-build",
                                 "type": "import", "findings_affected": [4]})
        self.findings = [{"id": 4, "test": 30, "active": True, "duplicate": False,
                          "false_p": False, "is_mitigated": False, "out_of_scope": False,
                          "risk_accepted": False, "verified": True}]
        self.completion = ImportCompletion(
            self.checkpoint.sha256, self.t.generation["artifact_sha256"], self.attempt,
            True, "async_wait", 2, 42, 7, 30, 30, "SARIF", 9, (8,) if recurring else ())

    def replies(self, *, detail=None, history=None, findings=None):
        """Supply bounded exact parent/Test and listing responses."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row), response(self.t.e.row),
            response(self.test) if detail is None else detail,
            response(_page(self.history)) if history is None else history,
            response(_page(self.findings)) if findings is None else findings]

    def observe(self, **overrides):
        """Observe under required project and stream locks; verify no local writes."""
        args = dict(test_id=30, test_type_id=395, authorize=self.authorize,
                    verify_completion=self.verify, completion=self.completion)
        args.update(overrides)
        with self.t.bindings.project_lock(self.plan):
            with self.f.provisioner._coordinator.acquire(self.plan.stream.lock_key, timeout_seconds=0):
                result = self.reconciler.observe_locked(self.plan, self.checkpoint, **args)
        self.assertEqual(self.t.store.load(self.t.key), self.checkpoint)
        self.assertEqual(self.f.fixture.reader.read().records, self.records)
        return result

    def test_confirmed_initial(self):
        """Return exact confirmed assessment without publishing the binding."""
        self.prepare()
        self.replies()
        result = self.observe()
        self.assertEqual(result.assessment, RemoteAssessment("confirmed", ("42", "7", "30"), "9"))
        self.assertEqual(result.reason, "completion_verified")
        self.assertEqual([call.args[1:3] for call in self.f.factory.call_args_list],
                         [("GET", "product_types/2/"), ("GET", "products/42/"),
                          ("GET", "engagements/7/"), ("GET", "tests/30/"),
                          ("GET", "test_imports/"), ("GET", "findings/")])

    def test_initial_already_published(self):
        """Observe an exact initial Test when its local binding was published earlier."""
        self.prepare(published=True)
        self.replies()
        self.assertEqual(self.observe().assessment.outcome, "confirmed")

    def test_recurring_previous_build(self):
        """Do not require current Test build_id or title to equal recurring attempt."""
        self.prepare(recurring=True)
        self.test["title"] = "renamed"
        self.replies()
        self.assertEqual(self.observe().assessment.outcome, "confirmed")

    def test_disconnected_poc_c_projection(self):
        """Use observed lost-response history shape, not fabricated completion.

        Remap only synthetic Test ID and attempt UUID for the isolated
        application's scope. The original journal remains unchanged.
        """
        self.prepare(recurring=True)
        journal = _events("reconciliation.jsonl")
        intent = [row for row in journal if row["event"] == "mutation_intent"][-1]
        lost_build = intent["fields"]["build_id"]
        history = [row for row in journal if row.get("resource") == "test_imports"][-1]["rows"]
        findings = [row for row in journal if row.get("resource") == "findings"][-1]["rows"]
        observation = [row for row in journal if row["event"] == "reconciliation"][0]
        self.assertEqual(observation["deduplication_completion"], "unobserved")
        self.history = [dict(row, test=30, build_id=self.attempt if row["build_id"] == lost_build
                             else row["build_id"]) for row in history]
        self.findings = [dict(row, test=30) for row in findings]
        self.replies()
        result = self.observe(completion=None)
        self.assertEqual(result.reason, "history_seen_completion_unverified")
        self.assertEqual(result.assessment, RemoteAssessment("uncertain"))
        self.verify.assert_not_called()

    def test_completion_requires_exact_provenance(self):
        """Reject absent, false, forged or mismatched retained response evidence."""
        self.prepare()
        for changes in ({"deduplication_complete": False}, {"deduplication_complete": 1},
                        {"build_id": "other"}, {"artifact_sha256": "c" * 64},
                        {"checkpoint_sha256": "d" * 64}, {"engagement_id": 8},
                        {"test_id": 31}, {"history_id": 8}, {"prior_history_ids": (9,)}):
            self.replies()
            self.assertEqual(self.observe(completion=replace(self.completion, **changes)).assessment.outcome,
                             "uncertain")
        self.verify.return_value = False
        self.replies()
        self.assertEqual(self.observe().assessment.outcome, "uncertain")

    def test_missing_or_ambiguous_history(self):
        """Never equate missing history with no effect or duplicate matches with success."""
        self.prepare()
        for rows in ([], self.history * 2, self.history + [dict(self.history[0], id=10)],
                     [dict(self.history[0], test=31)], [dict(self.history[0], type="reimport")],
                     [dict(self.history[0], findings_affected=[4, 4])]):
            self.replies(history=response(_page(rows)))
            self.assertEqual(self.observe().assessment, RemoteAssessment("uncertain"))

    def test_wrong_test_and_parser(self):
        """Reject mismatched native Test, context, parser, or initial correlation."""
        self.prepare()
        for changes in ({"id": 31}, {"engagement": 8}, {"test_type": 396},
                        {"test_type_name": "other"}, {"build_id": "other"}, {"title": "other"}):
            self.replies(detail=response(dict(self.test, **changes)))
            self.assertEqual(self.observe().assessment.outcome, "uncertain")

    def test_inconsistent_findings_and_incomplete_listing(self):
        """Reject missing affected IDs, duplicate/wrong Test rows and incomplete pages."""
        self.prepare()
        for rows in ([], self.findings * 2, [dict(self.findings[0], test=31)]):
            self.replies(findings=response(_page(rows)))
            self.assertEqual(self.observe().assessment.outcome, "uncertain")
        self.replies(history=response(dict(_page(self.history), count=2)))
        self.assertEqual(self.observe().assessment.outcome, "uncertain")
        self.replies(history=TimeoutError("private transport detail"))
        self.assertEqual(self.observe().assessment.outcome, "uncertain")

    def test_current_authority(self):
        """Do not query without current exact artifact and destination authority."""
        self.prepare()
        self.authorize.return_value = False
        self.assertEqual(self.observe().assessment.outcome, "uncertain")
        self.f.factory.assert_not_called()

    def test_other_native_binding(self):
        """Do not read a candidate that differs from the original recurring Test."""
        self.prepare(recurring=True)
        self.assertEqual(self.observe(test_id=31).assessment.outcome, "uncertain")
        self.f.factory.assert_not_called()
