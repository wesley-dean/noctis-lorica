"""Exercise recurring context recovery with synthetic HTTP and real local state."""

import json
import unittest
from dataclasses import asdict, replace
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_engagement import EngagementProvisioningError
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _write_record
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding
from noctis_lorica.run_header import _canonical, _hash
from test_defectdojo_client import response
import test_defectdojo_engagement


class EngagementReconciliationTests(unittest.TestCase):
    """Verify exact original intent and independently authorized native context."""

    def setUp(self):
        """Reuse the confirmed synthetic Product and seed interrupted context intent."""
        self.e = test_defectdojo_engagement.EngagementProvisioningTests()
        self.e.setUp()
        self.addCleanup(self.e.doCleanups)
        self.e.initialize()
        self.f = self.e.f
        self.plan = self.e.plan
        self.binding = ConsumerBinding("dd", "context", "7", None, None)
        self.parent = ConsumerBinding("dd", "project", "42", None, None)
        self.quiescent = Mock(return_value=True)
        self.correlate = Mock(return_value=True)
        self.authorize = Mock(return_value=True)
        self.seed("indeterminate")

    def tearDown(self):
        """Require GET-only recovery requests after synthetic Product setup."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))

    def seed(self, state):
        """Persist the exact original context intent without remote submission."""
        payload = self.e.provisioner._payload(self.plan, 42)
        intent = {"attempt_id": "11111111-1111-4111-8111-111111111111",
                  "request_id": self.plan.work.request_id,
                  "source": asdict(self.plan.work.source), "payload": payload}
        self.before = dict(self.e.state(), state=state, intent=intent, native_id=None)
        _write_record(self.f.identity, self.e.name, self.before, create=False, mode=0o600)
        self.digest = _hash(_canonical(self.before))

    def recover(self, plan=None, **overrides):
        """Select exact original intent and explicit independent guards."""
        args = dict(expected_sha256=self.digest, engagement_id=7,
                    quiescent=self.quiescent, correlate=self.correlate,
                    authorize_recovery=self.authorize)
        args.update(overrides)
        return self.e.provisioner.reconcile(self.plan if plan is None else plan, **args)

    def replies(self, detail=None):
        """Supply independently authorized native detail responses."""
        self.e.replies(response(self.e.row) if detail is None else detail)

    def bindings(self):
        """Read the actual coordinated registry association."""
        return self.f.fixture.reader.read().by_id(self.f.work.project_id).consumer_bindings

    def publish_existing(self):
        """Represent already completed local context binding publication."""
        with self.f.fixture.writer.transaction() as transaction:
            record = transaction.snapshot.by_id(self.f.work.project_id)
            transaction.update(record, replace(record, consumer_bindings=(self.parent, self.binding)))

    def assert_unresolved(self):
        """Verify no new association and unchanged original intent."""
        self.assertEqual(self.e.state(), self.before)
        self.assertEqual(self.bindings(), (self.parent,))

    def test_confirmed_context(self):
        """Confirm exact original context while retaining unobserved submitted dates."""
        self.replies()
        result = self.recover()
        self.assertEqual((result.status, result.binding), ("confirmed", self.binding))
        self.assertEqual(self.e.state(), dict(self.before, state="confirmed", native_id=7))
        self.assertEqual(self.bindings(), (self.parent, self.binding))
        self.correlate.assert_called_with(self.plan, _canonical(self.before), 7)
        self.assertEqual([call.args[1:3] for call in self.f.factory.call_args_list],
                         [("GET", "product_types/2/"), ("GET", "products/42/"),
                          ("GET", "engagements/7/")])
        self.assertEqual(self.recover().status, "indeterminate")

    def test_running_already_published(self):
        """Finish interrupted final intent without rewriting the binding."""
        self.seed("running")
        self.publish_existing()
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("unexpected registry write")):
            result = self.recover()
        self.assertEqual((result.status, result.binding), ("confirmed", self.binding))
        self.assertEqual(self.e.state(), dict(self.before, state="confirmed", native_id=7))

    def test_stale_or_unverified_evidence(self):
        """Reject stale selection, changed payload and missing independent proof."""
        self.assertEqual(self.recover(expected_sha256="0" * 64).status, "indeterminate")
        self.assertEqual(self.recover(replace(self.plan, target_end="2027-02-03")).status,
                         "indeterminate")
        for guard in (self.quiescent, self.correlate, self.authorize, self.e.authorize):
            guard.return_value = False
            self.assertEqual(self.recover().status, "indeterminate")
            guard.return_value = True
        self.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_unresolved_parent(self):
        """Require resolved Product intent even when its binding is present."""
        prior = self.f.state()
        _write_record(self.f.identity, self.f.name, dict(prior, state="running", native_id=None),
                      create=False, mode=0o600)
        self.assertEqual(self.recover().status, "indeterminate")
        self.f.factory.assert_not_called()
        self.assert_unresolved()

    def test_inconsistent_parent_detail(self):
        """Reject wrong native Product Type or parent identity."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(dict(self.f.product_row, prod_type=3))]
        self.assertEqual(self.recover().status, "indeterminate")
        self.assert_unresolved()

    def test_missing_or_inconsistent_context(self):
        """Keep original intent when exact context evidence is unavailable."""
        for detail in (response(dict(self.e.row, id=8)),
                       response(dict(self.e.row, product=43)),
                       response(dict(self.e.row, name="renamed")),
                       response(dict(self.e.row, status="Completed")),
                       response(dict(self.e.row, deduplication_on_engagement=False)),
                       response({}, status=404), TimeoutError("private diagnostic")):
            self.replies(detail)
            self.assertEqual(self.recover().status, "indeterminate")
            self.assert_unresolved()

    def test_historical_reservation(self):
        """Do not recover a context reserved by another project."""
        with self.f.fixture.writer.transaction() as transaction:
            other = transaction.register(SourceBinding("forge", "other"),
                                         self.f.fixture.original.metadata, "other-name")
        # Use an independently reserved parent for the synthetic other project.
        other_parent = ConsumerBinding("dd", "project", "99", None, None)
        with self.f.fixture.writer.transaction() as transaction:
            transaction.update(other, replace(other, consumer_bindings=(other_parent, self.binding)))
        path = self.f.root / "registry/projects" / (other.project_id + ".json")
        data = json.loads(path.read_bytes())
        data["historical_consumers"] = [data["consumer_bindings"][1]]
        data["consumer_bindings"] = [data["consumer_bindings"][0]]
        path.write_text(json.dumps(data), encoding="utf-8")
        before = self.f.fixture.reader.read().records
        self.assertEqual(self.recover().status, "indeterminate")
        self.f.factory.assert_not_called()
        self.assertEqual(self.f.fixture.reader.read().records, before)
        self.assert_unresolved()

    def test_revoked_authority(self):
        """Recheck explicit recovery authority before local publication."""
        self.replies()
        self.authorize.side_effect = [True, False]
        self.assertEqual(self.recover().status, "indeterminate")
        self.assert_unresolved()

    def test_local_publication_failure(self):
        """Never compensate or retry uncertain registry publication."""
        self.replies()
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(EngagementProvisioningError):
                self.recover()
        self.assert_unresolved()

    def test_final_intent_failure(self):
        """Allow later explicit recovery of the already durable original association."""
        self.replies()
        with patch("noctis_lorica.adapters.defectdojo_engagement._write_record",
                   side_effect=ApplicationError("synthetic failure")):
            with self.assertRaises(EngagementProvisioningError):
                self.recover()
        self.assertEqual(self.e.state(), self.before)
        self.assertEqual(self.bindings(), (self.parent, self.binding))
        self.replies()
        self.assertEqual(self.recover().status, "confirmed")
        self.assertEqual(self.e.state(), dict(self.before, state="confirmed", native_id=7))
