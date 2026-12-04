"""Verify explicit lifecycle decisions and atomic audit history on local storage."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.record_publication import RecordPublicationError, IndeterminatePublicationError
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand, RegistryMutationError
from noctis_lorica.registry_reader import JsonRegistryReader, RegistryReadError, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_SOURCE = SourceBinding("forge", "native")
_METADATA = SourceMetadata("org", "repo", True)


class LifecycleTests(unittest.TestCase):
    """Exercise authorized changes, protected history and failure semantics."""

    def setUp(self):
        """Provision an isolated synthetic initialized registry and one active project."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        projects = self.root / "registry/projects"
        projects.mkdir(parents=True)
        marker = projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, _REGISTRY))
        marker.chmod(0o600)
        (self.root / "locks").mkdir(mode=0o770)
        self.reader = JsonRegistryReader(identity, registry_id=_REGISTRY)
        self.writer = JsonRegistryWriter(identity, registry_id=_REGISTRY, timeout_seconds=1)
        with self.writer.transaction() as transaction:
            self.original = transaction.register(_SOURCE, _METADATA, "example")
        self.path = projects / (self.original.project_id + ".json")
        self.authorizer = Mock(return_value=True)

    def command(self, record, action, **changes):
        """Build a scoped administrative request with synthetic audit metadata."""
        return replace(LifecycleCommand(record.deployment_id, record.project_id, action,
                                        "operator", "maintenance"), **changes)

    def transition(self, record, action, **changes):
        """Execute one authorized mutation through the actual writer."""
        with self.writer.transaction() as transaction:
            result = transaction.transition(record, self.command(record, action, **changes),
                                            authorize=self.authorizer)
        return result

    def test_transition_table_and_durable_history(self):
        """Archive, restore, and delete retain identity and append exact audit events."""
        self.assertEqual(json.loads(self.path.read_bytes())["schema_version"], 1)
        archived = self.transition(self.original, "archive")
        before = self.path.read_bytes()
        self.assertEqual(self.transition(archived, "archive"), archived)
        self.assertEqual(self.path.read_bytes(), before)
        restored = self.transition(archived, "restore")
        deleted = self.transition(restored, "delete")
        self.assertEqual(self.transition(deleted, "delete"), deleted)
        self.assertEqual(deleted.schema_version, 2)
        self.assertEqual(deleted.project_id, self.original.project_id)
        self.assertEqual(deleted.source, _SOURCE)
        self.assertEqual(deleted.metadata, _METADATA)
        self.assertEqual(deleted.allocated_name, "example")
        self.assertEqual([(e.previous, e.action, e.current) for e in deleted.lifecycle_history],
                         [("active", "archive", "archived"), ("archived", "restore", "active"),
                          ("active", "delete", "deleted")])
        for event in deleted.lifecycle_history:
            self.assertEqual((event.actor, event.reason), ("operator", "maintenance"))
            self.assertTrue(event.timestamp.endswith("Z"))
        self.assertEqual(self.reader.read().records, (deleted,))
        with self.writer.transaction() as transaction:
            self.assertEqual(transaction.register(_SOURCE, _METADATA, "other"), deleted)
        for action in ("restore", "archive"):
            with self.assertRaises(RegistryMutationError):
                self.transition(deleted, action)
        self.assertEqual(self.reader.read().records, (deleted,))
        self.assertEqual(self.authorizer.call_count, 7)

    def test_authorization_and_stale_target(self):
        """Reject denial, policy failure, wrong target and stale previous values."""
        before = self.path.read_bytes()
        self.authorizer.return_value = 1
        with self.assertRaises(RegistryMutationError):
            self.transition(self.original, "archive")
        self.authorizer.side_effect = RuntimeError("synthetic-secret")
        with self.assertRaisesRegex(RegistryMutationError, "authorization unavailable"):
            self.transition(self.original, "archive")
        self.authorizer.side_effect = None
        self.authorizer.return_value = True
        with self.assertRaises(RegistryMutationError):
            self.transition(self.original, "restore")
        with self.assertRaises(RegistryMutationError):
            self.transition(self.original, "archive", deployment_id="other")
        self.assertEqual(self.path.read_bytes(), before)
        archived = self.transition(self.original, "archive")
        with self.assertRaises(RegistryMutationError):
            self.transition(self.original, "delete")
        self.authorizer.return_value = False
        with self.assertRaises(RegistryMutationError):
            self.transition(archived, "archive")
        self.assertEqual(self.reader.read().records, (archived,))

    def test_legacy_archive_and_history_validation(self):
        """Upgrade a legacy archived record without inventing prior events."""
        document = json.loads(self.path.read_bytes())
        document["lifecycle"] = "archived"
        self.path.write_text(json.dumps(document), encoding="utf-8")
        legacy = self.reader.read().records[0]
        restored = self.transition(legacy, "restore")
        self.assertEqual(len(restored.lifecycle_history), 1)
        self.assertEqual(restored.lifecycle_history[0].previous, "archived")
        original = self.path.read_bytes()
        for change in (dict(lifecycle="deleted"), dict(lifecycle_history=[]), dict(schema_version=1)):
            with self.subTest(change=change):
                value = json.loads(original)
                value.update(change)
                self.path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(RegistryReadError):
                    self.reader.read()
        value = json.loads(original)
        value["lifecycle_history"].append(dict(value["lifecycle_history"][0]))
        self.path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaises(RegistryReadError):
            self.reader.read()
        value = json.loads(original)
        value["lifecycle_history"][0]["timestamp"] = "2026-99-99T00:00:00.000000Z"
        self.path.write_text(json.dumps(value), encoding="utf-8")
        with self.assertRaises(RegistryReadError):
            self.reader.read()

    def test_history_protection_and_disclosure(self):
        """Ordinary updates cannot rewrite audit entries or persist recognized secrets."""
        archived = self.transition(self.original, "archive")
        modified = replace(archived, lifecycle_history=(replace(archived.lifecycle_history[0], reason="other"),))
        with self.writer.transaction() as transaction:
            with self.assertRaises(RegistryMutationError):
                transaction.update(archived, modified)
        before = self.path.read_bytes()
        with self.assertRaises(ApplicationError):
            self.transition(archived, "delete", reason="Authorization: synthetic-secret")
        self.assertEqual(self.path.read_bytes(), before)
        renamed = replace(archived, metadata=replace(_METADATA, name="new"))
        with self.writer.transaction() as transaction:
            transaction.update(archived, renamed)
        self.assertEqual(self.reader.read().records, (renamed,))
        deleted = self.transition(renamed, "delete")
        self.assertEqual(deleted.lifecycle, "deleted")
        self.assertEqual(deleted.lifecycle_history[:-1], renamed.lifecycle_history)
        self.assertEqual(deleted.lifecycle_history[-1].previous, "archived")

    def test_publication_failures(self):
        """A failed stage preserves both state and history; readback failure is uncertain."""
        before = self.path.read_bytes()
        with patch("noctis_lorica.record_publication.os.fsync", side_effect=OSError("fixture failure")):
            with self.assertRaises(RecordPublicationError) as error:
                self.transition(self.original, "archive")
            self.assertNotIsInstance(error.exception, IndeterminatePublicationError)
        self.assertEqual(self.path.read_bytes(), before)
        real_read = self.writer._reader.read
        with self.assertRaises(IndeterminatePublicationError):
            with self.writer.transaction() as transaction:
                with patch.object(self.writer._reader, "read", side_effect=[real_read(), RegistryReadError("failure")]):
                    transaction.transition(self.original, self.command(self.original, "archive"),
                                           authorize=self.authorizer)
        observed = self.reader.read().records[0]
        self.assertEqual(observed.lifecycle, "archived")
        self.assertEqual(len(observed.lifecycle_history), 1)


if __name__ == "__main__":
    unittest.main()
