"""Exercise coordinated single-record mutation on isolated local storage."""

import multiprocessing
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.coordination import CoordinationTimeout, FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding, SourceMetadata
from noctis_lorica.record_publication import IndeterminatePublicationError, RecordPublicationError
from noctis_lorica.registry_mutation import JsonRegistryWriter, RegistryMutationError
from noctis_lorica.registry_reader import JsonRegistryReader, RegistryReadError, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_SOURCE = SourceBinding("forge", "native")
_METADATA = SourceMetadata("org", "repo", False)


def register_worker(root, native_id, start, result):
    """Register independently after the parent releases the start gate."""
    try:
        identity = preflight_storage(root, deployment_id="deployment", storage_id=_STORAGE)
        if not start.poll(10):
            raise RuntimeError("fixture start timeout")
        start.recv()
        writer = JsonRegistryWriter(identity, registry_id=_REGISTRY, timeout_seconds=5)
        with writer.transaction() as transaction:
            record = transaction.register(SourceBinding("forge", native_id), _METADATA, "example")
        result.send(("ok", record.project_id))
    except ApplicationError:
        result.send(("rejected", None))
    finally:
        start.close()
        result.close()


class RegistryMutationTests(unittest.TestCase):
    """Verify local exclusion, immutable identity and bounded atomic publication."""

    def setUp(self):
        """Provision synthetic initialized registry and protected lock directory."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        self.identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        self.projects = self.root / "registry/projects"
        self.projects.mkdir(parents=True)
        marker = self.projects.parent / "identity"
        marker.write_bytes(registry_marker(self.identity, _REGISTRY))
        marker.chmod(0o600)
        (self.root / "locks").mkdir(mode=0o770)
        self.reader = JsonRegistryReader(self.identity, registry_id=_REGISTRY)
        self.writer = JsonRegistryWriter(self.identity, registry_id=_REGISTRY, timeout_seconds=1)

    def register(self, source=_SOURCE, name="example"):
        """Register through the real mutation scope and await release."""
        with self.writer.transaction() as transaction:
            record = transaction.register(source, _METADATA, name)
        return record

    def test_registration_and_scope_lifetime(self):
        """Repeat observations preserve UUID and fields; no second attempt is allowed."""
        with self.writer.transaction() as transaction:
            self.assertEqual(transaction.snapshot.records, ())
            record = transaction.register(_SOURCE, _METADATA, "example")
            with self.assertRaises(RegistryMutationError):
                transaction.register(_SOURCE, _METADATA, "new")
        with self.assertRaises(RegistryMutationError):
            transaction.register(_SOURCE, _METADATA, "new")
        path = self.projects / (record.project_id + ".json")
        before = path.read_bytes()
        self.assertEqual(self.register(name="new"), record)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.reader.read().records, (record,))

    def test_stale_and_protected_updates(self):
        """Reject stale expected values and changes to protected associations."""
        original = self.register()
        renamed = replace(original, metadata=replace(_METADATA, name="renamed"))
        with self.writer.transaction() as transaction:
            self.assertEqual(transaction.update(original, renamed), renamed)
        with self.writer.transaction() as transaction:
            with self.assertRaises(RegistryMutationError):
                transaction.update(original, original)
        for candidate in (replace(renamed, allocated_name="new"), replace(renamed, lifecycle="deleted"),
                          replace(renamed, source=SourceBinding("forge", "other")),
                          replace(renamed, historical_names=("former",)),
                          replace(renamed, project_id="11111111-1111-4111-8111-111111111111")):
            with self.writer.transaction() as transaction:
                with self.assertRaises(RegistryMutationError):
                    transaction.update(renamed, candidate)
        self.assertEqual(self.reader.read().records, (renamed,))

    def test_reservations_and_consumer_uniqueness(self):
        """Protect historical names, source IDs, tombstones and existing consumer bindings."""
        first = self.register()
        second = self.register(SourceBinding("forge", "second"), "second")
        binding = ConsumerBinding("dd", "project", "42", None, None)
        bound = replace(first, consumer_bindings=(binding,))
        with self.writer.transaction() as transaction:
            transaction.update(first, bound)
        with self.writer.transaction() as transaction:
            with self.assertRaises(ApplicationError):
                transaction.update(second, replace(second, consumer_bindings=(binding,)))
        with self.writer.transaction() as transaction:
            with self.assertRaises(RegistryMutationError):
                transaction.update(bound, first)
        # Seed a tombstone with history: audited lifecycle transitions belong to a later task.
        import json
        path = self.projects / (bound.project_id + ".json")
        document = json.loads(path.read_bytes())
        document.update(lifecycle="deleted", historical_names=["former"],
                        historical_sources=[{"forge_instance_id": "forge", "native_id": "retired"}])
        path.write_text(json.dumps(document), encoding="utf-8")
        tombstone = self.reader.read().by_id(bound.project_id)
        self.assertEqual(self.register(), tombstone)
        for source, name in ((SourceBinding("forge", "retired"), "new"),
                             (SourceBinding("forge", "new"), "FORMER"),
                             (SourceBinding("forge", "new"), "EXAMPLE")):
            with self.assertRaises(ApplicationError):
                self.register(source, name)
        self.assertEqual(self.reader.read().by_id(bound.project_id), tombstone)

    def test_lock_and_prepublication_failure(self):
        """Contention and a failed staging operation preserve the prior record."""
        record = self.register()
        path = self.projects / (record.project_id + ".json")
        before = path.read_bytes()
        with FilesystemCoordinator(self.identity).acquire(LockKey("registry"), timeout_seconds=0):
            writer = JsonRegistryWriter(self.identity, registry_id=_REGISTRY, timeout_seconds=0)
            with self.assertRaises(CoordinationTimeout):
                with writer.transaction():
                    self.fail("contending writer admitted")
        with patch("noctis_lorica.record_publication.os.fsync", side_effect=OSError("fixture failure")):
            with self.assertRaises(RecordPublicationError) as error:
                with self.writer.transaction() as transaction:
                    transaction.update(record, replace(record, metadata=replace(_METADATA, name="new")))
            self.assertNotIsInstance(error.exception, IndeterminatePublicationError)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.projects.iterdir()), [path])

    def test_indeterminate_readback_and_missing_state(self):
        """Never assume rollback after publication; never initialize missing state."""
        record = self.register()
        replacement = replace(record, metadata=replace(_METADATA, name="new"))
        real_read = self.writer._reader.read
        with self.assertRaises(IndeterminatePublicationError):
            with self.writer.transaction() as transaction:
                with patch.object(self.writer._reader, "read", side_effect=[real_read(), RegistryReadError("failure")]):
                    transaction.update(record, replacement)
        self.assertEqual(self.reader.read().by_id(record.project_id), replacement)
        (self.projects.parent / "identity").unlink()
        with self.assertRaises(RegistryReadError):
            with self.writer.transaction():
                self.fail("missing registry admitted")
        self.assertFalse((self.projects.parent / "identity").exists())

    def test_bounds_and_credential_guard(self):
        """Reject oversized inventories and credential-shaped metadata before writes."""
        for field, limit in (("MAX_PROJECTS", 0), ("MAX_REGISTRY_BYTES", 1), ("MAX_RECORD_BYTES", 1)):
            with self.subTest(field=field), patch("noctis_lorica.registry_mutation." + field, limit):
                with self.assertRaises(RegistryMutationError):
                    self.register()
        with self.assertRaises(ApplicationError):
            self.register(SourceBinding("forge", "Authorization: synthetic-secret"))
        self.assertEqual(self.reader.read().records, ())

    def race(self, native_ids):
        """Start independent spawned processes and collect bounded results."""
        context = multiprocessing.get_context("spawn")
        workers = []
        try:
            for native_id in native_ids:
                start_receiver, start_sender = context.Pipe(duplex=False)
                result_receiver, result_sender = context.Pipe(duplex=False)
                process = context.Process(target=register_worker,
                                          args=(self.root, native_id, start_receiver, result_sender))
                process.start()
                start_receiver.close()
                result_sender.close()
                workers.append((process, start_sender, result_receiver))
            for _, start, _ in workers:
                start.send(True)
            outcomes = []
            for process, _, result in workers:
                self.assertTrue(result.poll(10), "registration result missing")
                outcomes.append(result.recv())
                process.join(5)
                self.assertEqual(process.exitcode, 0)
            return outcomes
        finally:
            for process, start, result in workers:
                if process.is_alive():
                    process.kill()
                process.join(3)
                start.close()
                result.close()
                process.close()

    def test_concurrent_duplicate_source(self):
        """Concurrent repeated native identity resolves to exactly one UUID."""
        results = self.race(("same", "same"))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0][0], "ok")
        self.assertEqual(len(self.reader.read().records), 1)

    def test_concurrent_duplicate_name(self):
        """Concurrent different sources requesting one name cannot both register."""
        results = self.race(("first", "second"))
        self.assertEqual(sorted(status for status, _ in results), ["ok", "rejected"])
        self.assertEqual(len(self.reader.read().records), 1)


if __name__ == "__main__":
    unittest.main()
