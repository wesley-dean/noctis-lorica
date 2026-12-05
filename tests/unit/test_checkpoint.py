"""Exercise durable checkpoint transitions and local coordinated publication."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.checkpoint import (
    CheckpointError, CheckpointKey, abandoned_event, advance_checkpoint,
    new_attempt_id, new_checkpoint, parse_checkpoint,
)
from noctis_lorica.checkpoint_store import (
    CheckpointConflictError, CheckpointStore, CheckpointStoreError,
    IndeterminateCheckpointPublicationError,
)
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.record_publication import IndeterminatePublicationError, RecordPublicationError
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
PROJECT = "f5ca3918-ea18-43d3-b5ba-05031525f35a"
TIME = "2026-12-04T02:00:00.000000Z"
DIGEST = "a" * 64


def start(checkpoint, *, generation=None, bindings=None, attempt_id=None):
    """Construct a synthetic running event with explicit attempt intent."""
    return dict(checkpoint.current, state="running", reason="started", timestamp=TIME,
                attempt_id=attempt_id or new_attempt_id(), generation=generation,
                bindings=bindings, remote_operation_id=None)


def finish(checkpoint, state, reason, **kwargs):
    """Construct a synthetic outcome retaining prior attempt metadata."""
    return dict(checkpoint.current, state=state, reason=reason, timestamp=TIME, **kwargs)


def generation(run_id, *, remote=False):
    """Create fictional scan or exact consumer evidence metadata."""
    return {"run_id": run_id, "generation_id": new_run_id(),
            "manifest_sha256": DIGEST if remote else None,
            "artifact_path": "reports/example.sarif" if remote else None,
            "artifact_sha256": "b" * 64 if remote else None}


class CheckpointTransitionTests(unittest.TestCase):
    """Verify transition policy without performing external work."""

    def setUp(self):
        """Prepare distinct synthetic scan and consumer identities."""
        self.run_id = new_run_id()
        self.local = CheckpointKey("deployment", self.run_id, "scan", "scan",
                                   project_id=PROJECT, instance_id="scanner")
        self.remote = CheckpointKey("deployment", self.run_id, "consume", "consume_sarif",
                                    project_id=PROJECT, instance_id="dd",
                                    scanner_instance_id="scanner", analyzer_id="SEMGREP")
        self.bindings = {"project": "10", "context": "20", "stream": "30"}

    def test_local_history_and_terminal_success(self):
        """Retain failed attempt history, allocate fresh retry generation, forbid rollback."""
        pending = new_checkpoint(self.local, DIGEST, TIME)
        first = advance_checkpoint(pending, start(pending, generation=generation(self.run_id)))
        failed = advance_checkpoint(first, abandoned_event(first, TIME))
        self.assertEqual(failed.state, "failed")
        for event in (start(failed, generation=first.current["generation"]),
                      start(failed, generation=generation(self.run_id), attempt_id=first.current["attempt_id"])):
            with self.assertRaises(CheckpointError):
                advance_checkpoint(failed, event)
        retry = advance_checkpoint(failed, start(failed, generation=generation(self.run_id)))
        evidence = dict(retry.current["generation"], manifest_sha256=DIGEST)
        success = advance_checkpoint(retry, finish(retry, "success", "confirmed", generation=evidence))
        self.assertEqual(success.document()["history"][:3], failed.document()["history"])
        self.assertEqual(parse_checkpoint(success.record), success)
        for state, reason in (("failed", "definite_failure"), ("running", "started"), ("pending", "created")):
            with self.assertRaises(CheckpointError):
                advance_checkpoint(success, finish(success, state, reason))
        self.assertEqual(pending.state, "pending")

    def test_remote_ambiguity_and_reconciliation(self):
        """Abandonment is not definite failure; reconciliation precedes retry."""
        pending = new_checkpoint(self.remote, DIGEST, TIME)
        evidence = generation(new_run_id(), remote=True)
        running = advance_checkpoint(pending, start(pending, generation=evidence, bindings=self.bindings))
        uncertain = advance_checkpoint(running, abandoned_event(running, TIME))
        self.assertEqual(uncertain.state, "indeterminate")
        for event in (start(uncertain, generation=evidence, bindings=self.bindings),
                      finish(uncertain, "failed", "definite_failure")):
            with self.assertRaises(CheckpointError):
                advance_checkpoint(uncertain, event)
        reconciled = advance_checkpoint(uncertain, finish(uncertain, "failed", "reconciled_no_effect"))
        with self.assertRaises(CheckpointError):
            advance_checkpoint(reconciled, start(reconciled, generation=generation(new_run_id(), remote=True),
                                                 bindings=self.bindings))
        retry = advance_checkpoint(reconciled, start(reconciled, generation=evidence, bindings=self.bindings))
        with self.assertRaises(CheckpointError):
            advance_checkpoint(retry, finish(retry, "success", "confirmed",
                                              bindings=dict(self.bindings, stream="different")))
        success = advance_checkpoint(uncertain, finish(uncertain, "success", "reconciled_success"))
        self.assertEqual(success.state, "success")
        self.assertEqual(len(retry.document()["history"]), 5)

    def test_invalid_transitions_and_safe_metadata(self):
        """Reject invalid state, scope, noncanonical data and known credentials."""
        pending = new_checkpoint(self.remote, DIGEST, TIME)
        for event in (finish(pending, "success", "confirmed"), finish(pending, "failed", "definite_failure"),
                      start(pending), finish(pending, "indeterminate", "abandoned_remote")):
            with self.assertRaises(CheckpointError):
                advance_checkpoint(pending, event)
        skipped = advance_checkpoint(pending, finish(pending, "skipped", "not_required"))
        with self.assertRaises(CheckpointError):
            advance_checkpoint(skipped, start(skipped, generation=generation(new_run_id(), remote=True),
                                              bindings=self.bindings))
        with self.assertRaises(CheckpointError):
            parse_checkpoint(pending.record + b"\n")
        with self.assertRaises(CheckpointError):
            parse_checkpoint(pending.record, known_credentials=("SEMGREP",))
        with self.assertRaises(CheckpointError):
            CheckpointKey("deployment", self.run_id, "consume", "consume_sarif", project_id=PROJECT)


class CheckpointStoreTests(unittest.TestCase):
    """Exercise actual local reservation, protected reads and atomic replacement."""

    def setUp(self):
        """Create synthetic original run and local storage with real locks."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for name in ("locks", "runs"):
            (self.root / name).mkdir(mode=0o700)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        settings = json.loads(fixture.read_bytes())
        settings["storage"]["root"] = str(self.root)
        for item in settings["instances"]:
            item["configuration"] = {}
        effective = resolve_configuration(settings)
        deployment, run_id = settings["deployment_id"], new_run_id()
        (self.root / MARKER_NAME).write_bytes(storage_marker(deployment, STORAGE))
        self.identity = preflight_storage(self.root, deployment_id=deployment, storage_id=STORAGE)
        configuration = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"))
        instances = tuple(sorted((InstanceIdentity(item["id"], item["plugin"], item["kind"], "1", 1,
            tuple(item["required_capabilities"]), f"/opt/noctis/{item['plugin']}/plugin.json",
            "plugin", DIGEST, DIGEST, 0o600, 0o700) for item in effective.settings["instances"]),
            key=lambda item: item.instance_id))
        self.header = RunStore(self.identity).create(build_run_header(storage_id=STORAGE,
            configuration=configuration, plugins=RunPluginIdentity(deployment, run_id, instances),
            created_at=TIME, phases=("discovery", "scan", "consume"),
            inventory_run_id=run_id, inventory_sha256=None))
        self.key = CheckpointKey(deployment, run_id, "discovery", "phase")
        self.store = CheckpointStore(self.identity)
        self.path = self.root / "runs" / run_id / self.key.filename

    def create(self):
        """Explicitly publish pending state against the original header."""
        return self.store.create(self.key, header_sha256=self.header.sha256, timestamp=TIME)

    def test_compare_and_swap_and_history(self):
        """Concurrent updates of the same old revision admit exactly one writer."""
        with self.assertRaises(CheckpointStoreError):
            self.store.load(self.key)
        pending = self.create()
        with self.assertRaises(CheckpointConflictError):
            self.create()

        def writer(_index):
            """Independently acquire and compare the same old checkpoint."""
            try:
                return CheckpointStore(self.identity).update(self.key, expected_sha256=pending.sha256,
                                                              event=start(pending)).state
            except CheckpointConflictError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(writer, range(2))), ["running", "conflict"])
        running = self.store.load(self.key)
        success = self.store.update(self.key, expected_sha256=running.sha256,
                                    event=finish(running, "success", "confirmed"))
        self.assertEqual(success.state, "success")
        self.assertEqual(success.document()["history"][:2], running.document()["history"])
        self.assertEqual(self.path.read_bytes(), success.record)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_publication_failures_and_corruption(self):
        """Preserve old bytes before replacement and classify uncertainty explicitly."""
        pending = self.create()
        with patch("noctis_lorica.checkpoint_store.publish_record",
                   side_effect=RecordPublicationError("private detail")):
            with self.assertRaisesRegex(CheckpointStoreError, "^checkpoint update rejected before replacement$"):
                self.store.update(self.key, expected_sha256=pending.sha256, event=start(pending))
        self.assertEqual(self.store.load(self.key), pending)
        with patch("noctis_lorica.checkpoint_store.publish_record",
                   side_effect=IndeterminatePublicationError("private detail")):
            with self.assertRaises(IndeterminateCheckpointPublicationError):
                self.store.update(self.key, expected_sha256=pending.sha256, event=start(pending))
        self.path.write_bytes(b"{}")
        with self.assertRaises(CheckpointStoreError):
            self.store.load(self.key)
        with self.assertRaises(CheckpointStoreError):
            self.create()

    def test_original_header_binding_and_link_safety(self):
        """Do not substitute headers, operation identities or linked state."""
        with self.assertRaises(CheckpointConflictError):
            self.store.create(self.key, header_sha256="0" * 64, timestamp=TIME)
        pending = self.create()
        external = self.root / "outside.json"
        external.write_bytes(pending.record)
        self.path.unlink()
        self.path.symlink_to(external)
        with self.assertRaises(CheckpointStoreError):
            self.store.load(self.key)
        self.assertEqual(external.read_bytes(), pending.record)
        unknown = CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "scan",
                                project_id=PROJECT, instance_id="unknown")
        with self.assertRaises(CheckpointStoreError):
            self.store.create(unknown, header_sha256=self.header.sha256, timestamp=TIME)

    def inventory(self, expected_keys=(), **overrides):
        """Inspect the fixture run with independently supplied synthetic guards."""
        options = dict(header_sha256=self.header.sha256, expected_keys=expected_keys,
                       authorize=lambda header: header == self.header,
                       integrity_verified=lambda: True, quiescent=lambda: True)
        options.update(overrides)
        return self.store.inventory(self.header.run_id, **options)

    def test_inventory_mixed_versions_and_states(self):
        """Retain exact durable histories, not inferred completion or latest state."""
        discovery = self.store.create(self.key, header_sha256=self.header.sha256,
                                      timestamp=TIME, schema_version=3)
        scan_key = CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "scan",
                                 project_id=PROJECT, instance_id="scanner-one")
        scan = self.store.create(scan_key, header_sha256=self.header.sha256,
                                 timestamp=TIME, schema_version=2)
        remote_key = CheckpointKey(self.key.deployment_id, self.key.run_id, "consume", "consume_sarif",
                                   project_id=PROJECT, instance_id="consumer-one",
                                   scanner_instance_id="scanner-one", analyzer_id="SEMGREP")
        remote = self.store.create(remote_key, header_sha256=self.header.sha256, timestamp=TIME)
        running = self.store.update(remote_key, expected_sha256=remote.sha256,
                                    event=start(remote, generation=generation(new_run_id(), remote=True),
                                                bindings={"project": "10", "context": "20", "stream": "30"}))
        unresolved = self.store.update(remote_key, expected_sha256=running.sha256,
                                       event=abandoned_event(running, TIME))
        phase_key = CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "phase")
        phase = self.store.create(phase_key, header_sha256=self.header.sha256, timestamp=TIME)
        running_phase = self.store.update(phase_key, expected_sha256=phase.sha256, event=start(phase))
        success = self.store.update(phase_key, expected_sha256=running_phase.sha256,
                                    event=finish(running_phase, "success", "confirmed"))
        expected = tuple(sorted((discovery, scan, unresolved, success), key=lambda row: row.key.filename))
        before = {p.name: p.read_bytes() for p in self.path.parent.iterdir()}
        self.assertEqual(self.inventory((remote_key, scan_key)), expected)
        self.assertEqual({p.name: p.read_bytes() for p in self.path.parent.iterdir()}, before)
        self.assertEqual(self.inventory(), expected)
        self.assertEqual(unresolved.state, "indeterminate")

    def test_inventory_empty_missing_and_authority(self):
        """An empty observation is not proof of expected required coverage."""
        self.assertEqual(self.inventory(), ())
        for options in ({"expected_keys": (self.key,)}, {"header_sha256": "0" * 64},
                        {"authorize": lambda _header: False}, {"integrity_verified": lambda: 1},
                        {"quiescent": lambda: False}, {"expected_keys": (self.key, self.key)}):
            with self.subTest(options=tuple(options)), self.assertRaises(CheckpointStoreError):
                self.inventory(**options)
        pending = self.create()
        self.assertEqual(self.inventory((self.key,)), (pending,))
        observations = iter((True, False))
        with self.assertRaises(CheckpointStoreError):
            self.inventory(quiescent=lambda: next(observations))
        with self.assertRaises(CheckpointStoreError):
            self.store.inventory(new_run_id(), header_sha256=self.header.sha256, expected_keys=(),
                                 authorize=lambda _header: True,
                                 integrity_verified=lambda: True, quiescent=lambda: True)

    def test_inventory_rejects_corruption_and_scope(self):
        """Reject malformed canonical bytes, wrong filename, header or operation scope."""
        pending = self.create()
        other = CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "phase")
        wrong_instance = CheckpointKey(self.key.deployment_id, self.key.run_id, "scan", "scan",
                                       project_id=PROJECT, instance_id="unknown")
        for payload in (b"{}", pending.record + b"\n",
                        new_checkpoint(self.key, "0" * 64, TIME).record,
                        new_checkpoint(other, self.header.sha256, TIME).record):
            self.path.write_bytes(payload)
            with self.assertRaises(CheckpointStoreError):
                self.inventory()
        self.path.write_bytes(pending.record)
        bad_path = self.path.parent / wrong_instance.filename
        bad_path.write_bytes(new_checkpoint(wrong_instance, self.header.sha256, TIME).record)
        bad_path.chmod(0o600)
        with self.assertRaises(CheckpointStoreError):
            self.inventory()
        bad_path.unlink()
        self.assertEqual(self.inventory(), (pending,))

    def test_inventory_rejects_unsafe_and_unresolved_entries(self):
        """Never ignore stages, linked records, unexpected names or unsafe modes."""
        pending = self.create()
        for name in (".noctis-record-orphan", ".noctis-inventory-" + new_run_id(),
                     "checkpoint-invalid.json", "unknown.json"):
            entry = self.path.parent / name
            entry.write_bytes(b"{}")
            entry.chmod(0o600)
            with self.assertRaises(CheckpointStoreError):
                self.inventory()
            self.assertTrue(entry.exists())
            entry.unlink()
        self.path.chmod(0o644)
        with self.assertRaises(CheckpointStoreError):
            self.inventory()
        self.path.chmod(0o600)
        external = self.root / "external.json"
        external.write_bytes(pending.record)
        self.path.unlink()
        self.path.symlink_to(external)
        with self.assertRaises(CheckpointStoreError):
            self.inventory()
        self.assertEqual(external.read_bytes(), pending.record)

    def test_inventory_bounds_and_namespace_change(self):
        """Reject overflow and a changed file or namespace before returning."""
        pending = self.create()
        with patch("noctis_lorica.checkpoint_store.MAX_RUN_ENTRIES", 1):
            with self.assertRaises(CheckpointStoreError):
                self.inventory()
        with patch("noctis_lorica.checkpoint_store.MAX_RUN_CHECKPOINT_BYTES", len(pending.record) - 1):
            with self.assertRaises(CheckpointStoreError):
                self.inventory()
        # A canonical inventory sibling is not a checkpoint or verified evidence.
        sibling = self.path.parent / ("inventory-" + new_run_id() + ".json")
        sibling.write_bytes(b"{}")
        sibling.chmod(0o600)
        self.assertEqual(self.inventory(), (pending,))
        calls = 0

        def changing_guard():
            """Simulate loss of namespace stability between guard observations."""
            nonlocal calls
            calls += 1
            if calls == 2:
                sibling.unlink()
            return True

        with self.assertRaises(CheckpointStoreError):
            self.inventory(quiescent=changing_guard)
        self.assertEqual(self.inventory(), (pending,))
