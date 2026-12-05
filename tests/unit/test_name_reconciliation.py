"""Exercise explicit name reconciliation with real registry and synthetic HTTPS."""

import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_provision import ProductAdoption
from noctis_lorica.coordinated_names import NameClaim
from noctis_lorica.coordination import CoordinationTimeout, FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _write_record
from noctis_lorica.name_reconciliation import ReconciliationDestination, reconcile_project_name
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_cli import _project_view
from noctis_lorica.registry_mutation import LifecycleCommand, NameReconciliationCommand, SourceMigrationCommand
from test_defectdojo_client import response
from test_defectdojo_provision import _page
import test_defectdojo_provision


class NameReconciliationTests(unittest.TestCase):
    """Exercise native verification, immutable associations and audited persistence."""

    def setUp(self):
        """Initialize and explicitly adopt a synthetic existing Product."""
        self.f = test_defectdojo_provision.ProductProvisioningTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.initialize()
        self.target = "existing-product"
        self.product = dict(self.f.product_row, name=self.target)
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.product)]
        result = self.f.provisioner.adopt(ProductAdoption(
            self.f.work, 42, self.target, 2, "Source Repositories",
            "fixture-operator", "verified ownership"), authorize_adoption=lambda *_: True)
        self.assertEqual(result.status, "adopted")
        self.record = self.f.fixture.reader.read().by_id(self.f.work.project_id)
        self.binding = result.binding
        self.command = NameReconciliationCommand(
            self.record.deployment_id, self.record.project_id, self.record.allocated_name,
            self.target, (self.binding,), "fixture-operator", "align with verified native Product",
        )
        self.coordinator = FilesystemCoordinator(self.f.identity)
        self.authorize = Mock(return_value=True)
        self.f.factory.reset_mock()
        self.f.connection.request.reset_mock()
        self.before_intent = self.f.state()

    def replies(self, *, detail=None, rows=None):
        """Supply fresh native Type, detail and exhausted exact-name list evidence."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.product if detail is None else detail),
            response(_page([self.product] if rows is None else rows)),
        ]

    def verify(self, record, command):
        """Observe through the real scoped adapter outside registry coordination."""
        with self.f.fixture.writer.transaction() as transaction:
            self.assertEqual(transaction.snapshot.by_id(record.project_id), record)
        for key in (LockKey("name-allocation"), self.f.lock):
            with self.assertRaises(CoordinationTimeout):
                with self.coordinator.acquire(key, timeout_seconds=0):
                    self.fail("missing reconciliation coordination")
        return self.f.provisioner.verify_name_reconciliation(
            self.f.work, record, command, product_type_id=2,
            product_type_name="Source Repositories")

    def reconcile(self, command=None, *, claims=(), verify=None):
        """Invoke the actual application composition with independent test authority."""
        return reconcile_project_name(
            self.command if command is None else command,
            destinations=(ReconciliationDestination(self.binding, verify or self.verify),),
            claims=claims, writer=self.f.fixture.writer, coordinator=self.coordinator,
            timeout_seconds=0, authorize=self.authorize,
        )

    def assert_unchanged(self):
        """Verify rejected operations neither replace the record nor change intent."""
        self.assertEqual(self.f.fixture.reader.read().by_id(self.record.project_id), self.record)
        self.assertEqual(self.f.state(), self.before_intent)
        self.assertTrue(all(call.args[0] == "GET" for call in self.f.connection.request.call_args_list))

    def test_reconcile_then_retain_native_identity(self):
        """Publish a version-four record, preserve intent, and retain native lookup."""
        self.replies()
        updated = self.reconcile()
        self.assertEqual(updated.schema_version, 4)
        self.assertEqual(updated.project_id, self.record.project_id)
        self.assertEqual(updated.consumer_bindings, self.record.consumer_bindings)
        self.assertEqual(updated.allocated_name, self.target)
        self.assertEqual(updated.historical_names, self.record.historical_names + (self.record.allocated_name,))
        event, = updated.name_reconciliation_history
        self.assertEqual((event.previous, event.current, event.bindings, event.actor),
                         (self.record.allocated_name, self.target, (self.binding,), self.command.actor))
        self.assertEqual(self.f.fixture.reader.read().by_id(updated.project_id), updated)
        self.assertEqual(_project_view(updated)["name_reconciliation_history"][0]["bindings"][0]["native_id"], "42")
        self.assertEqual(self.f.state(), self.before_intent)
        self.f.connection.getresponse.side_effect = [response(self.f.type_row), response(self.product)]
        self.assertEqual(self.f.provision().binding, self.binding)
        self.assertTrue(all(call.args[0] == "GET" for call in self.f.connection.request.call_args_list))
        with self.assertRaises(ApplicationError):
            self.reconcile()

    def test_conflict_and_pending_claim(self):
        """Reject local historical/current or pending name conflicts without remote reads."""
        claim = NameClaim(SourceBinding("forge", "pending"), self.target.upper())
        with self.assertRaises(ApplicationError):
            self.reconcile(claims=(claim,))
        with self.f.fixture.writer.transaction() as transaction:
            transaction.register(SourceBinding("forge", "other"), self.record.metadata, self.target)
        with self.assertRaises(ApplicationError):
            self.reconcile()
        self.f.factory.assert_not_called()
        self.assert_unchanged()

    def test_native_and_occupancy_mismatch(self):
        """Unknown or different identity, name, parent, duplicates and absence fail."""
        for detail, rows in (
            (dict(self.product, id=43), None), (dict(self.product, name="different"), None),
            (dict(self.product, prod_type=3), None), (self.product, []),
            (self.product, [dict(self.product, id=43)]),
            (self.product, [self.product, self.product]),
        ):
            with self.subTest(detail=detail, rows=rows):
                self.replies(detail=detail, rows=rows)
                with self.assertRaises(ApplicationError):
                    self.reconcile()
                self.assert_unchanged()
        self.f.connection.getresponse.side_effect = [response(self.f.type_row), response({}, status=404)]
        with self.assertRaises(ApplicationError):
            self.reconcile()
        self.assert_unchanged()

    def test_unresolved_product_intent(self):
        """Reject an interrupted prior operation even if a binding is visible."""
        unresolved = dict(self.before_intent, state="adopting", native_id=None)
        _write_record(self.f.identity, self.f.name, unresolved, create=False, mode=0o600)
        self.before_intent = unresolved
        with self.assertRaises(ApplicationError):
            self.reconcile()
        self.f.factory.assert_not_called()
        self.assert_unchanged()

    def test_authority_revoked_and_stale_snapshot(self):
        """Reject authority withdrawn after remote verification and concurrent local changes."""
        self.replies()
        self.authorize.side_effect = [True, False]
        with self.assertRaises(ApplicationError):
            self.reconcile()
        self.assert_unchanged()
        self.authorize.side_effect = None

        def changed(record, command):
            """Model an unrelated registry writer during the unlocked observation."""
            with self.f.fixture.writer.transaction() as transaction:
                transaction.register(SourceBinding("forge", "another"), record.metadata, "other-name")
            return True

        with self.assertRaisesRegex(ApplicationError, "registry changed"):
            self.reconcile(verify=changed)
        self.assert_unchanged()

    def test_schema_history_survives_later_transitions(self):
        """Preserve the v4 audit through subsequent source and lifecycle transitions."""
        self.replies()
        updated = self.reconcile()
        writer = self.f.fixture.writer
        migration = SourceMigrationCommand(updated.deployment_id, updated.project_id, updated.source,
                                           SourceBinding("forge", "migrated"), "operator", "verified migration")
        with writer.transaction() as transaction:
            migrated = transaction.migrate_source(updated, migration, updated.metadata, authorize=lambda *_: True)
        self.assertEqual(migrated.schema_version, 4)
        self.assertEqual(migrated.name_reconciliation_history, updated.name_reconciliation_history)
        with writer.transaction() as transaction:
            archived = transaction.transition(migrated, LifecycleCommand(
                migrated.deployment_id, migrated.project_id, "archive", "operator", "retire"),
                authorize=lambda *_: True)
        self.assertEqual(archived.name_reconciliation_history, updated.name_reconciliation_history)
        self.assertEqual(self.f.fixture.reader.read().by_id(updated.project_id), archived)
        path = self.f.root / "registry/projects" / (updated.project_id + ".json")
        document = json.loads(path.read_bytes())
        document["name_reconciliation_history"][0]["current"] = "wrong"
        path.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(ApplicationError):
            self.f.fixture.reader.read()

    def test_publication_failure_and_lock_conflict(self):
        """Preserve prior state on prepublication failure and reject lock contention."""
        with self.coordinator.acquire(self.f.lock, timeout_seconds=0):
            with self.assertRaises(CoordinationTimeout):
                self.reconcile()
        self.f.factory.assert_not_called()
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic prepublication failure")):
            with self.assertRaises(ApplicationError):
                self.reconcile()
        self.assert_unchanged()
