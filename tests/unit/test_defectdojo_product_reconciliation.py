"""Exercise explicit Product recovery with real local state and synthetic GETs."""

import json
import unittest
from dataclasses import asdict, replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_provision import ProductProvisioningError
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _write_record
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding
from noctis_lorica.run_header import _canonical, _hash
from test_defectdojo_client import response
import test_defectdojo_provision


class ProductReconciliationTests(unittest.TestCase):
    """Preserve original intent and resolve only independently proven identity."""

    def setUp(self):
        """Prepare real isolated registry, permanent intent and fake transport."""
        self.f = test_defectdojo_provision.ProductProvisioningTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.initialize()
        self.binding = ConsumerBinding("dd", "project", "42", None, None)
        self.quiescent = Mock(return_value=True)
        self.correlate = Mock(return_value=True)
        self.authorize = Mock(return_value=True)
        self.seed("indeterminate")

    def tearDown(self):
        """Require every actual synthetic HTTP request to be GET-only."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))

    def seed(self, state):
        """Write a synthetic original interrupted intent without a remote mutation."""
        intent = {"attempt_id": "11111111-1111-4111-8111-111111111111",
                  "request_id": self.f.work.request_id, "source": asdict(self.f.work.source),
                  "name": self.f.fixture.original.allocated_name,
                  "product_type_id": 2, "product_type_name": "Source Repositories"}
        if state == "adopting":
            intent.update(product_id=42, product_name="existing-product",
                          actor="fixture-operator", reason="Verified original ownership")
        else:
            intent["description"] = "Noctis Lorica managed project"
        self.before = dict(self.f.state(), state=state, intent=intent, native_id=None)
        _write_record(self.f.identity, self.f.name, self.before, create=False, mode=0o600)
        self.digest = _hash(_canonical(self.before))

    def replies(self, detail=None):
        """Provide exactly scoped native Type and Product detail observations."""
        row = self.f.product_row
        if self.before["state"] == "adopting":
            row = dict(row, name="existing-product")
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(row) if detail is None else detail]

    def recover(self, **overrides):
        """Invoke the recovery interface with explicit independent guards."""
        args = dict(expected_sha256=self.digest, product_id=42,
                    quiescent=self.quiescent, correlate=self.correlate,
                    authorize_recovery=self.authorize)
        args.update(overrides)
        return self.f.provisioner.reconcile(self.f.work, **args)

    def publish_existing(self):
        """Represent a prior locally published Product binding."""
        with self.f.fixture.writer.transaction() as transaction:
            record = transaction.snapshot.by_id(self.f.work.project_id)
            transaction.update(record, replace(record, consumer_bindings=(self.binding,)))

    def assert_unresolved(self):
        """Verify unchanged permanent intent and no new association."""
        self.assertEqual(self.f.state(), self.before)
        self.assertEqual(self.f.fixture.reader.read().records, (self.f.fixture.original,))

    def test_confirmed_create(self):
        """Confirm a correlated Product with original intent unchanged."""
        self.replies()
        result = self.recover()
        self.assertEqual((result.status, result.binding), ("confirmed", self.binding))
        self.assertEqual(self.f.state(), dict(self.before, state="confirmed", native_id=42))
        self.assertEqual(self.f.fixture.reader.read().by_id(self.f.work.project_id).consumer_bindings,
                         (self.binding,))
        self.correlate.assert_called_with(self.f.work, _canonical(self.before), 42)
        self.assertEqual([call.args[1:3] for call in self.f.factory.call_args_list],
                         [("GET", "product_types/2/"), ("GET", "products/42/")])
        self.assertEqual(self.recover().status, "indeterminate")

    def test_running_with_existing_binding(self):
        """Recover a locally published association without rewriting it."""
        self.seed("running")
        self.publish_existing()
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("unexpected registry write")):
            result = self.recover()
        self.assertEqual((result.status, result.binding), ("confirmed", self.binding))
        self.assertEqual(self.f.state(), dict(self.before, state="confirmed", native_id=42))

    def test_adoption_without_binding(self):
        """Preserve the explicit prior adoption identity and audit fields."""
        self.seed("adopting")
        self.assertEqual(self.recover(product_id=43).status, "indeterminate")
        self.f.factory.assert_not_called()
        self.replies()
        self.assertEqual(self.recover().status, "adopted")
        self.assertEqual(self.f.state(), dict(self.before, state="adopted", native_id=42))

    def test_adoption_with_binding(self):
        """Finish the original adoption after local association publication."""
        self.seed("adopting")
        self.publish_existing()
        self.replies()
        self.assertEqual(self.recover().status, "adopted")
        self.assertEqual(self.f.state(), dict(self.before, state="adopted", native_id=42))

    def test_unverified_effect_or_authority(self):
        """Reject stale intent, unknown provenance, quiescence and authority."""
        self.assertEqual(self.recover(expected_sha256="0" * 64).status, "indeterminate")
        for guard in (self.correlate, self.quiescent, self.authorize):
            guard.return_value = False
            self.assertEqual(self.recover().status, "indeterminate")
            guard.return_value = True
        self.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_name_only_does_not_confirm(self):
        """A known candidate name and native ID without correlation do not suffice."""
        self.replies()
        self.correlate.return_value = False
        self.assertEqual(self.recover().status, "indeterminate")
        self.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_remote_inconsistency_and_outage(self):
        """Retain uncertainty on wrong ID/parent/name, missing or unavailable data."""
        for detail in (response(dict(self.f.product_row, id=43)),
                       response(dict(self.f.product_row, prod_type=3)),
                       response(dict(self.f.product_row, name="other")),
                       response({}, status=404), TimeoutError("private diagnostic")):
            self.replies(detail)
            result = self.recover()
            self.assertEqual(result.status, "indeterminate")
            self.assertIsNone(result.binding)
            self.assert_unresolved()

    def test_revocation_before_publication(self):
        """Recheck independent current authority before publishing."""
        self.replies()
        self.authorize.side_effect = [True, False]
        self.assertEqual(self.recover().status, "indeterminate")
        self.assert_unresolved()

    def test_historical_reservation(self):
        """Reject the same native identity reserved by another retired binding."""
        with self.f.fixture.writer.transaction() as transaction:
            other = transaction.register(SourceBinding("forge", "other"),
                                         self.f.fixture.original.metadata, "other-name")
        with self.f.fixture.writer.transaction() as transaction:
            transaction.update(other, replace(other, consumer_bindings=(self.binding,)))
        path = self.f.root / "registry/projects" / (other.project_id + ".json")
        data = json.loads(path.read_bytes())
        data["historical_consumers"] = data["consumer_bindings"]
        data["consumer_bindings"] = []
        path.write_text(json.dumps(data), encoding="utf-8")
        before = self.f.fixture.reader.read().records
        self.assertEqual(self.recover().status, "indeterminate")
        self.f.factory.assert_not_called()
        self.assertEqual(self.f.fixture.reader.read().records, before)
        self.assertEqual(self.f.state(), self.before)

    def test_registry_failure_leaves_unresolved(self):
        """Report uncertain publication without a compensating write."""
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(ProductProvisioningError):
                self.recover()
        self.assert_unresolved()

    def test_intent_failure_then_explicit_recovery(self):
        """Preserve an already durable association after final journal failure."""
        self.replies()
        with patch("noctis_lorica.adapters.defectdojo_provision._write_record",
                   side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(ProductProvisioningError):
                self.recover()
        self.assertEqual(self.f.state(), self.before)
        self.assertEqual(self.f.fixture.reader.read().by_id(self.f.work.project_id).consumer_bindings,
                         (self.binding,))
        self.replies()
        self.assertEqual(self.recover().status, "confirmed")
        self.assertEqual(self.f.state(), dict(self.before, state="confirmed", native_id=42))
