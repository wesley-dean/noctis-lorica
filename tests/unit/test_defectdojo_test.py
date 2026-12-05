"""Verify native Test bindings with real registry, checkpoints and fake HTTPS."""

import copy
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_stream import StreamKey
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestBindingError, TestPlan
from noctis_lorica.checkpoint import CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment, RemoteOperation
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.stream_order import StreamOrdering
from test_defectdojo_client import response
import test_defectdojo_engagement

_TIME = "2026-12-04T02:00:00.000000Z"
_DIGEST = "a" * 64


def _page(rows):
    """Return a complete synthetic DRF page."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class NativeTestBindingTests(unittest.TestCase):
    """Exercise exact parent and analyzer validation before local publication."""

    def setUp(self):
        """Provision synthetic parents and create a real ordered consume attempt."""
        self.e = test_defectdojo_engagement.EngagementProvisioningTests()
        self.e.setUp()
        self.addCleanup(self.e.doCleanups)
        self.e.initialize()
        self.e.replies(response(_page([])), response(self.e.row, status=201), response(self.e.row))
        self.assertEqual(self.e.provision().status, "confirmed")
        self.f = self.e.f
        self.f.connection.reset_mock()
        self.f.factory.reset_mock()
        self.authorize = Mock(return_value=True)
        self.bindings = TestBindings(self.e.provisioner, authorize_stream=self.authorize)
        work = replace(self.f.work, operation="import")
        self.stream = StreamKey("dd", work.project_id, "scanner", "REPOSITORY_TRIVY")
        self.plan = TestPlan(work, self.stream, 2, "Source Repositories", (self.stream,))
        self.row = {"id": 30, "engagement": 7, "title": "megalinter-trivy",
                    "test_type": 395, "scan_type": "SARIF",
                    "test_type_name": "Trivy (MegaLinter REPOSITORY_TRIVY) Scan (SARIF)"}
        self._prepare_run()

    def _prepare_run(self):
        """Create real original intent and reserve a synthetic completed scan."""
        identity = self.f.identity
        settings = copy.deepcopy(self.f.fixture.settings)
        settings["storage"]["root"] = str(identity.root)
        effective = resolve_configuration(settings)
        snapshot = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"))
        instances = tuple(sorted((InstanceIdentity(
            item["id"], item["plugin"], item["kind"], "1", 1,
            tuple(item["required_capabilities"]), f"/opt/noctis/{item['plugin']}/plugin.json",
            "plugin", _DIGEST, _DIGEST, 0o600, 0o700)
            for item in effective.settings["instances"]), key=lambda item: item.instance_id))
        run = new_run_id()
        header = RunStore(identity).create(build_run_header(
            storage_id=identity.storage_id, configuration=snapshot,
            plugins=RunPluginIdentity(identity.deployment_id, run, instances),
            created_at=_TIME, phases=("discovery", "scan", "consume"),
            inventory_run_id=run, inventory_sha256=None))
        self.store = CheckpointStore(identity)
        self.wrapper = RemoteOperation(identity, clock=lambda: _TIME)
        self.key = CheckpointKey(identity.deployment_id, run, "consume", "consume_sarif",
                                 project_id=self.stream.project_id, instance_id="dd",
                                 scanner_instance_id="scanner", analyzer_id=self.stream.analyzer_id)
        self.pending = self.store.create(self.key, header_sha256=header.sha256, timestamp=_TIME)
        self.generation = {"run_id": run, "generation_id": new_run_id(),
                           "manifest_sha256": _DIGEST, "artifact_path": "sarif/REPOSITORY_TRIVY.sarif",
                           "artifact_sha256": "b" * 64}
        initialize_generation_order(identity, self.stream.project_id, "scanner",
                                    authorize_empty=lambda _: True)
        StreamOrdering(identity).initialize(self.key, authorize_empty=lambda _: True)
        scan_key = CheckpointKey(identity.deployment_id, run, "scan", "scan",
                                 project_id=self.stream.project_id, instance_id="scanner")
        pending = self.store.create(scan_key, header_sha256=header.sha256, timestamp=_TIME)
        evidence = dict(self.generation, manifest_sha256=None, artifact_path=None, artifact_sha256=None)
        running = self.store.update(scan_key, expected_sha256=pending.sha256,
            event=dict(pending.current, state="running", reason="started",
                       attempt_id=new_attempt_id(), generation=evidence))
        self.store.update(scan_key, expected_sha256=running.sha256,
            event=dict(running.current, state="success", reason="confirmed",
                       generation=dict(evidence, manifest_sha256=_DIGEST)))

    def _replies(self, detail):
        """Supply exact parent detail followed by synthetic Test evidence."""
        self.f.connection.getresponse.side_effect = [
            response(self.f.type_row), response(self.f.product_row), response(self.e.row), detail]

    def resolve(self, plan=None):
        """Resolve under the required project then stream coordination."""
        plan = self.plan if plan is None else plan
        with self.bindings.project_lock(plan):
            with self.f.provisioner._coordinator.acquire(plan.stream.lock_key, timeout_seconds=0):
                return self.bindings.resolve_locked(plan)

    def execute(self, *, assessment=None, changes=None):
        """Use the actual remote wrapper with synthetic independent verification."""
        assessment = assessment or RemoteAssessment("confirmed", ("42", "7", "30"), "9")

        def verify(running, _):
            """Publish only after a synthetic independently confirmed assessment."""
            self._replies(response(dict(self.row, build_id=running.current["attempt_id"],
                                        **(changes or {}))))
            return self.bindings.persist_confirmed_locked(self.plan, running, assessment)

        with self.bindings.project_lock(self.plan):
            return self.wrapper.execute(
                self.key, expected_sha256=self.pending.sha256, generation=self.generation,
                bindings={"project": "42", "context": "7", "stream": None},
                authorize=lambda _: True, freshness=lambda _: True,
                invoke=lambda _: object(), verify=verify)

    def test_confirmed_and_renamed(self):
        """Publish the verified native binding before confirmed checkpoint success."""
        self._replies(response(_page([])))
        self.assertEqual(self.resolve().status, "missing")
        outcome = self.execute()
        self.assertEqual(outcome.state, "success")
        binding = ConsumerBinding("dd", "stream", "30", "scanner", "REPOSITORY_TRIVY")
        self.assertEqual(outcome.current["bindings"]["stream"], "30")
        self.assertIn(binding, self.f.fixture.reader.read().records[0].consumer_bindings)
        self._replies(response(dict(self.row, title="renamed")))
        result = self.resolve()
        self.assertEqual((result.status, result.binding), ("bound", binding))
        self.assertEqual(self.f.factory.call_args.args[1:3], ("GET", "tests/30/"))

    def test_bound_missing_and_wrong_stream(self):
        """Never infer recreation or association from missing or wrong detail."""
        self.assertEqual(self.execute().state, "success")
        for detail in (response({}, status=404), response(dict(self.row, engagement=8)),
                       response(dict(self.row, id=31)),
                       response(dict(self.row, test_type_name="unrelated"))):
            self._replies(detail)
            self.assertEqual(self.resolve().status, "indeterminate")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 3)

    def test_unbound_title_is_not_adoption(self):
        """A matching title or incomplete list never authorizes an association."""
        for detail in (response(_page([self.row])), response({}, status=403)):
            self._replies(detail)
            self.assertNotEqual(self.resolve().status, "missing")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 2)

    def test_unconfirmed_assessment(self):
        """Do not persist a binding for a merely accepted or uncertain import."""
        result = self.execute(assessment=RemoteAssessment("uncertain"))
        self.assertEqual(result.state, "indeterminate")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 2)

    def test_wrong_creation_evidence(self):
        """A different initial title cannot be published even with an assessment."""
        result = self.execute(changes={"title": "other"})
        self.assertEqual(result.state, "indeterminate")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 2)

    def test_conflicting_native_reservation(self):
        """Reject another analyzer's native ID without overwriting its binding."""
        other = StreamKey("dd", self.stream.project_id, "scanner", "REPOSITORY_SEMGREP")
        self.plan = replace(self.plan, inventory=(self.stream, other))
        binding = ConsumerBinding("dd", "stream", "30", "scanner", other.analyzer_id)
        with self.f.fixture.writer.transaction() as transaction:
            record = transaction.snapshot.by_id(self.stream.project_id)
            transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))
        before = self.f.fixture.reader.read().records
        self.assertEqual(self.execute().state, "indeterminate")
        self.assertEqual(self.f.fixture.reader.read().records, before)

    def test_local_publication_failure(self):
        """An uncertain local binding publication cannot report remote success."""
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("fixture failure")):
            outcome = self.execute()
        self.assertEqual(outcome.state, "indeterminate")
        self.assertEqual(len(self.f.fixture.reader.read().records[0].consumer_bindings), 2)

    def test_title_collision_and_authority(self):
        """Reject normalized competing streams and denied current scope."""
        other = replace(self.stream, scanner_instance_id="other")
        self._replies(response(_page([])))
        self.assertNotEqual(self.resolve(replace(self.plan, inventory=(self.stream, other))).status, "missing")
        self.authorize.return_value = False
        self.assertEqual(self.resolve().status, "blocked")

    def tearDown(self):
        """No binding component performs a remote mutation."""
        self.assertTrue(all(call.args[0] == "GET"
                            for call in self.f.connection.request.call_args_list))
