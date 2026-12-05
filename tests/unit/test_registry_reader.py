"""Exercise the read port using protected synthetic local registry fixtures."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import registry_reader
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_reader import (
    JsonRegistryReader, RegistryReadError, RegistryUninitializedError, registry_marker,
)
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_FIRST = "11111111-1111-4111-8111-111111111111"
_SECOND = "22222222-2222-4222-8222-222222222222"


class RegistryReaderTests(unittest.TestCase):
    """Check bounded local reading, identity distinction and complete validation."""

    def setUp(self):
        """Provision isolated synthetic root and obtain the real local observation."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        self.identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        self.registry = self.root / "registry"
        self.projects = self.registry / "projects"
        self.reader = JsonRegistryReader(self.identity, registry_id=_REGISTRY)

    def initialize_fixture(self):
        """Construct fixture state directly; this is not an application initializer."""
        self.projects.mkdir(parents=True)
        marker = self.registry / "identity"
        marker.write_bytes(registry_marker(self.identity, _REGISTRY))
        marker.chmod(0o600)

    def write_record(self, project_id=_FIRST, **overrides):
        """Write one synthetic version-one record with optional invalid fields."""
        record = {
            "schema_version": 1, "deployment_id": "deployment", "project_id": project_id,
            "source": {"forge_instance_id": "forge", "native_id": project_id},
            "metadata": {"namespace": "org", "name": "repo", "archived": False},
            "allocated_name": project_id, "lifecycle": "active", "consumer_bindings": [],
            "historical_sources": [], "historical_consumers": [], "historical_names": [],
        }
        record.update(overrides)
        path = self.projects / (project_id + ".json")
        path.write_text(json.dumps(record), encoding="utf-8")
        path.chmod(0o600)
        return path

    def test_uninitialized_missing_and_wrong_identity(self):
        """Independent expectation distinguishes absent new and lost existing state."""
        uninitialized = JsonRegistryReader(self.identity, registry_id=None)
        with self.assertRaises(RegistryUninitializedError):
            uninitialized.read()
        with self.assertRaises(RegistryReadError) as error:
            self.reader.read()
        self.assertNotIsInstance(error.exception, RegistryUninitializedError)
        self.assertFalse(self.registry.exists())
        self.initialize_fixture()
        with self.assertRaises(RegistryReadError):
            uninitialized.read()
        self.assertEqual(self.reader.read().records, ())
        (self.registry / "identity").write_bytes(b"wrong")
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        self.assertEqual((self.registry / "identity").read_bytes(), b"wrong")

    def test_lookup_and_order(self):
        """Return full UUID-sorted snapshots and current bindings including tombstones."""
        self.initialize_fixture()
        self.write_record(_SECOND, lifecycle="deleted")
        first = self.write_record()
        before = first.read_bytes()
        snapshot = self.reader.read()
        self.assertEqual(tuple(r.project_id for r in snapshot.records), (_FIRST, _SECOND))
        self.assertEqual(snapshot.by_id(_FIRST).project_id, _FIRST)
        self.assertEqual(snapshot.by_source(SourceBinding("forge", _SECOND)).lifecycle, "deleted")
        self.assertIsNone(snapshot.by_id(_REGISTRY))
        self.assertIsNone(snapshot.by_source(SourceBinding("other", _FIRST)))
        self.assertEqual(first.read_bytes(), before)

    def test_global_conflicts_and_filename_identity(self):
        """Reject duplicate source/name reservations and mismatched filename UUIDs."""
        self.initialize_fixture()
        self.write_record()
        for changes in ({"source": {"forge_instance_id": "forge", "native_id": _FIRST}},
                        {"allocated_name": _FIRST}, {"historical_names": [_FIRST]}):
            with self.subTest(changes=changes):
                self.write_record(_SECOND, **changes)
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
        second = self.write_record(_SECOND)
        second.write_bytes((self.projects / (_FIRST + ".json")).read_bytes())
        with self.assertRaises(RegistryReadError):
            self.reader.read()

    def test_strict_json_and_schema(self):
        """Reject ambiguous, malformed, truncated, nonfinite and unsupported input."""
        self.initialize_fixture()
        path = self.write_record()
        original = path.read_bytes()
        for invalid in (b'{', b'\xff', b'{}', original.replace(b'"schema_version": 1', b'"schema_version": 2'),
                        original.replace(b'"schema_version": 1', b'"schema_version": 1.0'),
                        original.replace(b'"schema_version": 1', b'"schema_version": NaN'),
                        original.replace(b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1')):
            with self.subTest(invalid=invalid[:50]):
                path.write_bytes(invalid)
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
                self.assertEqual(path.read_bytes(), invalid)

    def test_version_three_readback_and_numeric_boundary(self):
        """Read a migrated record without weakening strict numeric validation."""
        self.initialize_fixture()
        previous = {"forge_instance_id": "old-forge", "native_id": "42"}
        current = {"forge_instance_id": "new-forge", "native_id": "42"}
        path = self.write_record(
            schema_version=3, source=current, historical_sources=[previous],
            lifecycle_history=[], source_migration_history=[{
                "previous": previous, "current": current, "actor": "fixture-actor",
                "reason": "verified migration", "timestamp": "2026-12-04T18:19:33.942018Z",
            }],
        )
        original = path.read_bytes()
        record = self.reader.read().by_id(_FIRST)
        self.assertEqual(record.schema_version, 3)
        self.assertEqual(record.source, SourceBinding("new-forge", "42"))
        self.assertEqual(record.historical_sources, (SourceBinding("old-forge", "42"),))
        self.assertEqual(record.source_migration_history[0].reason, "verified migration")
        self.assertEqual(path.read_bytes(), original)
        for invalid in (b"0", b"6", b"3.0", b"3e0", b"-3", b"true", b"NaN"):
            with self.subTest(version=invalid):
                path.write_bytes(original.replace(b'"schema_version": 3', b'"schema_version": ' + invalid))
                with self.assertRaises(RegistryReadError):
                    self.reader.read()

    def test_version_four_readback_and_numeric_boundary(self):
        """Read a reconciled record and reject invalid version tokens or history."""
        self.initialize_fixture()
        binding = {"consumer_instance_id": "dd", "kind": "project", "native_id": "42",
                   "scanner_instance_id": None, "analyzer_id": None}
        path = self.write_record(
            schema_version=4, allocated_name="new-name", historical_names=["old-name"],
            consumer_bindings=[binding], lifecycle_history=[], source_migration_history=[],
            name_reconciliation_history=[{
                "previous": "old-name", "current": "new-name", "bindings": [binding],
                "actor": "fixture-actor", "reason": "verified native name",
                "timestamp": "2026-12-04T18:19:33.942018Z",
            }],
        )
        original = path.read_bytes()
        record = self.reader.read().by_id(_FIRST)
        self.assertEqual(record.schema_version, 4)
        self.assertEqual(record.allocated_name, "new-name")
        self.assertEqual(record.historical_names, ("old-name",))
        self.assertEqual(record.name_reconciliation_history[0].bindings, record.consumer_bindings)
        self.assertEqual(path.read_bytes(), original)
        for invalid in (b"0", b"3", b"6", b"4.0", b"4e0", b"-4", b"true", b"NaN"):
            with self.subTest(version=invalid):
                path.write_bytes(original.replace(b'"schema_version": 4', b'"schema_version": ' + invalid))
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
        document = json.loads(original)
        del document["name_reconciliation_history"]
        path.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(RegistryReadError):
            self.reader.read()

    def test_version_five_pending_and_complete(self):
        """Read exact v5 states and reject unknown or inconsistent initialization."""
        self.initialize_fixture()
        path = self.write_record(
            schema_version=5, lifecycle_history=[], source_migration_history=[],
            name_reconciliation_history=[], initialization_state="pending",
        )
        self.assertEqual(self.reader.read().by_id(_FIRST).initialization_state, "pending")
        original = json.loads(path.read_bytes())
        for value in ("complete", "unknown", None, True):
            document = dict(original, initialization_state=value)
            path.write_text(json.dumps(document), encoding="utf-8")
            if value == "complete":
                self.assertEqual(self.reader.read().by_id(_FIRST).initialization_state, "complete")
            else:
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
        del original["initialization_state"]
        path.write_text(json.dumps(original), encoding="utf-8")
        with self.assertRaises(RegistryReadError):
            self.reader.read()

    def test_unsafe_files_and_entries(self):
        """Reject links, special files, permissive modes and leftover staging."""
        self.initialize_fixture()
        path = self.write_record()
        path.chmod(0o644)
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        path.chmod(0o600)
        other = self.projects / (_SECOND + ".json")
        for make in (lambda: other.symlink_to(path), lambda: os.link(path, other), lambda: os.mkfifo(other)):
            make()
            with self.assertRaises(RegistryReadError):
                self.reader.read()
            other.unlink()
        stage = self.projects / ".noctis-record-orphan"
        stage.touch()
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        self.assertTrue(stage.exists())

    def test_limits_and_storage_change(self):
        """Fail closed on bounded limits and changed root marker."""
        self.initialize_fixture()
        self.write_record()
        for name, limit in (("MAX_PROJECTS", 0), ("MAX_RECORD_BYTES", 8), ("MAX_REGISTRY_BYTES", 8)):
            with self.subTest(name=name), patch("noctis_lorica.registry_reader." + name, limit):
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
        (self.root / ".noctis-storage-identity").write_bytes(b"wrong")
        with self.assertRaises(RegistryReadError):
            self.reader.read()

    def test_record_changed_during_snapshot(self):
        """Reject a detectable record replacement during snapshot validation."""
        self.initialize_fixture()
        path = self.write_record()
        decode = registry_reader._decode

        def changed(data, deployment_id):
            """Decode successfully, then change the fixture before final checks."""
            record = decode(data, deployment_id)
            path.write_bytes(data + b" ")
            return record

        with patch("noctis_lorica.registry_reader._decode", side_effect=changed):
            with self.assertRaisesRegex(RegistryReadError, "changed"):
                self.reader.read()

    def test_missing_or_linked_projects_directory(self):
        """An initialized marker cannot excuse absent or linked projects storage."""
        self.initialize_fixture()
        self.projects.rmdir()
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        self.projects.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        self.assertTrue(self.projects.is_symlink())


if __name__ == "__main__":
    unittest.main()
