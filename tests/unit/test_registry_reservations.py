"""Verify durable reservation queries independent of report retention."""

import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.name_allocation import select_automatic_name
from noctis_lorica.project_registry import (
    ConsumerBinding, ProjectRecord, RegistryValidationError, SourceBinding, SourceMetadata,
)
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_FIRST = "11111111-1111-4111-8111-111111111111"
_SECOND = "22222222-2222-4222-8222-222222222222"
_THIRD = "33333333-3333-4333-8333-333333333333"
_METADATA = SourceMetadata("org", "repo", False)


class ReservationTests(unittest.TestCase):
    """Read actual persisted current and retired identities across all states."""

    def setUp(self):
        """Provision a synthetic registry with active, archived and deleted owners."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        marker = self.root / ".noctis-storage-identity"
        marker.write_bytes(storage_marker("deployment", _STORAGE))
        identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        self.projects = self.root / "registry/projects"
        self.projects.mkdir(parents=True)
        marker = self.projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, _REGISTRY))
        marker.chmod(0o600)
        (self.root / "locks").mkdir(mode=0o770)
        self.reader = JsonRegistryReader(identity, registry_id=_REGISTRY)
        self.writer = JsonRegistryWriter(identity, registry_id=_REGISTRY, timeout_seconds=1)
        self.active = ProjectRecord(1, "deployment", _FIRST, SourceBinding("forge-a", "007"),
                                    _METADATA, "example", "active", (), (), (), ())
        self.archived = ProjectRecord(1, "deployment", _SECOND, SourceBinding("forge-b", "007"),
                                      _METADATA, "example-1", "archived",
                                      (ConsumerBinding("dd", "project", "42", None, None),), (), (), ())
        self.retired = ConsumerBinding("dd", "stream", "42", "scanner", "old-analyzer")
        self.deleted = ProjectRecord(1, "deployment", _THIRD, SourceBinding("forge-a", "deleted"),
                                     _METADATA, "example-2", "deleted",
                                     (ConsumerBinding("other-dd", "project", "42", None, None),),
                                     (SourceBinding("forge-a", "retired"),), (self.retired,), ("Former", "EXAMPLE"))
        for record in (self.deleted, self.active, self.archived):
            self.write_record(record)

    def write_record(self, record):
        """Write a protected legacy fixture without inventing audit events."""
        document = asdict(record)
        del document["lifecycle_history"]
        del document["source_migration_history"]
        del document["name_reconciliation_history"]
        del document["initialization_state"]
        path = self.projects / (record.project_id + ".json")
        path.write_text(json.dumps(document), encoding="utf-8")
        path.chmod(0o600)

    def test_sources_and_consumer_native_identity(self):
        """Keep installations, kinds and native identities distinct regardless of state."""
        snapshot = self.reader.read()
        for record in (self.active, self.archived, self.deleted):
            match, = snapshot.source_reservations(record.source)
            self.assertEqual((match.record, match.value, match.historical), (record, record.source, False))
        match, = snapshot.source_reservations(self.deleted.historical_sources[0])
        self.assertEqual(match.record, self.deleted)
        self.assertTrue(match.historical)
        self.assertIsNone(snapshot.by_source(match.value))
        match, = snapshot.consumer_reservations("dd", "stream", "42")
        self.assertEqual((match.record, match.value, match.historical), (self.deleted, self.retired, True))
        match, = snapshot.consumer_reservations("dd", "project", "42")
        self.assertEqual((match.record, match.historical), (self.archived, False))
        match, = snapshot.consumer_reservations("other-dd", "project", "42")
        self.assertEqual(match.record, self.deleted)
        self.assertEqual(snapshot.consumer_reservations("dd", "context", "42"), ())
        self.assertEqual(snapshot.source_reservations(SourceBinding("forge-a", "7")), ())

    def test_names_and_conflicting_allocations(self):
        """Expose all legacy case variants and reserve names without reclaiming gaps."""
        snapshot = self.reader.read()
        matches = snapshot.name_reservations("Example")
        self.assertEqual([(m.record.project_id, m.value, m.historical) for m in matches],
                         [(_FIRST, "example", False), (_THIRD, "EXAMPLE", True)])
        self.assertEqual(snapshot.name_reservations("former")[0].record, self.deleted)
        self.assertEqual(snapshot.name_reservations("example_1"), ())
        self.assertEqual(select_automatic_name("example", occupied=snapshot.occupied_names), "example-3")
        for source, name in ((self.deleted.historical_sources[0], "new"),
                             (SourceBinding("forge-a", "new"), "former"),
                             (SourceBinding("forge-a", "new"), "EXAMPLE-2")):
            with self.assertRaises(ApplicationError):
                with self.writer.transaction() as mutation:
                    mutation.register(source, _METADATA, name)
        with self.assertRaises(RegistryValidationError):
            with self.writer.transaction() as mutation:
                binding = replace(self.retired, analyzer_id="new-analyzer")
                mutation.update(self.active, replace(self.active, consumer_bindings=(binding,)))
        self.assertEqual(self.reader.read().records, snapshot.records)

    def test_report_expiry_fixture_preserves_reservations(self):
        """Remove only synthetic report evidence; verify all registry bytes survive."""
        snapshot = self.reader.read()
        before = {p.name: p.read_bytes() for p in self.projects.iterdir()}
        generation = self.root / "reports" / self.deleted.project_id / "fixture-run" / "fixture-generation"
        generation.mkdir(parents=True)
        report = generation / "synthetic.sarif"
        report.write_text("{}", encoding="utf-8")
        # Model expiry of one known fixture, not the operational retention algorithm.
        report.unlink()
        generation.rmdir()
        after = self.reader.read()
        self.assertEqual(after.records, snapshot.records)
        self.assertEqual(after.occupied_names, snapshot.occupied_names)
        self.assertEqual(after.source_reservations(self.deleted.historical_sources[0]),
                         snapshot.source_reservations(self.deleted.historical_sources[0]))
        self.assertEqual(after.consumer_reservations("dd", "stream", "42"),
                         snapshot.consumer_reservations("dd", "stream", "42"))
        self.assertEqual({p.name: p.read_bytes() for p in self.projects.iterdir()}, before)

    def test_invalid_query_inputs(self):
        """Reject malformed native IDs, kinds and names using fixed validation errors."""
        snapshot = self.reader.read()
        for call in (lambda: snapshot.source_reservations("007"),
                     lambda: snapshot.consumer_reservations("dd", "unknown", "42"),
                     lambda: snapshot.consumer_reservations("dd", "project", 42),
                     lambda: snapshot.consumer_reservations("DD", "project", "42"),
                     lambda: snapshot.name_reservations("")):
            with self.assertRaises(RegistryValidationError):
                call()


if __name__ == "__main__":
    unittest.main()
