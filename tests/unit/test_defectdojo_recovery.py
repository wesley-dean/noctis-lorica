"""Exercise durable explicit SARIF reconciliation without remote mutations."""

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_recovery import ImportRecovery, ImportRecoveryError
from noctis_lorica.errors import ApplicationError
from test_defectdojo_client import response
import test_defectdojo_reconciliation


class ImportRecoveryTests(unittest.TestCase):
    """Verify exact original attempts, binding publication and ordering."""

    def setUp(self):
        """Reuse real isolated registry, checkpoint and order evidence fixtures."""
        self.r = test_defectdojo_reconciliation.ImportReconciliationTests()
        self.r.setUp()
        self.addCleanup(self.r.doCleanups)
        self.t = self.r.t
        self.recovery = ImportRecovery(self.t.bindings, self.t.wrapper)
        self.quiescent = Mock(return_value=True)
        self.no_effect = Mock(return_value=True)

    def tearDown(self):
        """Require all synthetic requests after setup to be GET only."""
        self.r.tearDown()

    def recover(self, **overrides):
        """Resolve one explicit checkpoint using independent trusted fixture guards."""
        args = dict(expected_sha256=self.r.checkpoint.sha256, authorize=self.r.authorize,
                    quiescent=self.quiescent, test_id=30, test_type_id=395,
                    verify_completion=self.r.verify, completion=self.r.completion)
        args.update(overrides)
        return self.recovery.reconcile(self.r.plan, self.t.key, **args)

    def pointer(self):
        """Observe the original stream ordering record without modifying it."""
        return self.t.wrapper._ordering._record(self.t.key)[1]

    def assert_unresolved(self):
        """Require exact checkpoint and registry unchanged."""
        self.assertEqual(self.t.store.load(self.t.key), self.r.checkpoint)
        self.assertEqual(self.r.f.fixture.reader.read().records, self.r.records)

    def assert_resolved(self, result, state, reason):
        """Verify original attempt and generation plus retained ordering pointer."""
        self.assertEqual(result.checkpoint.state, state)
        self.assertEqual(result.reason, reason)
        self.assertEqual(result.checkpoint.current["attempt_id"], self.r.attempt)
        self.assertEqual(result.checkpoint.current["generation"], self.t.generation)
        self.assertEqual(self.t.store.load(self.t.key), result.checkpoint)
        self.assertEqual(self.pointer()["intent"]["attempt_id"], self.r.attempt)
        # The normal ordering resolver derives the terminal result without
        # another remote request or premature pointer modification.
        ordering = self.pointer()
        self.t.wrapper._ordering._resolve(ordering, known_credentials=())
        self.assertIsNone(ordering["intent"])
        self.assertEqual(ordering["confirmed"], 1 if state == "success" else 0)

    def test_initial_confirmed(self):
        """Publish the native Test before success and retain exact history."""
        self.r.prepare()
        self.r.replies()
        result = self.recover()
        self.assert_resolved(result, "success", "reconciled_success")
        self.assertEqual(result.checkpoint.current["bindings"]["stream"], "30")
        self.assertEqual(result.checkpoint.current["remote_operation_id"], "9")
        self.assertEqual(len(self.r.f.fixture.reader.read().records[0].consumer_bindings), 3)

    def test_initial_already_published(self):
        """Finish an existing exact binding without rewriting the registry."""
        self.r.prepare(published=True)
        self.r.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("unexpected write")):
            result = self.recover()
        self.assert_resolved(result, "success", "reconciled_success")
        self.assertEqual(self.r.f.fixture.reader.read().records, self.r.records)

    def test_recurring(self):
        """Confirm recurring import without replacing the existing Test."""
        self.r.prepare(recurring=True)
        self.r.replies()
        result = self.recover()
        self.assert_resolved(result, "success", "reconciled_success")
        self.assertEqual(self.r.f.fixture.reader.read().records, self.r.records)

    def test_stale_digest_and_authority(self):
        """Reject stale selection and deny remote reads without exact authority."""
        self.r.prepare()
        with self.assertRaises(ImportRecoveryError):
            self.recover(expected_sha256="0" * 64)
        for guard in (self.quiescent, self.r.authorize):
            guard.return_value = False
            self.assertEqual(self.recover().checkpoint.state, "indeterminate")
            guard.return_value = True
        self.r.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_missing_or_ambiguous_completion(self):
        """Keep uncertain remote history, inconsistent artifact and API outage blocked."""
        self.r.prepare()
        self.r.replies()
        self.assertEqual(self.recover(completion=None).reason, "history_seen_completion_unverified")
        self.r.replies()
        self.assertEqual(self.recover(completion=replace(
            self.r.completion, artifact_sha256="c" * 64)).checkpoint.state, "indeterminate")
        self.r.replies(history=TimeoutError("private"))
        self.assertEqual(self.recover().checkpoint.state, "indeterminate")
        self.assert_unresolved()

    def test_initial_no_effect(self):
        """Require independent conclusive no-effect in addition to empty occupancy."""
        self.r.prepare()
        self.r.f.connection.getresponse.side_effect = [
            response(self.r.f.type_row), response(self.r.f.product_row), response(self.t.e.row),
            response(test_defectdojo_reconciliation._page([]))]
        result = self.recover(completion=None, test_id=None, test_type_id=None,
                              verify_no_effect=self.no_effect)
        self.assert_resolved(result, "failed", "reconciled_no_effect")
        self.assertEqual(self.r.f.fixture.reader.read().records, self.r.records)

    def test_no_effect_denied_by_history(self):
        """Matching history blocks a contradictory no-effect claim."""
        self.r.prepare(recurring=True)
        self.r.replies()
        result = self.recover(completion=None, verify_no_effect=self.no_effect)
        self.assertEqual(result.checkpoint.state, "indeterminate")
        self.assert_unresolved()

    def test_recurring_no_effect(self):
        """Only independent proof plus corroborating original Test/history can resolve."""
        self.r.prepare(recurring=True)
        self.r.replies(history=response(test_defectdojo_reconciliation._page(self.r.history[1:])))
        result = self.recover(completion=None, verify_no_effect=self.no_effect)
        self.assert_resolved(result, "failed", "reconciled_no_effect")

    def test_no_effect_without_proof(self):
        """Do not query or infer no effect when independent proof is unavailable."""
        self.r.prepare()
        self.no_effect.return_value = False
        result = self.recover(completion=None, test_id=None, test_type_id=None,
                              verify_no_effect=self.no_effect)
        self.assertEqual(result.checkpoint.state, "indeterminate")
        self.r.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_wrong_order_pointer(self):
        """Do not repair or bypass missing or contradictory ordering."""
        self.r.prepare()
        with patch.object(self.t.wrapper._ordering, "_record",
                          return_value=("fixture", None)):
            self.assertEqual(self.recover().reason, "ordering_unverified")
        self.r.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_registry_publication_failure(self):
        """Keep checkpoint and pointer unresolved on uncertain registry write."""
        self.r.prepare()
        self.r.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(ImportRecoveryError):
                self.recover()
        self.assert_unresolved()

    def test_checkpoint_publication_failure_then_explicit_recovery(self):
        """Recover the already durable binding after final checkpoint failure."""
        self.r.prepare()
        self.r.replies()
        with patch.object(self.t.wrapper._store, "update",
                          side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(ImportRecoveryError):
                self.recover()
        self.assertEqual(self.t.store.load(self.t.key), self.r.checkpoint)
        self.assertEqual(len(self.r.f.fixture.reader.read().records[0].consumer_bindings), 3)
        self.r.replies()
        self.assert_resolved(self.recover(), "success", "reconciled_success")
