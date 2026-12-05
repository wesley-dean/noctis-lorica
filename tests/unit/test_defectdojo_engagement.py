"""Exercise recurring Engagement intent with real local state and fake HTTPS."""

import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_engagement import (
    EngagementPlan, EngagementProvisioner, EngagementProvisioningError,
)
from noctis_lorica.coordination import FilesystemCoordinator
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _read_record
from noctis_lorica.project_registry import ConsumerBinding
from test_defectdojo_client import response
import test_defectdojo_provision


def _page(rows):
    """Return a synthetic terminal DRF list."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class EngagementProvisioningTests(unittest.TestCase):
    """Verify stable associations, permission and conservative ambiguity."""

    def setUp(self):
        """Create a confirmed fictional Product using the real provisioning boundary."""
        self.f = test_defectdojo_provision.ProductProvisioningTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.initialize()
        self.f.replies(response(self.f.product_row, status=201), response(self.f.product_row))
        self.assertEqual(self.f.provision().status, "confirmed")
        self.f.connection.reset_mock()
        self.f.factory.reset_mock()
        self.authorize = Mock(return_value=True)
        self.provisioner = EngagementProvisioner(self.f.provisioner,
                                                  authorize_engagement=self.authorize)
        self.plan = EngagementPlan(self.f.work, 2, "Source Repositories", "nightly",
                                   "2026-12-04", "2027-01-03")
        self.row = {"id": 7, "name": "nightly", "product": 42, "status": "In Progress",
                    "deduplication_on_engagement": True}
        self.lock, _, _, self.name = self.provisioner._scope(self.plan)

    def initialize(self):
        """Explicitly establish the synthetic new context scope."""
        self.provisioner.initialize(self.plan, authorize_empty=lambda *_: True)

    def state(self):
        """Inspect the actual durable context intent."""
        return _read_record(self.f.identity, self.name)

    def replies(self, *tail):
        """Verify Product Type, Product and supply remaining synthetic responses."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row), *tail]

    def provision(self, plan=None):
        """Exercise the actual operation."""
        return self.provisioner.provision(self.plan if plan is None else plan)

    def post_count(self):
        """Count only context POST attempts after fixture Product creation."""
        return sum(call.args[0] == "POST" for call in self.f.connection.request.call_args_list)

    def test_confirmed_then_renamed_bound(self):
        """Reuse native identity across runs and remote renames without updates."""
        self.initialize()
        self.replies(response(_page([])), response(self.row, status=201), response(self.row))

        def request(method, target, **kwargs):
            """Verify durable intent and absence of the global registry lock."""
            if method == "POST":
                intent = self.state()
                self.assertEqual(intent["state"], "running")
                payload = json.loads(kwargs["body"])
                self.assertEqual(payload, intent["intent"]["payload"])
                self.assertEqual(payload, {"product": 42, "name": "nightly",
                    "target_start": "2026-12-04", "target_end": "2027-01-03",
                    "engagement_type": "CI/CD", "status": "In Progress",
                    "deduplication_on_engagement": True})
                with self.f.fixture.writer.transaction() as transaction:
                    self.assertEqual(len(transaction.snapshot.records[0].consumer_bindings), 1)

        self.f.connection.request.side_effect = request
        result = self.provision()
        binding = ConsumerBinding("dd", "context", "7", None, None)
        self.assertEqual((result.status, result.binding), ("confirmed", binding))
        self.assertEqual(self.state()["state"], "confirmed")
        self.assertEqual(self.state()["native_id"], 7)
        record = self.f.fixture.reader.read().by_id(self.f.work.project_id)
        self.assertEqual(record.consumer_bindings,
                         (ConsumerBinding("dd", "project", "42", None, None), binding))
        self.assertEqual(self.f.factory.call_args_list[2].args[1:],
                         ("GET", "engagements/", {"product": "42", "name": "nightly"}))
        self.replies(response(dict(self.row, name="renamed")))
        new_plan = replace(self.plan, work=replace(self.f.work, request_id="another-run"),
                           target_start="2027-01-04", target_end="2027-02-03")
        repeated = self.provision(new_plan)
        self.assertEqual((repeated.status, repeated.binding), ("bound", binding))
        self.assertEqual(self.post_count(), 1)
        self.assertEqual(self.f.factory.call_args.args[1:3], ("GET", "engagements/7/"))
        self.assertEqual(self.state()["intent"]["payload"]["target_start"], "2026-12-04")

    def test_existing_occupancy_never_adopts(self):
        """Even one matching context blocks unbound creation."""
        self.initialize()
        for rows in ([self.row], [self.row, dict(self.row, id=8)],
                     [dict(self.row, product=43)], [{"unrecognized": True}]):
            with self.subTest(rows=rows):
                self.replies(response(_page(rows)))
                self.assertEqual(self.provision().status, "blocked")
                self.assertEqual(self.state()["state"], "ready")
        self.assertEqual(self.post_count(), 0)

    def test_wrong_product_and_policy_after_create(self):
        """Inconsistent parent or policy after POST is never a binding."""
        self.initialize()
        self.replies(response(_page([])), response(self.row, status=201),
                     response(dict(self.row, product=43)))
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "indeterminate")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 1)
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_missing_or_changed_bound_context(self):
        """A confirmed context is not recreated after missing or changed evidence."""
        self.initialize()
        self.replies(response(_page([])), response(self.row, status=201), response(self.row))
        self.assertEqual(self.provision().status, "confirmed")
        for detail in (response({}, status=404), response(dict(self.row, product=43)),
                       response(dict(self.row, deduplication_on_engagement=False)),
                       response(dict(self.row, status="Completed"))):
            self.replies(detail)
            self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_lost_response_blocks_later_attempt(self):
        """Retain ambiguity across request IDs after an unobserved response."""
        self.initialize()
        self.replies(response(_page([])), TimeoutError("fixture timeout"))
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "indeterminate")
        count = self.f.factory.call_count
        self.assertEqual(self.provision(replace(self.plan, work=replace(
            self.f.work, request_id="later"))).status, "indeterminate")
        self.assertEqual(self.f.factory.call_count, count)
        self.assertEqual(self.post_count(), 1)

    def test_interrupted_local_publication(self):
        """Preserve durable intent when local binding publication fails."""
        self.initialize()
        self.replies(response(_page([])), response(self.row, status=201), response(self.row))
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("fixture failure")):
            self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "indeterminate")
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_current_authority_and_shared_lock(self):
        """Do not bypass the existing project lock or current permission."""
        with self.assertRaises(EngagementProvisioningError):
            self.provision()
        self.f.factory.assert_not_called()
        self.initialize()
        self.assertEqual(self.lock, self.f.lock)
        with FilesystemCoordinator(self.f.identity).acquire(self.lock, timeout_seconds=0):
            with self.assertRaises(EngagementProvisioningError):
                self.provision()
        self.authorize.return_value = False
        self.assertEqual(self.provision().status, "blocked")
        self.f.factory.assert_not_called()

    def test_parent_verification_and_revocation(self):
        """Never create under a wrong Product or after the last authority check."""
        self.initialize()
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(dict(self.f.product_row, prod_type=3))]
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "ready")
        self.replies(response(_page([])))
        self.authorize.side_effect = [True, True, False]
        self.assertEqual(self.provision().status, "blocked")
        self.assertEqual(self.state()["state"], "no_effect")
        self.assertEqual(self.post_count(), 0)

    def test_unresolved_product_blocks_context(self):
        """Do not create under a binding with unresolved Product intent."""
        self.initialize()
        from noctis_lorica.generation_order import _write_record
        prior = self.f.state()
        _write_record(self.f.identity, self.f.name, dict(prior, state="running", native_id=None),
                      create=False, mode=0o600)
        self.assertEqual(self.provision().status, "blocked")
        self.assertEqual(self.state()["state"], "ready")
        self.f.factory.assert_not_called()

    def test_invalid_plan(self):
        """Require explicit bounded canonical dates and configured names."""
        for changes in ({"target_start": "20261204"}, {"target_end": "2026-01-01"},
                        {"target_start": "2026-02-30"}, {"engagement_name": "x" * 256},
                        {"product_type_id": True}):
            with self.subTest(changes=changes), self.assertRaises(ApplicationError):
                replace(self.plan, **changes)
        self.f.factory.assert_not_called()
