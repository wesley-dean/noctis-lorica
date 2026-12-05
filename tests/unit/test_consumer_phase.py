"""Exercise named consumer composition using protected records and fake HTTPS."""

import copy
import json
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.adapters.defectdojo_configuration import validate_defectdojo_settings
from noctis_lorica.adapters.defectdojo_sarif import select_individual_sarif
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan
from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.checkpoint import CheckpointKey, abandoned_event
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.consumer_phase import ConsumerPhase, ConsumerPhaseError, ConsumerWork, ParentWork
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.remote_operation import RemoteOperation
from noctis_lorica.report_inventory import build_staged_manifest
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.retry_plan import ArtifactReference, RetryUnit, SourceEvidence
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_evidence import unresolved_evidence
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.stream_order import StreamOrdering
from test_checkpoint import start
from test_defectdojo_client import settings
from test_defectdojo_test import _DIGEST, _TIME
from test_megalinter_coverage import _copy_reports
import test_defectdojo_initial
import test_defectdojo_recurring
from test_defectdojo_empirical import _events
import test_report_inventory

_TRIVY = "REPOSITORY_TRIVY"
_SEMGREP = "REPOSITORY_SEMGREP"


class ConsumerPhaseTests(unittest.TestCase):
    """Compose actual original report verification and governed native importers."""

    def setUp(self):
        """Reuse fake HTTPS, independently confirmed parent and registry fixtures."""
        self.initial = test_defectdojo_initial.InitialImportTests()
        self.initial.setUp()
        self.addCleanup(self.initial.doCleanups)
        self.t, self.f = self.initial.t, self.initial.f
        self.identity = self.f.identity
        self.settings = copy.deepcopy(self.f.fixture.settings)
        self.settings["storage"]["root"] = str(self.identity.root)
        next(row for row in self.settings["instances"] if row["id"] == "dd")["configuration"] = settings()
        self.store = CheckpointStore(self.identity, validate_plugin_settings=self.validate)
        self.t.store = self.store
        self.remote = RemoteOperation(self.identity, clock=lambda: _TIME,
                                      validate_plugin_settings=self.validate, timeout_seconds=0)
        self.bindings = TestBindings(self.t.e.provisioner, authorize_stream=lambda *_: True,
                                     validate_plugin_settings=self.validate)
        self.phase = ConsumerPhase(self.bindings, self.remote, validate_plugin_settings=self.validate)
        self.parent = ParentWork(self.t.e.plan)
        self.inventory = (self.t.stream, replace(self.t.stream, analyzer_id=_SEMGREP))

    @staticmethod
    def validate(plugin_id, kind, value):
        """Validate the fictional consumer using the real vendor settings schema."""
        if kind == "consumer":
            validate_defectdojo_settings(value)
        elif value:
            raise AssertionError("unexpected fixture configuration")

    def new_source(self, *, consumer_identity=None, project=None, header=None, report_root=None):
        """Publish a synthetic managed scan using checksummed empirical report bytes.

        Optional project and existing header allow a multi-project same-run
        fixture; optional report_root supplies already checked fixture bytes.
        No scanner or source checkout is invoked.
        """
        if header is None:
            run = new_run_id()
            effective = resolve_configuration(self.settings)
            snapshot = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"),
                                                      validate_plugin_settings=self.validate)
            instances = tuple(sorted((InstanceIdentity(
                item["id"], item["plugin"], item["kind"], "1", 1, tuple(item["required_capabilities"]),
                f"/opt/noctis/{item['plugin']}/plugin.json", "plugin", _DIGEST, _DIGEST, 0o600, 0o700)
                for item in effective.settings["instances"]), key=lambda item: item.instance_id))
            if consumer_identity is not None:
                instances = tuple(consumer_identity if item.instance_id == "dd" else item for item in instances)
            self.header = RunStore(self.identity, validate_plugin_settings=self.validate).create(build_run_header(
                storage_id=self.identity.storage_id, configuration=snapshot,
                plugins=RunPluginIdentity(self.identity.deployment_id, run, instances),
                created_at=_TIME, phases=("discovery", "scan", "consume"),
                inventory_run_id=run, inventory_sha256=None, validate_plugin_settings=self.validate))
        else:
            self.header = header
            run = header.run_id
        project_id = self.t.stream.project_id if project is None else project.project_id
        key = CheckpointKey("deployment", run, "scan", "scan",
                            project_id=project_id, instance_id="scanner")
        (Path(self.identity.root) / "reports" / key.project_id / run).mkdir(parents=True, mode=0o700)
        generation = GenerationIdentity("deployment", run, key.project_id, "scanner", new_run_id())
        pending = self.store.create(key, header_sha256=self.header.sha256, timestamp=_TIME, schema_version=2)
        event = dict(start(pending, generation={"run_id": run, "generation_id": generation.generation_id,
                                               "manifest_sha256": None, "artifact_path": None,
                                               "artifact_sha256": None}),
                     scan_evidence=unresolved_evidence([_TRIVY, _SEMGREP]))
        running = self.store.update(key, expected_sha256=pending.sha256, event=event)
        fixture = test_report_inventory.ReportInventoryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        if report_root is None:
            root = fixture.f.source.parent / "empirical" / REPORT_NAME
            root.parent.mkdir()
            _copy_reports("findings", root)
        else:
            root = report_root
        coverage = classify_reports(root, [_TRIVY, _SEMGREP])
        fixture.provenance["scope"]["expected_analyzers"] = [_TRIVY, _SEMGREP]
        fixture.provenance["tool"]["version"] = coverage.version
        binding = self.f.work.source if project is None else project.source
        namespace, name = ("org", "repo") if project is None else (project.metadata.namespace, project.metadata.name)
        fixture.provenance["source"].update(forge_instance_id=binding.forge_instance_id,
                                            native_id=binding.native_id, namespace=namespace, name=name)
        original = next(row for row in self.header.document()["plugins"]["snapshot"]["instances"]
                        if row["instance_id"] == "scanner")
        fixture.provenance["plugin"] = {field: original[field] for field in fixture.provenance["plugin"]}
        fixture.request["instance_id"] = fixture.response["instance_id"] = "scanner"
        fixture.request["parameters"].update(project_id=key.project_id, generation_id=generation.generation_id,
                                              expected_analyzers=[_TRIVY, _SEMGREP],
                                              output_root=str(root.parent))
        fixture.response["result"].update(project_id=key.project_id, generation_id=generation.generation_id,
                                           output_root=str(root.parent), tool=fixture.provenance["tool"],
                                           analyzers=list(coverage.analyzers), artifacts=list(coverage.artifacts))
        publisher = GenerationPublisher(self.identity)
        with publisher.lock(generation):
            stage = stage_report_tree(self.identity, generation, root, staging_id=fixture.f.staging_id,
                                      quiescent=lambda: True)
            manifest = build_staged_manifest(
                self.identity, stage, provenance=fixture.provenance,
                request=json.dumps(fixture.request).encode(), response=json.dumps(fixture.response).encode(),
                quiescent=lambda: True)
        prepared = self.store.update(key, expected_sha256=running.sha256,
            event=dict(running.current, reason="prepared",
                       scan_evidence=unresolved_evidence([_TRIVY, _SEMGREP],
                                                          prepared_manifest_sha256=manifest.sha256)))
        publisher.publish(stage, document=manifest.record, expected_sha256=manifest.sha256,
                          authorized=lambda: True, quiescent=lambda: True)
        scan = self.store.finish_scan(key, expected_sha256=prepared.sha256, timestamp=_TIME,
                                      publication="published", authorized=lambda: True, quiescent=lambda: True)
        self.assertEqual(scan.state, "success")
        return SourceEvidence(scan, manifest)

    def consumer(self, source, analyzer, *, uncertain=False, initialize_order=True):
        """Create explicit independently initialized per-run delivery selection."""
        manifest, scan = source.manifest, source.checkpoint
        row = next(row for row in scan.current["scan_evidence"]["analyzers"] if row["analyzer_id"] == analyzer)
        reference = ArtifactReference(manifest.identity, scan.header_sha256, scan.sha256,
                                      manifest.sha256, row["artifact"]["path"], row["artifact"]["sha256"])
        stream = replace(self.t.stream, analyzer_id=analyzer)
        key = CheckpointKey("deployment", self.header.run_id, "consume", "consume_sarif",
                            project_id=stream.project_id, instance_id="dd",
                            scanner_instance_id="scanner", analyzer_id=analyzer)
        pending = self.store.create(key, header_sha256=self.header.sha256, timestamp=_TIME)
        if initialize_order and analyzer != _TRIVY:
            StreamOrdering(self.identity, validate_plugin_settings=self.validate).initialize(
                key, authorize_empty=lambda _: True)
        if uncertain:
            running = self.store.update(key, expected_sha256=pending.sha256,
                                        event=start(pending, generation=reference.event(),
                                                    bindings={"project": "42", "context": "7", "stream": None}))
            pending = self.store.update(key, expected_sha256=running.sha256,
                                        event=abandoned_event(running, _TIME))
        plan = TestPlan(self.t.plan.work, stream, 2, "Source Repositories", self.inventory)
        return ConsumerWork(RetryUnit(key, True, EligibilityStatus.ALLOWED, True, True, reference),
                            pending.sha256, plan, 395)

    def execute(self, expected, source, **overrides):
        """Supply independently selected fictional authority and complete coverage."""
        options = dict(run_id=self.header.run_id, header_sha256=self.header.sha256, consumer_instance_id="dd",
                       expected=expected, sources=(source,), parents=(self.parent,),
                       current_deployment=lambda: resolve_configuration(self.settings).settings,
                       verify_adapter=lambda *_: True,
                       verify_plan=lambda *_: True, authorize_run=lambda *_: True,
                       authorize_source=lambda *_: True, authorize_work=lambda *_: True,
                       authorize_parent=lambda *_: True, freshness=lambda *_: True,
                       authorize_candidate=lambda *_: True, verify_submission=lambda *_: True,
                       integrity_verified=lambda: True, quiescent=lambda: True,
                       contained=lambda *_: True, independent=lambda *_: True)
        options.update(overrides)
        return self.phase.execute(**options)

    def prepare_initial(self, work, source):
        """Route actual native first import against the retained empirical report."""
        self.t.key = work.unit.key
        self.initial.selected = select_individual_sarif(
            self.identity, source.manifest.identity, document=source.manifest.record,
            expected_sha256=source.manifest.sha256, analyzer_id=_TRIVY, observed_version="3.5.400",
            authorized_published=lambda: True, quiescent=lambda: True)
        self.f.connection.getresponse.side_effect = self.initial.reply

    def test_independent_delivery_and_confirmed_skip(self):
        """Preserve an uncertain analyzer and missing project; deliver independent work once."""
        source = self.new_source()
        uncertain = self.consumer(source, _SEMGREP, uncertain=True)
        trivy = self.consumer(source, _TRIVY)
        missing_key = replace(trivy.unit.key, project_id=new_run_id())
        missing = ConsumerWork(RetryUnit(missing_key, True, EligibilityStatus.ALLOWED, True, True), None)
        self.prepare_initial(trivy, source)
        result = self.execute((uncertain, missing, trivy), source)
        self.assertEqual(result.status, "failure")
        self.assertEqual([row.status for row in result.streams], ["blocked", "blocked", "complete"])
        self.assertEqual(result.streams[0].checkpoint.state, "indeterminate")
        self.assertEqual(result.streams[2].checkpoint.state, "success")
        self.assertEqual(self.initial.posts, 1)
        self.assertEqual(self.store.load(source.checkpoint.key), source.checkpoint)
        completed = replace(trivy, checkpoint_sha256=result.streams[2].checkpoint.sha256)
        self.f.factory.reset_mock()
        repeated = self.execute((uncertain, missing, completed), source)
        self.assertEqual(repeated.streams[2].status, "complete")
        self.assertEqual(self.initial.posts, 1)
        self.f.factory.assert_not_called()

    def test_missing_manifest_and_unsupported_consumer(self):
        """No provision or delivery before verified original artifact and adapter identity."""
        source = self.new_source()
        work = self.consumer(source, _TRIVY)
        with self.assertRaises(ConsumerPhaseError):
            self.execute((work,), source, verify_adapter=lambda *_: False)
        # Raw declarations omit the inherited per-instance execution limits.
        with self.assertRaises(ConsumerPhaseError):
            self.execute((work,), source, current_deployment=lambda: self.settings)
        changed = copy.deepcopy(self.settings)
        changed["execution"]["workers"] += 1
        with self.assertRaises(ConsumerPhaseError):
            self.execute((work,), source,
                         current_deployment=lambda: resolve_configuration(changed).settings)
        self.f.factory.assert_not_called()
        path = (Path(self.identity.root) / "reports" / work.unit.key.project_id
                / source.manifest.identity.run_id / source.manifest.identity.generation_id / "manifest.json")
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        for missing in (False, True):
            with self.subTest(missing=missing):
                if missing:
                    path.unlink()
                result = self.execute((work,), source)
                self.assertEqual(result.status, "failure")
                self.assertEqual(result.streams[0].checkpoint.state, "pending")
                self.assertEqual(result.streams[0].checkpoint.sha256, work.checkpoint_sha256)
                self.f.factory.assert_not_called()
                self.assertEqual(self.initial.posts, 0)

    def test_independence_and_authority_denial(self):
        """Never admit dependent work or remote mutation after denied current scope."""
        source = self.new_source()
        uncertain = self.consumer(source, _SEMGREP, uncertain=True)
        work = self.consumer(source, _TRIVY)
        for changes in ({"independent": lambda *_: False}, {"contained": lambda *_: False},
                        {"authorize_work": lambda *_: False}):
            result = self.execute((uncertain, work), source, **changes)
            self.assertEqual(result.status, "failure")
            self.assertEqual(result.streams[1].checkpoint.state, "pending")
        self.f.factory.assert_not_called()

    def test_recurring_delivery_uses_bound_test(self):
        """Reimport a newer independently verified generation into the same native Test."""
        source = self.new_source()
        first_work = self.consumer(source, _TRIVY)
        self.prepare_initial(first_work, source)
        first = self.execute((first_work,), source)
        self.assertEqual(first.status, "success")
        checkpoint = first.streams[0].checkpoint
        self.assertEqual(checkpoint.current["bindings"]["stream"], "30")
        self.assertEqual(self.initial.posts, 1)
        original_bindings = self.f.fixture.reader.read().records
        next_source = self.new_source()
        next_work = self.consumer(next_source, _TRIVY)
        recurring = test_defectdojo_recurring.RecurringImportTests()
        recurring.t, recurring.f = self.t, self.f
        recurring.key = next_work.unit.key
        recurring.selected = select_individual_sarif(
            self.identity, next_source.manifest.identity, document=next_source.manifest.record,
            expected_sha256=next_source.manifest.sha256, analyzer_id=_TRIVY,
            observed_version="3.5.400", authorized_published=lambda: True, quiescent=lambda: True)
        recurring.history = [{"id": 9, "test": 30, "build_id": checkpoint.current["attempt_id"],
                              "type": "import", "findings_affected": [4]}]
        recurring.original = next(row["response"] for row in _events("reconciliation.jsonl")
                                  if row["event"] == "import_response" and row["label"] == "positive-async-wait")
        recurring.posts, recurring.failure = 0, None
        self.f.connection.getresponse.side_effect = recurring.reply
        result = self.execute((next_work,), next_source)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.streams[0].checkpoint.current["bindings"]["stream"], "30")
        self.assertEqual(recurring.posts, 1)
        self.assertEqual(self.f.fixture.reader.read().records, original_bindings)
        self.assertEqual(self.store.load(checkpoint.key), checkpoint)
