"""Verify explicit binding migration on isolated initialized registry storage."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import (
    ConsumerBinding, RegistryValidationError, SourceBinding, SourceMetadata,
    SourceMigrationEvent, parse_project_record,
)
from noctis_lorica.record_publication import RecordPublicationError
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand, SourceMigrationCommand
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.source_migration import migrate_source
from noctis_lorica.storage_preflight import preflight_storage, storage_marker


class SourceMigrationTests(unittest.TestCase):
    """Exercise durable migration, exact authorization and rollback boundaries."""

    def setUp(self) -> None:
        """Create an isolated registry and synthetic target configuration."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        storage_id = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
        registry_id = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
        (root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", storage_id))
        identity = preflight_storage(root, deployment_id="deployment", storage_id=storage_id)
        self.projects = root / "registry/projects"
        self.projects.mkdir(parents=True)
        marker = self.projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, registry_id))
        marker.chmod(0o600)
        (root / "locks").mkdir(mode=0o770)
        self.writer = JsonRegistryWriter(identity, registry_id=registry_id, timeout_seconds=1)
        self.reader = JsonRegistryReader(identity, registry_id=registry_id)
        self.previous = SourceBinding("old-forge", "42")
        self.target = SourceBinding("new-forge", "42")
        with self.writer.transaction() as transaction:
            original = transaction.register(self.previous, SourceMetadata("org", "repo", False), "allocated")
        self.original = replace(original, consumer_bindings=(
            ConsumerBinding("dd", "project", "product-42", None, None),
        ))
        with self.writer.transaction() as transaction:
            transaction.update(original, self.original)
        self.path = self.projects / (self.original.project_id + ".json")
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings.update(deployment_id="deployment", enabled=True)
        self.settings["instances"] = [{
            "id": "configured-new", "plugin": "synthetic", "kind": "forge", "enabled": True,
            "required_capabilities": ["discover_repositories"], "configuration": {},
            "forge_instance_id": "new-forge", "accounts": [
                {"id": "personal", "credential_id": "reference", "namespaces": ["new"],
                 "include": ["*"], "exclude": []}],
        }]
        self.context = OperationContext(
            "deployment", "configured-new", "forge", "discover_repositories", "request-1",
            forge_instance_id="new-forge", account_id="personal", namespace="new",
        )
        self.observation = {
            "native_id": "42", "namespace": "new", "name": "repo", "canonical_path": "new/repo",
            "clone_url": "https://forge.example.invalid/new/repo.git", "default_branch": "main",
            "source_state": "unresolved", "revision": None, "archived": False, "fork": False, "private": False,
        }
        self.command = SourceMigrationCommand(
            "deployment", original.project_id, self.previous, self.target, "fixture-actor", "verified migration",
        )

    def migrate(self, command=None, *, authorize=lambda *args: True):
        """Invoke migration with explicit synthetic verification collaborators.

        :param command: Explicit migration request, or the fixture request.
        :param authorize: Independent synthetic authorization callback.
        :returns: Published record.
        """
        return migrate_source(self.writer, self.command if command is None else command,
                              self.context, self.observation,
                              current_configuration=lambda: ForgeConfiguration(self.settings),
                              authorize=authorize)

    def test_migration_and_lifecycle_preserve_history(self) -> None:
        """Publish identity change and event together; preserve existing associations."""
        migrated = self.migrate()
        self.assertEqual(migrated.schema_version, 3)
        self.assertEqual(migrated.project_id, self.original.project_id)
        self.assertEqual(migrated.allocated_name, self.original.allocated_name)
        self.assertEqual(migrated.consumer_bindings, self.original.consumer_bindings)
        self.assertEqual(migrated.source, self.target)
        self.assertEqual(migrated.historical_sources, (self.previous,))
        self.assertEqual(migrated.source_migration_history[0].reason, "verified migration")
        self.assertEqual(self.reader.read().by_id(migrated.project_id), migrated)
        self.assertEqual(self.reader.read().source_reservations(self.previous)[0].record, migrated)
        with self.assertRaises(ApplicationError):
            with self.writer.transaction() as transaction:
                transaction.register(self.previous, self.original.metadata, "other")
        with self.assertRaises(ApplicationError):
            self.migrate()
        with self.assertRaises(ApplicationError):
            with self.writer.transaction() as transaction:
                transaction.update(migrated, replace(migrated, source_migration_history=()))
        command = LifecycleCommand("deployment", migrated.project_id, "archive", "actor", "reason")
        with self.writer.transaction() as transaction:
            archived = transaction.transition(migrated, command, authorize=lambda *args: True)
        self.assertEqual(archived.schema_version, 3)
        self.assertEqual(archived.source_migration_history, migrated.source_migration_history)
        self.assertEqual(self.reader.read().by_id(migrated.project_id), archived)

    def test_conflicts_and_denial(self) -> None:
        """Reject unknown/mismatched targets, revoked policy and reserved bindings."""
        before = self.path.read_bytes()
        for command in (replace(self.command, project_id="cccccccc-cccc-4ccc-cccc-cccccccccccc"),
                        replace(self.command, target=SourceBinding("new-forge", "43"))):
            with self.assertRaises(ApplicationError):
                self.migrate(command)
        with self.assertRaises(ApplicationError):
            self.migrate(authorize=lambda *args: False)
        self.settings["instances"][0]["accounts"][0]["include"] = []
        with self.assertRaises(ApplicationError):
            self.migrate()
        self.settings["instances"][0]["accounts"][0]["include"] = ["*"]
        with self.writer.transaction() as transaction:
            transaction.register(self.target, SourceMetadata("new", "repo", False), "other")
        with self.assertRaises(ApplicationError):
            self.migrate()
        self.assertEqual(self.path.read_bytes(), before)

    def test_failed_publication_and_invalid_history(self) -> None:
        """Preserve original bytes on prepublication failure; reject broken audit chains."""
        before = self.path.read_bytes()
        with patch("noctis_lorica.record_publication.os.fsync", side_effect=OSError("fixture failure")):
            with self.assertRaises(RecordPublicationError):
                self.migrate()
        self.assertEqual(self.path.read_bytes(), before)
        self.migrate()
        document = json.loads(self.path.read_bytes())
        document["source_migration_history"][0]["current"]["native_id"] = "wrong"
        with self.assertRaises(ApplicationError):
            parse_project_record(document, deployment_id="deployment")


    def test_migration_event_timestamp(self) -> None:
        """Accept canonical UTC timestamps and reject malformed audit values."""
        timestamp = "2026-12-04T18:19:33.942018Z"
        event = SourceMigrationEvent(self.previous, self.target, "actor", "reason", timestamp)
        self.assertEqual(event.timestamp, timestamp)
        for invalid in (
            "2026-12-04T18:19:33Z",
            "2026-12-04T18:19:33x942018Z",
            "2026-12-04T18:19:33.942018+00:00",
            "2026-02-30T18:19:33.942018Z",
        ):
            with self.subTest(timestamp=invalid), self.assertRaises(RegistryValidationError):
                replace(event, timestamp=invalid)
