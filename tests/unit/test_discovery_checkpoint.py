"""Exercise managed discovery checkpoint transitions and real local evidence verification."""

import unittest
from unittest.mock import patch

from noctis_lorica.checkpoint import (
    CheckpointError, CheckpointKey, abandoned_event, advance_checkpoint, new_attempt_id, new_checkpoint,
    parse_checkpoint,
)
from noctis_lorica.checkpoint_store import (
    CheckpointConflictError, CheckpointStore, CheckpointStoreError, IndeterminateCheckpointPublicationError,
)
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence
from noctis_lorica.discovery_inventory_store import IndeterminateInventoryPublication
from noctis_lorica.record_publication import IndeterminatePublicationError, publish_record
from noctis_lorica.run_header import new_run_id
from test_checkpoint import TIME
from test_discovery_consolidation import _row
import test_discovery_inventory


class DiscoveryCheckpointTests(unittest.TestCase):
    """Exercise exact attempts, durable inventory correlation and unresolved recovery."""

    def setUp(self):
        """Reuse the original discovery inventory and actual protected storage fixtures."""
        self.f = test_discovery_inventory.DiscoveryInventoryTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.header = self.f.header
        self.key = CheckpointKey(self.header.deployment_id, self.header.run_id, "discovery", "phase")
        self.store = CheckpointStore(self.f.f.identity, timeout_seconds=0)
        self.allow = lambda *_: True
        self.pending = self.store.create(self.key, header_sha256=self.header.sha256, timestamp=TIME,
                                         schema_version=3)

    def start(self, prior=None, attempt_id=None):
        """Start one explicitly selected fresh attempt without claiming evidence."""
        prior = self.pending if prior is None else prior
        return self.store.update(self.key, expected_sha256=prior.sha256,
                                 event=dict(prior.current, state="running", timestamp=TIME, reason="started",
                                            attempt_id=self.f.attempt_id if attempt_id is None else attempt_id,
                                            discovery_evidence=unresolved_discovery_evidence()))

    def prepare(self, running, inventory):
        """Anchor an independently built exact digest before publication."""
        return self.store.update(self.key, expected_sha256=running.sha256,
                                 event=dict(running.current, reason="prepared", timestamp=TIME,
                                            discovery_evidence=unresolved_discovery_evidence(inventory.sha256)))

    def finish(self, prior, publication="published", **kwargs):
        """Resolve actual inventory under independent synthetic protection guards."""
        inputs = {"expected_sha256": prior.sha256, "timestamp": TIME, "publication": publication,
                  "authorized": self.allow, "quiescent": self.allow}
        inputs.update(kwargs)
        return self.store.finish_discovery(self.key, **inputs)

    def abandon(self, prior):
        """Persist unresolved abandonment after synthetic established quiescence."""
        return self.store.update(self.key, expected_sha256=prior.sha256,
                                 event=abandoned_event(prior, TIME))

    def test_success_requires_prepared_exact_durable_inventory(self):
        """Reject false success, stale CAS and digest substitution."""
        running = self.start()
        inventory = self.f.build()
        with self.assertRaises(CheckpointStoreError):
            self.finish(running)
        prepared = self.prepare(running, inventory)
        with self.assertRaises(CheckpointConflictError):
            self.finish(running)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared)
        evidence = dict(prepared.current["discovery_evidence"], publication="published",
                        inventory_sha256=inventory.sha256, disposition="complete")
        event = dict(prepared.current, state="success", reason="confirmed", discovery_evidence=evidence)
        with self.assertRaises(CheckpointStoreError):
            self.store.update(self.key, expected_sha256=prepared.sha256, event=event)
        self.f.create(inventory)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared, quiescent=lambda: False)
        self.assertEqual(self.store.load(self.key), prepared)
        success = self.finish(prepared)
        self.assertEqual(success.state, "success")
        self.assertEqual(success.current["discovery_evidence"], evidence)
        self.assertEqual(self.store.load(self.key), success)
        self.assertEqual(success.document()["history"][:-1], prepared.document()["history"])
        with self.assertRaises(CheckpointStoreError):
            self.start(success, new_attempt_id())

    def test_wrong_attempt_and_prepared_digest(self):
        """Reject an inventory for a different attempt and changed exact bytes."""
        running = self.start()
        expected = self.f.build()
        prepared = self.prepare(running, expected)
        other = self.f.build(attempt_id=new_run_id())
        self.f.create(other)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared)
        different = self.f.build(self.f.dispatch(second="failure"))
        self.assertNotEqual(expected.sha256, different.sha256)
        self.f.create(different)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared)
        self.assertEqual(self.store.load(self.key), prepared)

    def test_partial_published_reconciliation_and_history(self):
        """Retain independently valid candidates while required discovery remains failed."""
        running = self.start()
        inventory = self.f.build(self.f.dispatch(rows=[_row(namespace="example")], second="failure"))
        prepared = self.prepare(running, inventory)
        self.f.create(inventory)
        uncertain = self.abandon(prepared)
        with self.assertRaises(CheckpointStoreError):
            self.start(uncertain, new_attempt_id())
        failed = self.finish(uncertain)
        self.assertEqual(failed.state, "failed")
        self.assertEqual(failed.current["reason"], "reconciled_failure")
        self.assertEqual(failed.current["discovery_evidence"]["disposition"], "partial")
        self.assertEqual(failed.current["discovery_evidence"]["inventory_sha256"], inventory.sha256)
        self.assertEqual(len(self.f.load(digest=inventory.sha256).document()["eligible"]), 1)
        with self.assertRaises(CheckpointStoreError):
            self.start(failed, self.f.attempt_id)
        retry_id = new_attempt_id()
        retry = self.start(failed, retry_id)
        second = self.f.build(attempt_id=retry_id)
        second_prepared = self.prepare(retry, second)
        self.f.create(second)
        success = self.finish(second_prepared)
        self.assertEqual(success.state, "success")
        self.assertEqual(success.document()["history"][:len(failed.document()["history"])],
                         failed.document()["history"])
        self.assertEqual(self.f.load(digest=inventory.sha256), inventory)

    def test_no_effect_requires_independent_evidence_and_actual_absence(self):
        """Never interpret absent inventory as no effect or a successful empty result."""
        running = self.start()
        uncertain = self.abandon(running)
        for kwargs in ({}, {"no_effect": lambda: False}, {"no_effect": self.allow, "quiescent": lambda: False}):
            with self.subTest(kwargs=tuple(kwargs)), self.assertRaises(CheckpointStoreError):
                self.finish(uncertain, "no_effect", **kwargs)
        failed = self.finish(uncertain, "no_effect", no_effect=self.allow)
        self.assertEqual(failed.state, "failed")
        self.assertEqual(failed.current["reason"], "reconciled_no_effect")
        self.assertIsNone(failed.current["discovery_evidence"]["inventory_sha256"])
        self.assertIsNone(failed.current["discovery_evidence"]["disposition"])
        self.assertEqual(failed.current["discovery_evidence"]["publication"], "no_effect")

    def test_stage_blocks_no_effect_and_terminal_publication(self):
        """Retain unresolved stage and withhold terminal state even with a guard."""
        running = self.start()
        inventory = self.f.build()
        prepared = self.prepare(running, inventory)
        with patch("noctis_lorica.discovery_inventory_store._rename_noreplace", side_effect=OSError("private")):
            with self.assertRaises(IndeterminateInventoryPublication):
                self.f.create(inventory)
        uncertain = self.abandon(prepared)
        with self.assertRaises(CheckpointStoreError):
            self.finish(uncertain, "no_effect", no_effect=self.allow)
        with self.assertRaises(CheckpointStoreError):
            self.finish(uncertain)
        self.assertEqual(self.store.load(self.key), uncertain)

    def test_uncertain_checkpoint_publication_requires_exact_readback(self):
        """Recover an already persisted terminal event without repeating it."""
        running = self.start()
        inventory = self.f.build()
        prepared = self.prepare(running, inventory)
        self.f.create(inventory)

        def after_effect(*args, **kwargs):
            """Simulate an error after the actual checkpoint replacement."""
            publish_record(*args, **kwargs)
            raise IndeterminatePublicationError("private failure")

        with patch("noctis_lorica.checkpoint_store.publish_record", side_effect=after_effect):
            with self.assertRaises(IndeterminateCheckpointPublicationError):
                self.finish(prepared)
        actual = self.store.load(self.key)
        self.assertEqual(actual.state, "success")
        self.assertEqual(actual.current["discovery_evidence"]["inventory_sha256"], inventory.sha256)
        with self.assertRaises(CheckpointConflictError):
            self.finish(prepared)
        self.assertEqual(self.store.load(self.key), actual)

    def test_pure_transitions_and_legacy_compatibility(self):
        """Do not migrate legacy checkpoints or allow managed discovery skip or digest changes."""
        legacy = new_checkpoint(self.key, self.header.sha256, TIME)
        self.assertEqual(legacy.schema_version, 1)
        self.assertEqual(parse_checkpoint(legacy.record), legacy)
        self.assertNotIn("discovery_evidence", legacy.current)
        with self.assertRaises(CheckpointError):
            new_checkpoint(CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "phase"),
                           self.header.sha256, TIME, schema_version=3)
        with self.assertRaises(CheckpointError):
            advance_checkpoint(self.pending, dict(self.pending.current, state="skipped", reason="not_required"))
        running = self.start()
        inventory = self.f.build()
        prepared = self.prepare(running, inventory)
        with self.assertRaises(CheckpointError):
            advance_checkpoint(prepared, dict(prepared.current, reason="prepared",
                                              discovery_evidence=unresolved_discovery_evidence("b" * 64)))
        with self.assertRaises(CheckpointError):
            advance_checkpoint(prepared, dict(abandoned_event(prepared, TIME),
                                              discovery_evidence=unresolved_discovery_evidence()))
        self.assertEqual(parse_checkpoint(prepared.record), prepared)
