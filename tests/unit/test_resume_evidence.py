"""Exercise read-only resume evidence through real protected local stores."""

import unittest
from unittest.mock import patch

from noctis_lorica.checkpoint import CheckpointKey, abandoned_event
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence
from noctis_lorica.resume_evidence import ResumeEvidenceError, verify_resume_evidence
from noctis_lorica.run_header import new_run_id
from noctis_lorica.report_staging import REPORT_NAME
import test_checkpoint
import test_discovery_inventory
import test_scan_evidence


def observe(identity, header, **changes):
    """Use explicit synthetic independent protected-read authority for tests."""
    options = dict(header_sha256=header.sha256, expected_keys=(), historical_headers={},
                   inventory_attempt_id=None, authorize_run=lambda _: True,
                   authorize_inventory=lambda *_: True, authorize_generation=lambda *_: True,
                   integrity_verified=lambda: True, quiescent=lambda: True)
    options.update(changes)
    return verify_resume_evidence(identity, header.run_id, **options)


class ResumeDiscoveryTests(unittest.TestCase):
    """Exercise real managed discovery checkpoint and immutable inventory persistence."""

    def setUp(self):
        """Provision original local run and exact synthetic inventory composition."""
        self.f = test_discovery_inventory.DiscoveryInventoryTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.header = self.f.header
        self.identity = self.f.f.identity
        self.store = CheckpointStore(self.identity)
        self.key = CheckpointKey(self.header.deployment_id, self.header.run_id, "discovery", "phase")
        self.pending = self.store.create(self.key, header_sha256=self.header.sha256,
                                         timestamp=test_checkpoint.TIME, schema_version=3)

    def publish(self, *, failure=False):
        """Anchor and publish an exact partial or failed original inventory."""
        running = self.store.update(
            self.key, expected_sha256=self.pending.sha256,
            event=dict(test_checkpoint.start(self.pending, attempt_id=self.f.attempt_id),
                       discovery_evidence=unresolved_discovery_evidence()))
        dispatch = self.f.dispatch(first="failure" if failure else "success", second="failure")
        inventory = self.f.build(dispatch)
        prepared = self.store.update(
            self.key, expected_sha256=running.sha256,
            event=dict(running.current, reason="prepared",
                       discovery_evidence=unresolved_discovery_evidence(inventory.sha256)))
        self.f.create(inventory)
        terminal = self.store.finish_discovery(
            self.key, expected_sha256=prepared.sha256, timestamp=test_checkpoint.TIME,
            publication="published", authorized=lambda *_: True, quiescent=lambda: True)
        return inventory, terminal

    def test_pending_partial_and_explicit_cross_run(self):
        """Never treat pending as empty; pin the original attempt for a scan-only run."""
        pending = observe(self.identity, self.header)
        self.assertIsNone(pending.inventory)
        self.assertEqual(pending.checkpoints, (self.pending,))
        inventory, terminal = self.publish()
        result = observe(self.identity, self.header)
        self.assertEqual(result.inventory, inventory)
        self.assertEqual(result.checkpoints, (terminal,))
        self.assertEqual(inventory.document()["disposition"], "partial")
        scan_header = self.f.f.store.create(self.f.f.header(
            phases=("scan",), inventory_run_id=self.header.run_id,
            inventory_sha256=inventory.sha256))
        options = dict(historical_headers={self.header.run_id: self.header.sha256},
                       inventory_attempt_id=inventory.attempt_id)
        self.assertEqual(observe(self.identity, scan_header, **options).inventory, inventory)
        for changes in (dict(options, inventory_attempt_id=new_run_id()),
                        dict(options, historical_headers={}),
                        dict(options, historical_headers={self.header.run_id: "0" * 64})):
            with self.assertRaises(ResumeEvidenceError):
                observe(self.identity, scan_header, **changes)
        self.assertEqual(self.store.load(self.key), terminal)

    def test_failed_inventory_and_corruption(self):
        """Retain failed discovery and reject changed original bytes or denied scope."""
        inventory, terminal = self.publish(failure=True)
        self.assertEqual(observe(self.identity, self.header).inventory.document()["disposition"], "failed")
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header, authorize_inventory=lambda *_: False)
        path = self.f.f.root / "runs" / self.header.run_id / f"inventory-{inventory.attempt_id}.json"
        path.write_bytes(inventory.record + b"\n")
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header)
        self.assertEqual(self.store.load(self.key), terminal)

    def test_unresolved_discovery_never_selects_inventory(self):
        """A prepared attempt is not a confirmed publication."""
        running = self.store.update(
            self.key, expected_sha256=self.pending.sha256,
            event=dict(test_checkpoint.start(self.pending, attempt_id=self.f.attempt_id),
                       discovery_evidence=unresolved_discovery_evidence()))
        inventory = self.f.build()
        prepared = self.store.update(
            self.key, expected_sha256=running.sha256,
            event=dict(running.current, reason="prepared",
                       discovery_evidence=unresolved_discovery_evidence(inventory.sha256)))
        self.f.create(inventory)
        observed = observe(self.identity, self.header)
        self.assertIsNone(observed.inventory)
        self.assertEqual(observed.checkpoints, (prepared,))


class ResumeScanTests(unittest.TestCase):
    """Verify retained actual report trees and original consumer references."""

    def setUp(self):
        """Reuse real protected scan fixture with a pending discovery obligation."""
        self.f = test_scan_evidence.ScanEvidenceTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.identity = self.f.f.identity
        self.header = self.f.f.header
        self.store = self.f.store
        self.store.create(self.f.f.key, header_sha256=self.header.sha256,
                          timestamp=test_checkpoint.TIME, schema_version=3)

    def publish(self, prior=None, *, partial=False):
        """Publish exact synthetic scanner output through actual managed store."""
        expected = ("SEMGREP", "OTHER") if partial else ("SEMGREP",)
        running = self.f.start(prior, expected=expected)
        publisher, stage, manifest = self.f.stage(running, "partial" if partial else "success")
        prepared = self.f.prepare(running, manifest.sha256)
        self.f.publish(publisher, stage, manifest)
        return manifest, self.f.finish(prepared, "published")

    def test_historical_partial_and_current_success(self):
        """Verify older failed observation, not just current successful generation."""
        older, failed = self.publish(partial=True)
        newer, success = self.publish(failed)
        result = observe(self.identity, self.header, expected_keys=(self.f.key,))
        self.assertEqual(result.manifests, (older, newer))
        self.assertIn(success, result.checkpoints)
        self.assertIsNone(result.inventory)
        path = self.f.parent / older.identity.generation_id / REPORT_NAME
        artifact = failed.current["scan_evidence"]["analyzers"][0]["artifact"]["path"]
        (path / artifact).write_bytes(b"modified")
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header)
        self.assertEqual(self.store.load(self.f.key), success)

    def test_consumer_reference_and_reservation(self):
        """Correlate exact source artifact and original attempt without stream admission."""
        manifest, scan = self.publish()
        key = CheckpointKey(self.header.deployment_id, self.header.run_id, "consume", "consume_sarif",
                            project_id=self.f.key.project_id, instance_id="consumer-one",
                            scanner_instance_id=self.f.key.instance_id, analyzer_id="SEMGREP")
        pending = self.store.create(key, header_sha256=self.header.sha256, timestamp=test_checkpoint.TIME)
        artifact = scan.current["scan_evidence"]["analyzers"][0]["artifact"]
        generation = dict(scan.current["generation"], artifact_path=artifact["path"],
                          artifact_sha256=artifact["sha256"])
        running = self.store.update(
            key, expected_sha256=pending.sha256,
            event=test_checkpoint.start(pending, generation=generation,
                                        bindings={"project": "10", "context": "20", "stream": "30"}))
        uncertain = self.store.update(key, expected_sha256=running.sha256,
                                      event=abandoned_event(running, test_checkpoint.TIME))
        before = {p: p.read_bytes() for p in self.f.f.root.joinpath("runs").rglob("*.json")}
        result = observe(self.identity, self.header)
        self.assertEqual(result.manifests, (manifest,))
        self.assertIn(uncertain, result.checkpoints)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        with patch("noctis_lorica.resume_evidence.MAX_HISTORY_EVENTS", 1):
            with self.assertRaises(ResumeEvidenceError):
                observe(self.identity, self.header)
        ledger = next(self.f.f.root.joinpath("runs").glob("generation-order-*.json"))
        ledger.unlink()
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header)

    def test_mismatched_consumer_artifact_and_revoked_scope(self):
        """Reject substituted artifact digest and current read-authority revocation."""
        _, scan = self.publish()
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header, authorize_generation=lambda *_: False)
        key = CheckpointKey(self.header.deployment_id, self.header.run_id, "consume", "consume_sarif",
                            project_id=self.f.key.project_id, instance_id="consumer-one",
                            scanner_instance_id=self.f.key.instance_id, analyzer_id="SEMGREP")
        pending = self.store.create(key, header_sha256=self.header.sha256, timestamp=test_checkpoint.TIME)
        artifact = scan.current["scan_evidence"]["analyzers"][0]["artifact"]
        generation = dict(scan.current["generation"], artifact_path=artifact["path"],
                          artifact_sha256="0" * 64)
        self.store.update(key, expected_sha256=pending.sha256,
                          event=test_checkpoint.start(pending, generation=generation,
                                                      bindings={"project": "10", "context": "20", "stream": "30"}))
        with self.assertRaises(ResumeEvidenceError):
            observe(self.identity, self.header)
        self.assertEqual(self.store.load(self.f.key), scan)
