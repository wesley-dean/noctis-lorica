"""Verify real native scope, deferred credential lookup and actual receipt correlation."""

import copy
import unittest
from collections.abc import Mapping
from dataclasses import replace
from unittest.mock import Mock

from noctis_lorica.adapters.defectdojo_client import AcceptedSubmission
from noctis_lorica.adapters.defectdojo_multipart import submission_fields
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner
from noctis_lorica.adapters.defectdojo_test import TestPlan
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.consumer_phase import ConsumerWork
from noctis_lorica.consumer_transport import ConsumerTransport, ConsumerTransportError
from noctis_lorica.credentials import CredentialAuthorizationError, OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.retry_plan import ArtifactReference, RetryUnit, SourceEvidence
from noctis_lorica.source_reconciliation import SourceObservation
from test_checkpoint import start
from test_defectdojo_client import _TOKEN, response
from test_defectdojo_provision import _page

import test_consumer_authority


class _Environment(Mapping):
    """Track only keyed credential reads and fail on ambient enumeration."""

    def __init__(self):
        """Start with one independently selected fictional credential."""
        self.reads = []
        self.value = _TOKEN

    def __getitem__(self, name):
        """Return only the exact expected credential variable."""
        self.reads.append(name)
        if name != "NOCTIS_SECRET_DD":
            raise KeyError(name)
        return self.value

    def __iter__(self):
        """Reject ambient enumeration."""
        raise AssertionError("environment enumerated")

    def __len__(self):
        """Reject ambient size inspection."""
        raise AssertionError("environment enumerated")


class ConsumerTransportTests(unittest.TestCase):
    """Exercise existing native adapters using the actual new scoped transport."""

    def setUp(self):
        """Reuse independently selected real local state and empirical report fixture."""
        self.fixture = test_consumer_authority.ConsumerAuthorityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f
        self.value = copy.deepcopy(self.fixture.value)
        self.current = copy.deepcopy(self.fixture.current)
        self.environment = _Environment()
        self.authorize = Mock(return_value=True)
        self.evidence = Mock(return_value=True)
        self.plan = self.fixture.parse(self.value)
        self.parent_work = self.f.parent.plan.work
        self.stream = self.f.t.stream
        self.native = TestPlan(self.f.t.plan.work, self.stream, 2, "Source Repositories", self.f.inventory)
        self.transport = self.make_transport()
        row = self.value["streams"][0]
        artifact = row["artifact"]
        manifest, _, _ = inspect_generation(
            self.f.identity, row["project_id"], artifact["run_id"], artifact["generation_id"],
            expected_sha256=artifact["manifest_sha256"], quiescent=lambda: True)
        scan_key = CheckpointKey("deployment", artifact["run_id"], "scan", "scan",
                                 project_id=row["project_id"], instance_id="scanner")
        self.source = SourceEvidence(self.f.store.load(scan_key), manifest)
        key = CheckpointKey("deployment", self.plan.scope.run_id, "consume", "consume_sarif",
                            project_id=row["project_id"], instance_id="dd",
                            scanner_instance_id="scanner", analyzer_id=row["analyzer_id"])
        ref = ArtifactReference(manifest.identity, artifact["source_header_sha256"],
                                artifact["source_checkpoint_sha256"], artifact["manifest_sha256"],
                                artifact["artifact_path"], artifact["artifact_sha256"])
        self.work = ConsumerWork(RetryUnit(key, True, EligibilityStatus.ALLOWED, True, True, ref),
                                 row["checkpoint_sha256"], self.native, row["test_type_id"])
        self.f.prepare_initial(self.work, self.source)
        self.f.f.connection.request.reset_mock()

    def make_transport(self, *, plan=None, stream_work=None):
        """Build exact transport with synthetic independent per-request authorization."""
        return ConsumerTransport(self.plan if plan is None else plan, identity=self.f.identity,
                                 stream_work=((self.native.work, self.stream),)
                                 if stream_work is None else stream_work,
                                 current_deployment=lambda: self.current, current_evidence=self.evidence,
                                 authorize=self.authorize, environment=self.environment,
                                 validate_plugin_settings=self.f.validate)

    def test_deferred_shared_scope_and_rotation(self):
        """Use real project-only credentials without invented generation or analyzer."""
        client = self.transport.client_for(self.parent_work, "GET", "product_types/2/")
        self.assertEqual(self.environment.reads, [])
        self.environment.value = "rotated-fixture-value"
        self.assertEqual(client.get("product_types/2/"), self.f.f.type_row)
        request = self.authorize.call_args.args[0]
        self.assertEqual(request.context.operation, "provision")
        self.assertEqual(request.context.project_id, self.parent_work.project_id)
        self.assertIsNone(request.context.generation_id)
        self.assertIsNone(request.context.scanner_instance_id)
        self.assertIsNone(request.context.analyzer_id)
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_DD"])
        self.assertEqual(self.f.f.connection.request.call_args.kwargs["headers"]["Authorization"],
                         "Token rotated-fixture-value")
        self.assertIsNone(client._credential)
        with self.assertRaises(ApplicationError):
            client.get("product_types/2/")
        self.assertEqual(len(self.environment.reads), 1)
        with self.assertRaises(CredentialAuthorizationError):
            replace(request.context, generation_id=self.source.manifest.identity.generation_id)

    def test_denial_precedes_any_credential_or_transport(self):
        """Reject exact scope changes, authority denial and revoked configuration."""
        for method, path, fields in (("POST", "import/", {}),
                                     ("GET", "products/43/", None),
                                     ("GET", "product_types/2/", {"extra": "x"}),
                                     ("GET", "repositories/", None),
                                     ("POST", "products/", {"name": "other"})):
            with self.subTest(path=path), self.assertRaises(ConsumerTransportError):
                self.transport.client_for(self.parent_work, method, path, fields)
        client = self.transport.client_for(self.parent_work, "GET", "products/42/")
        with self.assertRaises(ApplicationError):
            client.get("products/43/")
        client = self.transport.client_for(self.parent_work, "GET", "products/42/")
        self.authorize.return_value = False
        with self.assertRaises(ApplicationError):
            client.get("products/42/")
        self.authorize.return_value = True
        self.evidence.return_value = False
        with self.assertRaises(ConsumerTransportError):
            self.transport.client_for(self.parent_work, "GET", "products/42/")
        self.evidence.return_value = True
        next(row for row in self.current["instances"] if row["id"] == "dd")["credential_id"] = "other"
        with self.assertRaises(ConsumerTransportError):
            self.transport.client_for(self.parent_work, "GET", "products/42/")
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()

    def test_actual_parent_creation_uses_durable_project_attempt(self):
        """Exercise actual Product creation without any generation context."""
        new_source = SourceBinding("forge", "43")
        metadata = SourceMetadata("org", "other", False)
        writer = self.f.f.fixture.writer
        with writer.transaction() as tx:
            record = tx.register(new_source, metadata, "other-allocated")
        work = ProjectWork("deployment", record.project_id, new_source, "provision", "dd", "new-parent", True)
        value = copy.deepcopy(self.value)
        project = value["projects"][0]
        project.update(project_id=record.project_id, product_id=None, engagement_id=None)
        project["observation"].update(native_id="43", name="other", canonical_path="org/other",
                                      clone_url="https://forge.example.invalid/org/other.git")
        value["streams"][0].update(project_id=record.project_id, checkpoint_sha256=None,
                                   artifact=None, test_type_id=None)
        plan = self.fixture.parse(value)
        transport = self.make_transport(plan=plan, stream_work=())
        context = self.f.f.fixture.context
        observation = SourceObservation(new_source, metadata, project["observation"]["clone_url"],
                                        "main", False, False)
        provisioner = ProductProvisioner(
            self.f.identity, registry_id=plan.scope.registry_id, observed_version="3.5.400",
            client_for=transport.client_for, current_configuration=lambda _: ForgeConfiguration(
                self.current, validate_plugin_settings=self.f.validate),
            current_observation=lambda _: (context, observation), authorize=lambda *_: True,
            authorize_create=lambda *_: True, timeout_seconds=0)
        provisioner.initialize(work, authorize_empty=lambda *_: True)
        product = {"id": 44, "name": record.allocated_name, "prod_type": 2}
        self.f.f.connection.getresponse.side_effect = [
            response(self.f.f.type_row), response(_page([])), response(product, status=201), response(product)]
        result = provisioner.provision(work, product_type_id=2, product_type_name="Source Repositories")
        self.assertEqual(result.status, "confirmed")
        self.assertEqual(result.binding.native_id, "44")
        requests = [call.args[0] for call in self.authorize.call_args_list if call.args[0].method == "POST"]
        self.assertTrue(requests)
        self.assertEqual(len({req.context.request_id for req in requests}), 1)
        self.assertTrue(all(req.context.generation_id is None and req.intent_sha256 for req in requests))
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_DD"] * 4)

    def running_submission(self, *, recurring=False):
        """Retain an actual durable running intent for receipt-only testing."""
        pending = self.f.store.load(self.work.unit.key)
        running = self.f.store.update(pending.key, expected_sha256=pending.sha256,
            event=start(pending, generation=self.work.unit.artifact.event(),
                        bindings={"project": "42", "context": "7", "stream": "30" if recurring else None}))
        selected = self.f.initial.selected
        args = dict(selected=selected, stream=self.stream, generation=selected.generation,
                    running=running, observed_version="3.5.400", recurring=recurring)
        path, fields = submission_fields(self.value["consumer"]["settings"], **args)
        return running, selected, args, path, fields

    def test_actual_receipt_identity_and_original_bytes(self):
        """Authenticate only actual returned acceptance; substitution never confirms."""
        running, selected, args, path, fields = self.running_submission()
        with self.assertRaises(ConsumerTransportError):
            self.transport.submission_client(self.native.work, "POST", path, dict(fields, build_id="other"),
                                              prior_history_ids=frozenset(), **args)
        self.assertEqual(self.environment.reads, [])
        client = self.transport.submission_client(self.native.work, "POST", path, fields,
                                                  prior_history_ids=frozenset(), **args)
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.getresponse.side_effect = None
        self.f.f.connection.getresponse.return_value = response({"deduplication_complete": False}, status=201)
        receipt = client.submit_sarif(**args)
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_DD"])
        self.assertIn(selected.data, self.f.f.connection.request.call_args.kwargs["body"])
        self.assertIn(running.current["attempt_id"].encode(), self.f.f.connection.request.call_args.kwargs["body"])
        self.assertTrue(self.transport.verify_submission(self.native, running, receipt, selected))
        self.assertFalse(receipt.payload["deduplication_complete"])
        self.assertFalse(self.transport.verify_submission(
            self.native, running, AcceptedSubmission(receipt.status, dict(receipt.payload)), selected))
        self.assertFalse(self.transport.verify_submission(
            self.native, running, receipt, replace(selected, data=b"different")))
        self.assertFalse(self.transport.verify_submission(self.native, running, receipt, selected, frozenset({9})))
        receipt.payload["deduplication_complete"] = True
        self.assertFalse(self.transport.verify_submission(self.native, running, receipt, selected))
        self.assertIsNone(client._credential)
        # The witness must not prolong the actual receipt or payload lifetime.
        witness = self.transport._witness
        self.assertIs(witness.receipt(), receipt)
        del receipt
        self.assertIsNone(witness.receipt())

    def test_lost_receipt_and_recurring_baseline(self):
        """Correlate actual recurring prior history and retain uncertainty on lost response."""
        self.value["streams"][0]["native_test_id"] = 30
        self.plan = self.fixture.parse(self.value)
        transport = self.make_transport()
        running, selected, args, path, fields = self.running_submission(recurring=True)
        with self.assertRaises(ConsumerTransportError):
            transport.submission_client(self.native.work, "POST", path, fields,
                                        prior_history_ids=frozenset(), **args)
        client = transport.submission_client(self.native.work, "POST", path, fields,
                                             prior_history_ids=frozenset({9}), **args)
        self.f.f.connection.getresponse.side_effect = TimeoutError("fixture")
        with self.assertRaises(ApplicationError):
            client.submit_sarif(**args)
        self.assertFalse(transport.verify_submission(
            self.native, running, AcceptedSubmission(201, {}), selected, frozenset({9})))
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_DD"])
        with self.assertRaises(ApplicationError):
            client.submit_sarif(**args)
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_DD"])

    def test_native_phase_initial_delivery(self):
        """Wire the actual native importer and semantic verifier through the scoped factory."""
        products = self.f.bindings._products
        products._client_for = self.transport.client_for
        products._submission_client_for = self.transport.submission_client
        result = self.f.execute((self.work,), self.source, verify_submission=self.transport.verify_submission)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.streams[0].checkpoint.current["bindings"]["stream"], "30")
        self.assertEqual(self.f.initial.posts, 1)
        self.assertTrue(self.environment.reads)
        self.assertEqual(set(self.environment.reads), {"NOCTIS_SECRET_DD"})
        requests = [call.args[0] for call in self.authorize.call_args_list if call.args[0].method == "POST"]
        self.assertTrue(requests)
        self.assertTrue(all(req.context.operation == "consume_sarif"
                            and req.context.generation_id == self.source.manifest.identity.generation_id
                            and req.context.analyzer_id == self.stream.analyzer_id
                            and req.prior_history_ids == frozenset() for req in requests))
