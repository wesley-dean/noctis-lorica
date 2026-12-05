"""Exercise shared readiness with protected registry/intent and fake HTTPS."""

import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan, EngagementProvisioner
from noctis_lorica.adapters.defectdojo_readiness import ReadinessError, SharedReadiness
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _read_record, _write_record
from noctis_lorica.project_registry import ConsumerBinding
from test_defectdojo_client import response
from test_defectdojo_provision import _page
import test_defectdojo_provision


class SharedReadinessTests(unittest.TestCase):
    """Compose real provisioners without new implicit initialization or retry."""

    def setUp(self):
        """Create a genuinely new synthetic project and independently scoped transport."""
        self.f = test_defectdojo_provision.ProductProvisioningTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.engagements = EngagementProvisioner(self.f.provisioner, authorize_engagement=lambda *_: True)
        self.plan = EngagementPlan(self.f.work, 2, "Source Repositories", "nightly",
                                   "2026-12-04", "2027-01-03")
        self.name = self.engagements._scope(self.plan)[3]
        self.shared = SharedReadiness(self.engagements)
        self.row = {"id": 7, "name": "nightly", "product": 42, "status": "In Progress",
                    "deduplication_on_engagement": True}
        self.authorize = Mock(return_value=True)
        self.integrity = Mock(return_value=True)
        self.new_product = Mock(return_value=True)
        self.new_engagement = Mock(return_value=True)

    def prepare(self, **kwargs):
        """Use the real shared coordinator and explicit fictional independent guards."""
        return self.shared.prepare(self.plan, authorize=self.authorize,
                                   integrity_verified=self.integrity, **kwargs)

    def new(self):
        """Select both genuinely new scopes; never infer from absent intent."""
        return dict(initialize_product=True, initialize_engagement=True,
                    authorize_empty_product=self.new_product,
                    authorize_empty_engagement=self.new_engagement)

    def replies(self, *tail):
        """Supply first Product creation and subsequent exact Engagement requests."""
        self.f.replies(response(self.f.product_row, status=201), response(self.f.product_row),
                       response(self.f.type_row), response(self.f.product_row), *tail)

    def existing_replies(self, *tail):
        """Verify both existing parent contexts using only scoped reads."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row),
            response(self.f.type_row), response(self.f.product_row), *tail]

    def test_explicit_new_then_bound(self):
        """Create each exact parent once; repeat with native GETs only."""
        self.replies(response(_page([])), response(self.row, status=201), response(self.row))
        ready = self.prepare(**self.new())
        self.assertEqual((ready.status, ready.product_status, ready.engagement_status),
                         ("ready", "confirmed", "confirmed"))
        self.assertEqual(ready.product, ConsumerBinding("dd", "project", "42", None, None))
        self.assertEqual(ready.engagement, ConsumerBinding("dd", "context", "7", None, None))
        self.new_product.assert_called_once()
        self.new_engagement.assert_called_once()
        self.assertEqual(self.f.post_count(), 2)
        self.existing_replies(response(dict(self.row, name="renamed")))
        repeated = self.prepare()
        self.assertEqual((repeated.status, repeated.product_status, repeated.engagement_status),
                         ("ready", "bound", "bound"))
        self.assertEqual((repeated.product, repeated.engagement), (ready.product, ready.engagement))
        self.assertEqual(self.f.post_count(), 2)
        self.assertEqual(self.prepare(**self.new()).reason, "initialization_selection_stale")
        self.assertEqual(self.f.post_count(), 2)

    def test_missing_and_partial_product(self):
        """Missing intent blocks; a confirmed Product is preserved across explicit context setup."""
        self.assertEqual(self.prepare().reason, "product_intent_missing")
        self.f.factory.assert_not_called()
        self.f.replies(response(self.f.product_row, status=201), response(self.f.product_row))
        partial = self.prepare(initialize_product=True, authorize_empty_product=self.new_product)
        self.assertEqual((partial.status, partial.product_status, partial.engagement_status),
                         ("blocked", "confirmed", "not_attempted"))
        self.assertEqual(partial.reason, "engagement_intent_missing")
        self.assertIsNotNone(partial.product)
        self.assertIsNone(partial.engagement)
        self.assertIsNone(_read_record(self.f.identity, self.name))
        self.existing_replies(response(_page([])), response(self.row, status=201), response(self.row))
        ready = self.prepare(initialize_engagement=True, authorize_empty_engagement=self.new_engagement)
        self.assertEqual((ready.status, ready.product_status, ready.engagement_status),
                         ("ready", "bound", "confirmed"))
        self.assertEqual(ready.product, partial.product)
        self.assertEqual(self.f.post_count(), 2)

    def test_denial_and_unresolved_product(self):
        """Denied or ambiguous Product work never starts Engagement provisioning."""
        with self.assertRaises(ReadinessError):
            self.prepare(initialize_product=True)
        self.authorize.return_value = False
        self.assertEqual(self.prepare(**self.new()).status, "blocked")
        self.f.factory.assert_not_called()
        self.authorize.return_value = True
        self.new_product.return_value = False
        self.assertNotEqual(self.prepare(**self.new()).status, "ready")
        self.assertIsNone(self.f.state())
        self.f.factory.assert_not_called()
        self.new_product.return_value = True
        self.f.replies(TimeoutError("synthetic lost response"))
        failed = self.prepare(**self.new())
        self.assertEqual((failed.status, failed.product_status), ("indeterminate", "indeterminate"))
        self.assertIsNone(failed.product)
        self.assertIsNone(_read_record(self.f.identity, self.name))
        calls = self.f.factory.call_count
        self.assertEqual(self.prepare().status, "indeterminate")
        self.assertEqual(self.f.factory.call_count, calls)
        self.assertEqual(self.f.post_count(), 1)

    def test_unresolved_context_preserves_product(self):
        """Do not repeat an uncertain context creation or lose the verified Product."""
        self.replies(response(_page([])), TimeoutError("synthetic lost response"))
        failed = self.prepare(**self.new())
        self.assertEqual((failed.status, failed.product_status, failed.engagement_status),
                         ("indeterminate", "confirmed", "indeterminate"))
        self.assertIsNotNone(failed.product)
        self.assertIsNone(failed.engagement)
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row)]
        again = self.prepare()
        self.assertEqual((again.status, again.product_status, again.engagement_status),
                         ("indeterminate", "bound", "indeterminate"))
        self.assertEqual(again.product, failed.product)
        self.assertEqual(self.f.post_count(), 2)

    def test_no_effect_and_conflicting_native_parent(self):
        """A known no-effect parent or conflicting native ID cannot authorize recreation."""
        self.f.initialize()
        self.f.replies()
        self.f.authorize_create.side_effect = [True, True, False]
        self.assertEqual(self.prepare().status, "blocked")
        self.assertEqual(self.f.state()["state"], "no_effect")
        self.assertEqual(self.f.post_count(), 0)
        self.f.connection.reset_mock()
        self.assertEqual(self.prepare().reason, "product_intent_unresolved")
        self.f.connection.request.assert_not_called()

    def test_conflicting_context_and_publication_failure(self):
        """Retain the parent and reject inconsistent native context or uncertain publication."""
        self.replies(response(_page([])), response(self.row, status=201), response(self.row))
        ready = self.prepare(**self.new())
        self.assertEqual(ready.status, "ready")
        context = _read_record(self.f.identity, self.name)
        _write_record(self.f.identity, self.name, dict(context, product_id=43),
                      create=False, mode=0o600)
        self.f.connection.reset_mock()
        self.assertEqual(self.prepare().status, "indeterminate")
        self.f.connection.request.assert_not_called()

    def test_failed_registry_publication_blocks_context(self):
        """No second POST or Engagement when Product publication is uncertain."""
        self.f.replies(response(self.f.product_row, status=201), response(self.f.product_row))
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic publication failure")):
            failed = self.prepare(**self.new())
        self.assertEqual(failed.status, "indeterminate")
        self.assertEqual(self.f.post_count(), 1)
        self.assertIsNone(_read_record(self.f.identity, self.name))
        self.assertEqual(self.prepare().status, "indeterminate")
        self.assertEqual(self.f.post_count(), 1)
