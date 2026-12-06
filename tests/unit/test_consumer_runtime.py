"""Exercise the actual protected named-consumer runtime with offline native HTTPS fixtures."""

import copy
import unittest
from dataclasses import asdict

from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan, EngagementProvisioner
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner
from noctis_lorica.checkpoint import CheckpointKey, abandoned_event
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_runtime import ConsumerRuntime, ConsumerRuntimeError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InstanceBinding
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.stream_order import StreamOrdering
from test_checkpoint import finish, start
from test_defectdojo_client import response
from test_defectdojo_provision import _page
from test_defectdojo_test import _TIME
from test_consumer_transport import _Environment
import test_consumer_evidence


class ConsumerRuntimeTests(unittest.TestCase):
    """Use actual independent protected issuer records and existing native adapters."""

    def setUp(self):
        """Install a real inert consumer and capture its original content identity."""
        self.e = test_consumer_evidence.ConsumerEvidenceTests()
        self.e.setUp()
        self.addCleanup(self.e.doCleanups)
        self.f = self.e.fixture.f
        self.f.settings["plugins"]["search_paths"] = [str(self.e.plugin.search_root)]
        self.f.settings["plugins"]["excluded_roots"] = []
        consumer = self.e.value["consumer"]
        registry = self.e.plugin.registry([InstanceBinding("dd", consumer["plugin_id"], "consumer", ("consume_sarif",))])
        self.installed = capture_run_identity(registry, deployment_id="deployment",
                                              run_id=self.f.header.run_id).instances[0]
        self.e.current = resolve_configuration(self.f.settings).settings
        self.e.value["current_deployment_sha256"] = _hash(_canonical(self.e.current))
        self.environment = _Environment()
        self.new_delivery()

    def new_delivery(self, *, native=None):
        """Create another exact original scan and consumer selection with real installed fingerprint."""
        self.source = self.f.new_source(consumer_identity=self.installed)
        self.work = self.f.consumer(self.source, "REPOSITORY_TRIVY")
        self.f.prepare_initial(self.work, self.source)
        self.e.scope = self.e.fixture.scope = type(self.e.scope)(
            self.f.header.deployment_id, self.f.header.storage_id, self.e.scope.registry_id,
            self.f.header.run_id, self.f.header.sha256, "dd")
        self.e.value["scope"] = asdict(self.e.scope)
        row = self.e.value["streams"][0]
        ref = self.work.unit.artifact
        row.update(checkpoint_sha256=self.work.checkpoint_sha256, native_test_id=native,
                   artifact={"run_id": ref.generation.run_id, "generation_id": ref.generation.generation_id,
                             "source_header_sha256": ref.source_header_sha256,
                             "source_checkpoint_sha256": ref.source_checkpoint_sha256,
                             "manifest_sha256": ref.manifest_sha256, "artifact_path": ref.artifact_path,
                             "artifact_sha256": ref.artifact_sha256})
        self.f.f.connection.request.reset_mock()

    def runtime(self, *, edit=None, **changes):
        """Load exact protected independent evidence, without bypassing any production guard."""
        plan, _, records, authority = self.e.build(edit=edit)
        options = dict(expected_scope=self.e.scope, expected_sha256=plan.sha256, identity=self.f.identity,
                       authority_path=self.e.authority_path, authority_sha256=_hash(_canonical(authority)),
                       evidence_directory=self.e.directory, current_deployment=lambda: self.e.current,
                       environment=self.environment, validate_plugin_settings=self.f.validate,
                       clock=lambda: self.e.now, timeout_seconds=0)
        options.update(changes)
        return ConsumerRuntime(plan, **options)

    def test_actual_initial_delivery_and_confirmed_skip(self):
        """Deliver through scoped native HTTPS, then independently select confirmed history."""
        runtime = self.runtime()
        self.assertEqual(self.environment.reads, [])
        result = runtime.execute()
        self.assertEqual(result.status, "success")
        checkpoint = result.streams[0].checkpoint
        self.assertEqual(checkpoint.state, "success")
        self.assertEqual(checkpoint.current["bindings"]["stream"], "30")
        self.assertEqual(self.f.initial.posts, 1)
        self.assertEqual(set(self.environment.reads), {"NOCTIS_SECRET_DD"})
        self.assertEqual(self.f.store.load(self.source.checkpoint.key), self.source.checkpoint)
        with self.assertRaises(ConsumerRuntimeError):
            runtime.execute()
        self.e.value["streams"][0].update(checkpoint_sha256=checkpoint.sha256, native_test_id=30)
        self.environment.reads.clear()
        self.f.f.connection.request.reset_mock()
        result = self.runtime().execute()
        self.assertEqual(result.status, "success")
        self.assertEqual(result.streams[0].checkpoint, checkpoint)
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()

    def test_revoked_and_mismatched_authority_never_resolve_credentials(self):
        """Reject an altered independent selection and a revoked runtime before transport."""
        with self.assertRaises(ConsumerRuntimeError):
            self.runtime(authority_sha256="0" * 64)
        runtime = self.runtime()
        self.e.authority_path.unlink()
        with self.assertRaises(ConsumerRuntimeError):
            runtime.execute()
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()
        self.assertEqual(self.f.store.load(self.work.unit.key).sha256, self.work.checkpoint_sha256)

    def test_unresolved_effect_blocks_without_retry(self):
        """Retain exact original uncertain checkpoint, never infer a new attempt."""
        pending = self.f.store.load(self.work.unit.key)
        running = self.f.store.update(pending.key, expected_sha256=pending.sha256,
            event=start(pending, generation=self.work.unit.artifact.event(),
                        bindings={"project": "42", "context": "7", "stream": None}))
        uncertain = self.f.store.update(running.key, expected_sha256=running.sha256,
                                        event=abandoned_event(running, _TIME))
        self.e.value["streams"][0]["checkpoint_sha256"] = uncertain.sha256
        result = self.runtime().execute()
        self.assertEqual(result.status, "failure")
        self.assertTrue(result.stopped)
        self.assertEqual(self.f.store.load(running.key), uncertain)
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()

    def test_reconciled_no_effect_retries_exact_original(self):
        """Select only a separately reconciled prior failure, preserving original history."""
        pending = self.f.store.load(self.work.unit.key)
        running = self.f.store.update(pending.key, expected_sha256=pending.sha256,
            event=start(pending, generation=self.work.unit.artifact.event(),
                        bindings={"project": "42", "context": "7", "stream": None}))
        uncertain = self.f.store.update(running.key, expected_sha256=running.sha256,
                                        event=abandoned_event(running, _TIME))
        failed = self.f.store.update(uncertain.key, expected_sha256=uncertain.sha256,
                                     event=finish(uncertain, "failed", "reconciled_no_effect"))
        self.e.value["streams"][0]["checkpoint_sha256"] = failed.sha256
        result = self.runtime().execute()
        self.assertEqual(result.status, "success")
        final = result.streams[0].checkpoint
        history = failed.document()["history"]
        self.assertEqual(final.document()["history"][:len(history)], history)
        self.assertEqual(final.current["generation"], self.work.unit.artifact.event())
        self.assertNotEqual(final.current["attempt_id"], failed.current["attempt_id"])
        self.assertEqual(self.f.initial.posts, 1)

    def test_missing_order_is_not_initialized_implicitly(self):
        """No native call or state repair when exact stream order is absent."""
        from noctis_lorica.stream_order import StreamOrdering
        name, _ = StreamOrdering(self.f.identity)._record(self.work.unit.key)
        order = self.f.identity.root / "runs" / name
        order.unlink()
        result = self.runtime().execute()
        self.assertEqual(result.status, "failure")
        self.assertTrue(result.stopped)
        self.assertFalse(order.exists())
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()

    def test_explicit_order_and_checkpoint_initialization(self):
        """Initialize only separately authorized genuinely new local state."""
        from noctis_lorica.stream_order import StreamOrdering
        key = self.work.unit.key
        name, _ = StreamOrdering(self.f.identity)._record(key)
        (self.f.identity.root / "runs" / name).unlink()
        (self.f.identity.root / "runs" / key.run_id / key.filename).unlink()
        row = self.e.value["streams"][0]
        row["checkpoint_sha256"] = None
        row["initialize"].update(checkpoint="c" * 64, ordering="c" * 64)
        result = self.runtime().execute()
        self.assertEqual(result.status, "success")
        self.assertEqual(result.streams[0].checkpoint.state, "success")
        self.assertEqual(self.f.initial.posts, 1)
        self.assertTrue((self.f.identity.root / "runs" / name).exists())

    def prepare_contained_distinct_project(self):
        """Build an independently selected blocked project before valid delivery."""
        fixture = self.f.f.fixture
        source = SourceBinding("forge", "43")
        metadata = SourceMetadata("org", "other", False)
        with fixture.writer.transaction() as tx:
            record = tx.register(source, metadata, "other-allocated")
        context = fixture.context
        observed = SourceObservation(source, metadata, "https://forge.example.invalid/org/other.git",
                                     "main", False, False)
        work = ProjectWork("deployment", record.project_id, source, "provision", "dd", "setup-other", True)
        products = ProductProvisioner(self.f.identity, registry_id=self.e.scope.registry_id,
            observed_version="3.5.400", client_for=self.f.f.client_for,
            current_configuration=lambda _: ForgeConfiguration(self.e.current, validate_plugin_settings=self.f.validate),
            current_observation=lambda _: (context, observed),
            authorize=lambda *_: True, authorize_create=lambda *_: True, timeout_seconds=0)
        products.initialize(work, authorize_empty=lambda *_: True)
        product = {"id": 44, "name": record.allocated_name, "prod_type": 2}
        connection = self.f.f.connection
        connection.getresponse.side_effect = [
            response(self.f.f.type_row), response(_page([])), response(product, status=201), response(product)]
        self.assertEqual(products.provision(work, product_type_id=2,
                                           product_type_name="Source Repositories").status, "confirmed")
        contexts = EngagementProvisioner(products, authorize_engagement=lambda *_: True)
        parent = EngagementPlan(work, 2, "Source Repositories", "nightly", "2026-12-04", "2027-01-03")
        contexts.initialize(parent, authorize_empty=lambda *_: True)
        engagement = {"id": 8, "name": "nightly", "product": 44, "status": "In Progress",
                      "deduplication_on_engagement": True}
        connection.getresponse.side_effect = [
            response(self.f.f.type_row), response(product), response(_page([])),
            response(engagement, status=201), response(engagement)]
        self.assertEqual(contexts.provision(parent).status, "confirmed")
        key = CheckpointKey("deployment", self.e.scope.run_id, "consume", "consume_sarif",
                            project_id=record.project_id, instance_id="dd",
                            scanner_instance_id="scanner", analyzer_id="REPOSITORY_TRIVY")
        pending = self.f.store.create(key, header_sha256=self.e.scope.header_sha256, timestamp=_TIME)
        StreamOrdering(self.f.identity, validate_plugin_settings=self.f.validate).initialize(
            key, authorize_empty=lambda _: True)
        project = copy.deepcopy(self.e.value["projects"][0])
        project.update(project_id=record.project_id, product_id=44, engagement_id=8)
        project["observation"].update(native_id="43", name="other", canonical_path="org/other",
                                      clone_url=observed.clone_url)
        row = copy.deepcopy(self.e.value["streams"][0])
        row.update(project_id=record.project_id, checkpoint_sha256=pending.sha256,
                   artifact=None, test_type_id=None)
        self.e.value["projects"].insert(0, project)
        self.e.value["streams"].insert(0, row)
        self.f.initial.records = fixture.reader.read().records
        self.f.prepare_initial(self.work, self.source)
        connection.request.reset_mock()
        return key, pending, connection

    def test_contained_distinct_project_can_continue(self):
        """A known pending blocked project does not suppress independent eligible delivery."""
        key, pending, connection = self.prepare_contained_distinct_project()
        result = self.runtime().execute()
        self.assertEqual(result.status, "failure")
        self.assertFalse(result.stopped)
        self.assertEqual([item.status for item in result.streams], ["blocked", "complete"])
        self.assertEqual(self.f.store.load(key), pending)
        self.assertEqual(self.f.initial.posts, 1)
        self.assertTrue(all("/products/44/" not in call.args[1] and "/engagements/8/" not in call.args[1]
                            for call in connection.request.call_args_list))

    def test_changed_configuration_and_installation_block(self):
        """Current allowed instance, credential and installation remain independently checked."""
        changed = copy.deepcopy(self.e.current)
        next(row for row in changed["instances"] if row["id"] == "dd")["credential_id"] = "other"
        # Build the independently pinned evidence against the original settings.
        # Present the changed settings only to the actual runtime under test.
        with self.assertRaises(ConsumerRuntimeError):
            self.runtime(current_deployment=lambda: changed)
        runtime = self.runtime()
        original = self.e.current
        self.e.current = changed
        with self.assertRaises(ConsumerRuntimeError):
            runtime.execute()
        self.e.current = original
        runtime = self.runtime()
        self.e.plugin.executable.write_bytes(b"#!/bin/sh\nexit 98\n")
        with self.assertRaises(ConsumerRuntimeError):
            runtime.execute()
        self.assertEqual(self.environment.reads, [])
        self.f.f.connection.request.assert_not_called()
