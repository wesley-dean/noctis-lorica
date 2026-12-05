"""Exercise shared Product intent with real local state and fake HTTPS."""

import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner, ProductProvisioningError
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_order import _read_record
from noctis_lorica.project_registry import ConsumerBinding
from test_defectdojo_client import response, settings
import test_project_eligibility


def _page(rows):
    """Return a synthetic terminal DRF list response."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class ProductProvisioningTests(unittest.TestCase):
    """Verify first-create and ambiguity against actual local registry storage."""

    def setUp(self):
        """Reuse the isolated real registry and current eligibility fixtures."""
        fixture = test_project_eligibility.ProjectEligibilityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.identity = fixture.writer._identity
        self.root = Path(self.identity.root)
        (self.root / "runs").mkdir(mode=0o700)
        self.work = fixture.work("provision", "dd")
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Mock(side_effect=self.client_for)
        self.authorize_create = Mock(return_value=True)
        self.provisioner = ProductProvisioner(
            self.identity, registry_id="bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
            observed_version="3.5.400", client_for=self.factory,
            current_configuration=lambda _: ForgeConfiguration(fixture.settings),
            current_observation=lambda _: (fixture.context, fixture.observation),
            authorize=fixture.authorize, authorize_create=self.authorize_create,
            timeout_seconds=0)
        self.type_row = {"id": 2, "name": "Source Repositories"}
        self.product_row = {"id": 42, "name": fixture.original.allocated_name, "prod_type": 2}
        self.lock, _, self.name = self.provisioner._scope(self.work)

    @staticmethod
    def client_for(work, method, path, fields):
        """Construct an exact-scope real transport with synthetic authorization."""
        return DefectDojoClient(settings(), {"NOCTIS_CREDENTIAL": "dojo-synthetic-token"},
                                allowed_endpoints=((method, path),))

    def initialize(self):
        """Explicitly establish fresh synthetic project intent."""
        self.provisioner.initialize(self.work, authorize_empty=lambda *_: True)

    def state(self):
        """Read the actual persisted project intent for assertions."""
        return _read_record(self.identity, self.name)

    def replies(self, *tail):
        """Prepare verified Type, empty occupancy and optional response tail."""
        self.connection.getresponse.side_effect = [
            response(self.type_row), response(_page([])), *tail]

    def provision(self, work=None):
        """Invoke the actual operation with fixed independently selected Type."""
        return self.provisioner.provision(self.work if work is None else work,
                                          product_type_id=2, product_type_name="Source Repositories")

    def post_count(self):
        """Count actual synthetic HTTPS POST attempts."""
        return sum(call.args[0] == "POST" for call in self.connection.request.call_args_list)

    def test_confirmed_then_bound(self):
        """Persist intent before POST, verify detail, retain binding on rename."""
        self.initialize()
        self.replies(response(self.product_row, status=201), response(self.product_row))

        def request(method, target, **kwargs):
            """Observe durable intent and absence of a global registry lock."""
            if method == "POST":
                state = self.state()
                self.assertEqual(state["state"], "running")
                self.assertEqual(state["intent"]["name"], self.product_row["name"])
                self.assertEqual(state["intent"]["product_type_id"], 2)
                with self.fixture.writer.transaction() as transaction:
                    self.assertEqual(transaction.snapshot.records, (self.fixture.original,))

        self.connection.request.side_effect = request
        result = self.provision()
        self.assertEqual(result.status, "confirmed")
        self.assertEqual(result.binding, ConsumerBinding("dd", "project", "42", None, None))
        self.assertEqual(self.state()["state"], "confirmed")
        self.assertEqual(self.state()["native_id"], 42)
        self.assertEqual(self.fixture.reader.read().by_id(self.work.project_id).consumer_bindings,
                         (result.binding,))
        self.connection.getresponse.side_effect = [
            response(self.type_row), response(dict(self.product_row, name="renamed"))]
        repeated = self.provision(replace(self.work, request_id="another-attempt"))
        self.assertEqual((repeated.status, repeated.binding), ("bound", result.binding))
        self.assertEqual(self.post_count(), 1)
        self.assertEqual(self.factory.call_args.args[1:3], ("GET", "products/42/"))

    def test_uninitialized_and_conflicting_occupancy(self):
        """Missing intent is not a fresh scope; unrelated occupancy never adopts."""
        with self.assertRaises(ProductProvisioningError):
            self.provision()
        self.factory.assert_not_called()
        self.initialize()
        with self.assertRaises(ProductProvisioningError):
            self.initialize()
        self.connection.getresponse.side_effect = [
            response(self.type_row), response(_page([self.product_row]))]
        self.assertEqual(self.provision().status, "blocked")
        self.assertEqual(self.state()["state"], "ready")
        self.assertEqual(self.post_count(), 0)
        self.assertEqual(self.fixture.reader.read().records, (self.fixture.original,))

    def test_lost_response_and_cross_attempt_refusal(self):
        """A lost POST response remains indeterminate across later work IDs."""
        self.initialize()
        self.replies(TimeoutError("private transport detail"))
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "indeterminate")
        calls = self.connection.request.call_count
        self.assertEqual(self.provision(replace(self.work, request_id="another-attempt")).status,
                         "indeterminate")
        self.assertEqual(self.connection.request.call_count, calls)
        self.assertEqual(self.post_count(), 1)
        self.assertEqual(self.fixture.reader.read().records, (self.fixture.original,))

    def test_local_publication_failure(self):
        """Confirmed remote detail without a durable local binding blocks retry."""
        self.initialize()
        self.replies(response(self.product_row, status=201), response(self.product_row))
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic local failure")):
            self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.state()["state"], "indeterminate")
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_revoked_authority_after_intent(self):
        """Record known local no-effect and never submit after a denied guard."""
        self.initialize()
        self.replies()
        self.authorize_create.side_effect = [True, True, False]
        self.assertEqual(self.provision().status, "blocked")
        self.assertEqual(self.state()["state"], "no_effect")
        self.assertEqual(self.provision().reason, "prior_no_effect")
        self.assertEqual(self.post_count(), 0)

    def test_interrupted_attempt(self):
        """Process interruption leaves durable running intent blocking another POST."""
        self.initialize()
        self.replies(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.provision()
        self.assertEqual(self.state()["state"], "running")
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_missing_bound_object(self):
        """A later 404 is ambiguous despite the existing confirmed journal."""
        self.initialize()
        self.replies(response(self.product_row, status=201), response(self.product_row))
        self.assertEqual(self.provision().status, "confirmed")
        self.connection.getresponse.side_effect = [response(self.type_row), response({}, status=404)]
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.post_count(), 1)

    def test_project_lock_and_initial_authority(self):
        """Contention and current source/destination denial prevent remote work."""
        self.initialize()
        with FilesystemCoordinator(self.identity).acquire(self.lock, timeout_seconds=0):
            with self.assertRaises(ProductProvisioningError):
                self.provision()
        self.fixture.authorize.return_value = False
        self.assertEqual(self.provision().status, "blocked")
        self.factory.assert_not_called()
        self.assertNotEqual(self.lock.filename,
                            LockKey("destination-stream", ("dd", self.work.project_id,
                                                           "scanner", "analyzer")).filename)

    def test_mismatched_created_identity(self):
        """Reject inconsistent native detail even with an observed HTTP 201."""
        self.initialize()
        self.replies(response(self.product_row, status=201),
                     response(dict(self.product_row, prod_type=3)))
        self.assertEqual(self.provision().status, "indeterminate")
        self.assertEqual(self.fixture.reader.read().records, (self.fixture.original,))
        self.assertEqual(self.post_count(), 1)
