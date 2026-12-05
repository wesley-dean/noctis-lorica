"""Verify managed scan checkpoint evidence with real local persistence."""

import copy
import hashlib
import json
import unittest
from unittest.mock import patch

from noctis_lorica.checkpoint import (
    CheckpointError, CheckpointKey, abandoned_event, advance_checkpoint,
    new_checkpoint, parse_checkpoint,
)
from noctis_lorica.checkpoint_store import (
    CheckpointConflictError, CheckpointStoreError, IndeterminateCheckpointPublicationError,
)
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.record_publication import IndeterminatePublicationError
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.scan_evidence import no_effect_evidence, published_evidence, unresolved_evidence
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.run_header import _canonical
import test_checkpoint
import test_report_inventory


class ScanEvidenceTests(unittest.TestCase):
    """Exercise exact managed scan transitions and independent filesystem evidence."""

    def setUp(self):
        """Reserve a fictional run/header and independently protected report parent."""
        self.f = test_checkpoint.CheckpointStoreTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.key = CheckpointKey(self.f.key.deployment_id, self.f.key.run_id, "scan", "scan",
                                 project_id=test_checkpoint.PROJECT, instance_id="scanner-one")
        self.store = self.f.store
        self.parent = self.f.root / "reports" / self.key.project_id / self.key.run_id
        self.parent.mkdir(parents=True, mode=0o700)
        initialize_generation_order(self.f.identity, self.key.project_id, self.key.instance_id,
                                    authorize_empty=lambda _: True)
        self.pending = self.store.create(self.key, header_sha256=self.f.header.sha256,
                                         timestamp=test_checkpoint.TIME, schema_version=2)

    def update(self, prior, event):
        """Publish one transition against an exact retained checkpoint digest."""
        return self.store.update(self.key, expected_sha256=prior.sha256, event=event)

    def start(self, prior=None, expected=("SEMGREP",)):
        """Start one fresh ordered attempt with independently chosen analyzer scope."""
        if prior is None:
            prior = self.pending
        event = test_checkpoint.start(prior, generation=test_checkpoint.generation(self.key.run_id))
        event["scan_evidence"] = unresolved_evidence(list(expected))
        return self.update(prior, event)

    def prepare(self, prior, digest):
        """Anchor a trusted stage digest without making a second reservation."""
        event = dict(prior.current, reason="prepared",
                     scan_evidence=unresolved_evidence(
                         prior.current["scan_evidence"]["expected_analyzers"],
                         prepared_manifest_sha256=digest))
        return self.update(prior, event)

    def finish(self, prior, publication, **changes):
        """Observe exact protected publication or independently established absence."""
        options = dict(expected_sha256=prior.sha256, timestamp=test_checkpoint.TIME,
                       publication=publication, authorized=lambda: True, quiescent=lambda: True,
                       no_effect=lambda: True)
        options.update(changes)
        return self.store.finish_scan(self.key, **options)

    def stage(self, running, outcome="success", *, wrong_plugin=False):
        """Build real original-tree inventory from correlated synthetic observations."""
        fixture = test_report_inventory.ReportInventoryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        generation = GenerationIdentity(self.key.deployment_id, self.key.run_id,
                                        self.key.project_id, self.key.instance_id,
                                        running.current["generation"]["generation_id"])
        expected = running.current["scan_evidence"]["expected_analyzers"]
        fixture.provenance["scope"]["expected_analyzers"] = expected
        original = next(row for row in self.f.header.document()["plugins"]["snapshot"]["instances"]
                        if row["instance_id"] == self.key.instance_id)
        fixture.provenance["plugin"] = {field: original[field] for field in fixture.provenance["plugin"]}
        if wrong_plugin:
            fixture.provenance["plugin"]["version"] = "different"
        fixture.request["instance_id"] = fixture.response["instance_id"] = self.key.instance_id
        fixture.request["parameters"].update(project_id=self.key.project_id,
                                             generation_id=generation.generation_id,
                                             expected_analyzers=expected)
        fixture.response["result"].update(project_id=self.key.project_id,
                                           generation_id=generation.generation_id)
        if outcome == "partial":
            fixture.response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
            fixture.response["result"]["execution"] = "failed"
            fixture.response["result"]["analyzers"].append({
                "analyzer_id": "OTHER", "status": "failed", "reason": "execution_failed",
                "findings_count": None, "sarif_supported": True})
        elif outcome == "success":
            fixture.response["result"]["analyzers"][0]["findings_count"] = 7
        from noctis_lorica.report_inventory import build_staged_manifest
        publisher = GenerationPublisher(self.f.identity)
        with publisher.lock(generation):
            stage = stage_report_tree(self.f.identity, generation, fixture.f.source,
                                      staging_id=fixture.f.staging_id, quiescent=lambda: True)
            manifest = build_staged_manifest(
                self.f.identity, stage, provenance=fixture.provenance,
                request=json.dumps(fixture.request).encode(),
                response=None if outcome == "failure" else json.dumps(fixture.response).encode(),
                quiescent=lambda: True)
        return publisher, stage, manifest

    def publish(self, publisher, stage, manifest):
        """Publish exactly the prepared canonical fixture generation."""
        return publisher.publish(stage, document=manifest.record, expected_sha256=manifest.sha256,
                                 authorized=lambda: True, quiescent=lambda: True)

    def reservations(self):
        """Inspect fixture ledger bytes after all cooperating locks are released."""
        files = list((self.f.root / "runs").glob("generation-order-*.json"))
        self.assertEqual(len(files), 1)
        return json.loads(files[0].read_bytes())["reservations"]

    def test_published_success_one_reservation(self):
        """Verify positive findings, exact artifact reference and one reservation."""
        running = self.start()
        publisher, stage, manifest = self.stage(running)
        prepared = self.prepare(running, manifest.sha256)
        self.assertEqual(len(self.reservations()), 1)
        self.assertIsNone(prepared.current["generation"]["manifest_sha256"])
        self.publish(publisher, stage, manifest)
        # A syntactically valid caller-supplied result cannot bypass verification.
        forged = dict(prepared.current, state="success", reason="confirmed",
                      generation=dict(prepared.current["generation"], manifest_sha256=manifest.sha256),
                      scan_evidence=published_evidence(manifest))
        with self.assertRaises(CheckpointStoreError):
            self.update(prepared, forged)
        result = self.finish(prepared, "published")
        self.assertEqual(result.state, "success")
        self.assertEqual(result.current["generation"]["manifest_sha256"], manifest.sha256)
        row = result.current["scan_evidence"]["analyzers"][0]
        self.assertEqual(row["findings_count"], 7)
        path = self.parent / stage.generation.generation_id / REPORT_NAME / row["artifact"]["path"]
        self.assertEqual(row["artifact"]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(self.store.load(self.key), result)
        self.assertEqual(result.document()["history"][:-1], prepared.document()["history"])
        self.assertEqual(len(self.reservations()), 1)

    def test_partial_published_reconciliation_retains_independent_artifact(self):
        """A confirmed partial publication is failed required work, with usable references."""
        running = self.start(expected=("SEMGREP", "OTHER"))
        publisher, stage, manifest = self.stage(running, "partial")
        prepared = self.prepare(running, manifest.sha256)
        self.publish(publisher, stage, manifest)
        uncertain = self.update(prepared, abandoned_event(prepared, test_checkpoint.TIME))
        self.assertEqual(uncertain.state, "indeterminate")
        with self.assertRaises(CheckpointStoreError):
            self.start(uncertain)
        with self.assertRaises(CheckpointStoreError):
            self.finish(uncertain, "no_effect")
        final = self.finish(uncertain, "published")
        self.assertEqual((final.state, final.current["reason"]), ("failed", "reconciled_failure"))
        evidence = final.current["scan_evidence"]
        self.assertEqual(evidence["outcome"], "partial")
        self.assertIsNotNone(evidence["analyzers"][0]["artifact"])
        self.assertIsNone(evidence["analyzers"][1]["artifact"])
        self.assertIsNone(evidence["analyzers"][1]["findings_count"])
        self.assertEqual(len(self.reservations()), 1)
        retry = self.start(final)
        self.assertNotEqual(retry.current["generation"]["generation_id"], stage.generation.generation_id)
        self.assertEqual(retry.document()["history"][:-1], final.document()["history"])
        self.assertEqual(len(self.reservations()), 2)

    def test_failure_published_unknown_coverage(self):
        """Preserve failed generation bytes without manufacturing a complete analyzer."""
        running = self.start()
        publisher, stage, manifest = self.stage(running, "failure")
        prepared = self.prepare(running, manifest.sha256)
        self.publish(publisher, stage, manifest)
        result = self.finish(prepared, "published")
        self.assertEqual(result.state, "failed")
        evidence = result.current["scan_evidence"]
        self.assertEqual(evidence["publication"], "published")
        self.assertEqual(evidence["execution"], "unknown")
        self.assertIsNone(evidence["analyzers"][0]["findings_count"])
        self.assertIsNone(evidence["analyzers"][0]["artifact"])

    def test_no_effect_requires_independent_proof(self):
        """Absence alone and an unknown former writer cannot permit retry."""
        running = self.start()
        uncertain = self.update(running, abandoned_event(running, test_checkpoint.TIME))
        for options in ({"no_effect": None}, {"no_effect": lambda: False},
                        {"quiescent": lambda: False}, {"authorized": lambda: False}):
            with self.subTest(options=options), self.assertRaises(CheckpointStoreError):
                self.finish(uncertain, "no_effect", **options)
        with self.assertRaises(CheckpointStoreError):
            self.start(uncertain)
        self.parent.rmdir()
        with self.assertRaises(CheckpointStoreError):
            self.finish(uncertain, "no_effect")
        self.parent.mkdir(mode=0o700)
        final = self.finish(uncertain, "no_effect")
        self.assertEqual((final.state, final.current["reason"]), ("failed", "reconciled_no_effect"))
        self.assertIsNone(final.current["generation"]["manifest_sha256"])
        self.assertEqual(final.current["scan_evidence"]["analyzers"][0]["status"], "unknown")
        self.assertEqual(len(self.reservations()), 1)

    def test_tampered_tree_or_wrong_digest_keeps_barrier(self):
        """Never finish from an unanchored digest or altered original report."""
        running = self.start()
        publisher, stage, manifest = self.stage(running)
        prepared = self.prepare(running, "a" * 64)
        self.publish(publisher, stage, manifest)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared, "published")
        with self.assertRaises(CheckpointStoreError):
            self.prepare(prepared, manifest.sha256)
        self.assertEqual(self.store.load(self.key), prepared)

    def test_wrong_original_plugin_rejected(self):
        """Even an anchored generation must match original run plugin provenance."""
        running = self.start()
        publisher, stage, manifest = self.stage(running, wrong_plugin=True)
        prepared = self.prepare(running, manifest.sha256)
        self.publish(publisher, stage, manifest)
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared, "published")
        self.assertEqual(self.store.load(self.key), prepared)

    def test_actual_tampering_and_uncertain_checkpoint_write(self):
        """Independently rehash the entire report and retain unresolved state on CAS uncertainty."""
        running = self.start()
        publisher, stage, manifest = self.stage(running)
        prepared = self.prepare(running, manifest.sha256)
        self.publish(publisher, stage, manifest)
        target = self.parent / stage.generation.generation_id / REPORT_NAME / ".hidden"
        original = target.read_bytes()
        target.write_bytes(b"changed")
        with self.assertRaises(CheckpointStoreError):
            self.finish(prepared, "published")
        target.write_bytes(original)
        with patch("noctis_lorica.checkpoint_store.publish_record",
                   side_effect=IndeterminatePublicationError("synthetic uncertain write")):
            with self.assertRaises(IndeterminateCheckpointPublicationError):
                self.finish(prepared, "published")
        observed = self.store.load(self.key)
        self.assertEqual(observed, prepared)
        # After independently checking the actual persisted checkpoint, reconcile.
        uncertain = self.update(observed, abandoned_event(observed, test_checkpoint.TIME))
        with self.assertRaises(CheckpointConflictError):
            self.finish(prepared, "published")
        final = self.finish(uncertain, "published")
        self.assertEqual(final.current["reason"], "reconciled_success")
        self.assertEqual(len(self.reservations()), 1)

    def test_invalid_scope_and_transition(self):
        """Reject duplicate analyzers, changed scope/digest, and legacy abandonment."""
        with self.assertRaises(CheckpointStoreError):
            self.start(expected=("SEMGREP", "SEMGREP"))
        running = self.start()
        with self.assertRaises(CheckpointStoreError):
            self.update(running, dict(running.current, reason="prepared",
                scan_evidence=unresolved_evidence(["OTHER"], prepared_manifest_sha256="b" * 64)))
        with self.assertRaises(CheckpointStoreError):
            self.update(running, dict(running.current, state="failed", reason="abandoned_local",
                                     scan_evidence=no_effect_evidence(running.current["scan_evidence"])))
        with self.assertRaises(CheckpointStoreError):
            self.update(running, dict(running.current, state="failed", reason="definite_failure",
                                     scan_evidence=no_effect_evidence(running.current["scan_evidence"])))
        self.assertEqual(self.store.load(self.key), running)
        self.assertEqual(len(self.reservations()), 1)

    def test_legacy_and_closed_schema(self):
        """Read canonical version one unchanged, reject invented or downgraded evidence."""
        legacy = new_checkpoint(self.key, self.f.header.sha256, test_checkpoint.TIME)
        self.assertEqual(legacy.schema_version, 1)
        self.assertEqual(parse_checkpoint(legacy.record), legacy)
        self.assertNotIn("scan_evidence", legacy.current)
        running = self.start()
        data = running.document()
        data["schema_version"] = 1
        with self.assertRaises(CheckpointError):
            parse_checkpoint(_canonical(data))
        bad = copy.deepcopy(running.current)
        bad["scan_evidence"]["analyzers"] = [{"analyzer_id": "SEMGREP", "findings_count": 0}]
        with self.assertRaises(CheckpointError):
            advance_checkpoint(running, bad)
