"""Exercise explicit Product adoption using real local state and fake HTTPS."""

import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_provision import ProductAdoption, ProductProvisioningError
from noctis_lorica.coordination import FilesystemCoordinator
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding
from test_defectdojo_client import response
import test_defectdojo_provision


class ProductAdoptionTests(unittest.TestCase):
    """Verify exact identity, independent permission and retained reservations."""

    def setUp(self):
        """Prepare the same real local registry and shared intent as provisioning."""
        self.f = test_defectdojo_provision.ProductProvisioningTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.initialize()
        self.authorize = Mock(return_value=True)
        self.command = ProductAdoption(
            self.f.work, 42, "existing-product", 2, "Source Repositories",
            "fixture-operator", "Independently established project ownership")
        self.product = dict(self.f.product_row, name=self.command.product_name)

    def tearDown(self):
        """Ensure the adoption operation performed no remote mutation."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))

    def replies(self, detail=None):
        """Supply the independently selected Type and Product detail observations."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.product) if detail is None else detail]

    def adopt(self, command=None):
        """Invoke the actual explicitly authorized adoption boundary."""
        return self.f.provisioner.adopt(
            self.command if command is None else command, authorize_adoption=self.authorize)

    def test_valid_adoption_and_later_native_lookup(self):
        """Persist an audited association without changing the allocated name."""
        self.replies()
        result = self.adopt()
        binding = ConsumerBinding("dd", "project", "42", None, None)
        self.assertEqual((result.status, result.binding), ("adopted", binding))
        observed = self.f.fixture.reader.read().by_id(self.f.work.project_id)
        self.assertEqual(observed, replace(self.f.fixture.original, consumer_bindings=(binding,)))
        journal = self.f.state()
        self.assertEqual(journal["state"], "adopted")
        self.assertEqual(journal["native_id"], 42)
        self.assertEqual(journal["intent"]["actor"], self.command.actor)
        self.assertEqual(journal["intent"]["reason"], self.command.reason)
        self.assertEqual(journal["intent"]["product_name"], self.command.product_name)
        self.assertEqual(journal["intent"]["name"], observed.allocated_name)
        self.assertEqual(self.authorize.call_count, 3)
        self.assertEqual([call.args[1:3] for call in self.f.factory.call_args_list],
                         [("GET", "product_types/2/"), ("GET", "products/42/")])
        self.assertEqual(self.adopt().status, "blocked")
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(dict(self.product, name="renamed"))]
        verified = self.f.provision()
        self.assertEqual((verified.status, verified.binding), ("bound", binding))
        self.assertEqual(self.f.state(), journal)

    def test_same_name_is_not_authority(self):
        """Even exact name equality cannot substitute for explicit permission."""
        self.authorize.return_value = False
        same_name = replace(self.command, product_name=self.f.fixture.original.allocated_name)
        self.assertEqual(self.adopt(same_name).status, "blocked")
        self.f.factory.assert_not_called()
        self.assertEqual(self.f.state()["state"], "ready")
        self.assertEqual(self.f.fixture.reader.read().records, (self.f.fixture.original,))

    def test_another_project_reserves_native_id(self):
        """Reject current and retired native reservations owned by another UUID."""
        writer = self.f.fixture.writer
        with writer.transaction() as transaction:
            other = transaction.register(SourceBinding("forge", "other"),
                                         self.f.fixture.original.metadata, "other-name")
        binding = ConsumerBinding("dd", "project", "42", None, None)
        with writer.transaction() as transaction:
            transaction.update(other, replace(other, consumer_bindings=(binding,)))
        before = self.f.fixture.reader.read().records
        self.assertEqual(self.adopt().status, "blocked")
        self.assertEqual(self.f.fixture.reader.read().records, before)
        self.f.factory.assert_not_called()
        # Synthetic historical fixture only: no migration interface is implied.
        path = self.f.root / "registry/projects" / (other.project_id + ".json")
        value = json.loads(path.read_bytes())
        value["historical_consumers"] = value["consumer_bindings"]
        value["consumer_bindings"] = []
        path.write_text(json.dumps(value), encoding="utf-8")
        before = self.f.fixture.reader.read().records
        self.assertEqual(self.adopt().status, "blocked")
        self.assertEqual(self.f.fixture.reader.read().records, before)
        self.assertEqual(self.f.state()["state"], "ready")
        self.f.factory.assert_not_called()

    def test_wrong_destination_and_missing_product(self):
        """Reject another destination scope and unavailable native identity."""
        wrong = replace(self.command, work=replace(self.f.work, instance_id="other-dd"))
        with self.assertRaises(ProductProvisioningError):
            self.adopt(wrong)
        self.f.factory.assert_not_called()
        for detail in (response({}, status=404), response(dict(self.product, id=43)),
                       response(dict(self.product, prod_type=3)),
                       response(dict(self.product, name="unapproved-name"))):
            self.replies(detail)
            self.assertEqual(self.adopt().status, "blocked")
            self.assertEqual(self.f.state()["state"], "ready")
        self.assertEqual(self.f.fixture.reader.read().records, (self.f.fixture.original,))

    def test_denial_after_remote_observation(self):
        """Recheck independent approval before durable local adoption."""
        self.replies()
        self.authorize.side_effect = [True, False]
        self.assertEqual(self.adopt().status, "blocked")
        self.assertEqual(self.f.state()["state"], "ready")
        self.assertEqual(self.f.fixture.reader.read().records, (self.f.fixture.original,))

    def test_interrupted_publication_blocks_both_paths(self):
        """Retain exact intent when the local binding cannot be published."""
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic write failure")):
            with self.assertRaises(ProductProvisioningError):
                self.adopt()
        before = self.f.state()
        self.assertEqual(before["state"], "adopting")
        self.assertEqual(before["intent"]["product_id"], 42)
        self.assertEqual(self.f.fixture.reader.read().records, (self.f.fixture.original,))
        calls = self.f.factory.call_count
        self.assertEqual(self.adopt().status, "indeterminate")
        self.assertEqual(self.f.provision().status, "indeterminate")
        self.assertEqual(self.f.factory.call_count, calls)
        self.assertEqual(self.f.state(), before)

    def test_final_intent_failure_preserves_binding_and_blocks_retry(self):
        """Do not undo or repeat a binding when final audit publication fails."""
        self.replies()
        from noctis_lorica.adapters import defectdojo_provision
        actual_write = defectdojo_provision._write_record

        def fail_final(identity, name, value, **kwargs):
            """Fail only after the registry update has completed."""
            if value["state"] == "adopted":
                raise ApplicationError("synthetic final audit failure")
            return actual_write(identity, name, value, **kwargs)

        with patch.object(defectdojo_provision, "_write_record", side_effect=fail_final):
            with self.assertRaises(ProductProvisioningError):
                self.adopt()
        record = self.f.fixture.reader.read().by_id(self.f.work.project_id)
        self.assertEqual(record.consumer_bindings,
                         (ConsumerBinding("dd", "project", "42", None, None),))
        self.assertEqual(self.f.state()["state"], "adopting")
        self.assertEqual(self.f.provision().status, "indeterminate")
        self.assertEqual(self.adopt().status, "indeterminate")

    def test_unresolved_create_and_project_lock(self):
        """Respect shared coordination and do not adopt around unresolved create."""
        with FilesystemCoordinator(self.f.identity).acquire(self.f.lock, timeout_seconds=0):
            with self.assertRaises(ProductProvisioningError):
                self.adopt()
        self.f.factory.assert_not_called()
        # Represent an interrupted earlier create without initiating any remote mutation.
        from noctis_lorica.generation_order import _write_record
        from dataclasses import asdict
        running = dict(self.f.state(), state="running", intent={
            "attempt_id": "11111111-1111-4111-8111-111111111111",
            "request_id": self.f.work.request_id, "source": asdict(self.f.work.source),
            "name": self.f.fixture.original.allocated_name,
            "description": "Noctis Lorica managed project",
            "product_type_id": 2, "product_type_name": "Source Repositories"})
        _write_record(self.f.identity, self.f.name, running, create=False, mode=0o600)
        self.assertEqual(self.adopt().status, "indeterminate")
        self.f.factory.assert_not_called()
        self.assertEqual(self.f.state(), running)
