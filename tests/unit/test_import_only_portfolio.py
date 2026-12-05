"""Verify a 100-project same-run import-only restart through durable native boundaries.

All projects, scope authority and remote effects are synthetic. The scan
publications preserve checksummed empirical MegaLinter report samples;
the test runs no source checkout, scanner, external service or Jenkins.
"""

import hashlib
import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan, EngagementProvisioner
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner
from noctis_lorica.adapters.defectdojo_recovery import ImportRecovery
from noctis_lorica.adapters.defectdojo_stream import StreamKey, megalinter_test_title
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan, _TYPES
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_phase import ConsumerPhase, ConsumerWork, ParentWork
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.remote_operation import RemoteOperation
from noctis_lorica.report_staging import REPORT_NAME
from noctis_lorica.retry_plan import ArtifactReference, RetryUnit
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.stream_order import StreamOrdering
from test_defectdojo_client import _PREFIX, response
from test_defectdojo_test import _TIME
from test_megalinter_coverage import _copy_reports

import test_consumer_phase

_TRIVY = "REPOSITORY_TRIVY"
_SEMGREP = "REPOSITORY_SEMGREP"


def _page(rows):
    """Return complete, single-page synthetic native observations."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class _NativePortfolio:
    """Stateful offline destination with actual HTTPS request parsing.

    One specified submission fails before any effect; the model retains
    independent conclusive no-effect evidence, not just empty occupancy.
    Every successful submission creates exactly one native Test and
    history entry, and later reads reflect those actual synthetic effects.
    """

    def __init__(self, fixture, report_bytes):
        """Retain explicit synthetic scope and original artifact bytes."""
        self.fixture = fixture
        self.connection = fixture.f.connection
        self.store = fixture.store
        self.report_bytes = report_bytes
        self.products = {42: fixture.f.product_row}
        self.contexts = {7: fixture.t.e.row}
        self.tests, self.histories, self.findings = {}, {}, {}
        self.streams, self.accepted, self.no_effect = {}, {}, set()
        self.posts, self.reads = [], []
        self.fail_key = None
        self.fail_once = True
        self.connection.getresponse.side_effect = self.reply

    def reply(self):
        """Serve only expected native endpoints and exact multipart payloads."""
        call = self.connection.request.call_args
        method, target = call.args
        parsed = urlsplit(target)
        if not parsed.path.startswith(_PREFIX):
            raise AssertionError("unexpected destination prefix")
        path = parsed.path[len(_PREFIX):]
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if method == "POST":
            if path == "products/":
                row = json.loads(call.kwargs["body"])
                native = 1000 + len(self.products)
                if any(p["name"] == row["name"] for p in self.products.values()):
                    raise AssertionError("duplicate Product")
                self.products[native] = dict(row, id=native)
                return response(self.products[native], status=201)
            if path == "engagements/":
                row = json.loads(call.kwargs["body"])
                native = 2000 + len(self.contexts)
                if any(p["product"] == row["product"] and p["name"] == row["name"]
                       for p in self.contexts.values()):
                    raise AssertionError("duplicate Engagement")
                self.contexts[native] = dict(row, id=native)
                return response(self.contexts[native], status=201)
            if path != "import/":
                raise AssertionError("unexpected mutation")
            return self.submit(call)
        if method != "GET":
            raise AssertionError("unexpected method")
        self.reads.append(path)
        if path == "product_types/2/":
            return response(self.fixture.f.type_row)
        if path == "products/":
            return response(_page([p for p in self.products.values() if p["name"] == query["name_exact"]]))
        if path == "engagements/":
            return response(_page([p for p in self.contexts.values()
                                   if str(p["product"]) == query["product"] and p["name"] == query["name"]]))
        if path == "tests/":
            return response(_page([p for p in self.tests.values() if str(p["engagement"]) == query["engagement"]
                                   and p["title"] == query["title"]]))
        if path in ("test_imports/", "findings/"):
            native = int(query["test"])
            rows = self.histories if path == "test_imports/" else self.findings
            return response(_page(rows[native]))
        for label, records in (("products", self.products), ("engagements", self.contexts),
                               ("tests", self.tests)):
            if path.startswith(label + "/") and path.endswith("/"):
                return response(records[int(path.split("/")[1])])
        raise AssertionError("unexpected native read")

    def submit(self, call):
        """Apply one real submitted multipart request, or conclusively reject before effect."""
        message = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: " + call.kwargs["headers"]["Content-Type"].encode("ascii")
            + b"\r\nMIME-Version: 1.0\r\n\r\n" + call.kwargs["body"])
        parts = {part.get_param("name", header="content-disposition"): part.get_payload(decode=True)
                 for part in message.iter_parts()}
        engagement = int(parts["engagement"])
        title = parts["test_title"].decode("ascii")
        work = self.streams[(engagement, title)]
        key = work.unit.key
        attempt = parts["build_id"].decode("ascii")
        running = self.store.load(key)
        if (running.state != "running" or running.current["attempt_id"] != attempt
                or running.current["generation"] != work.unit.artifact.event()
                or parts["file"] != self.report_bytes[key.analyzer_id]
                or hashlib.sha256(parts["file"]).hexdigest() != work.unit.artifact.artifact_sha256
                or running.current["bindings"]["context"] != str(engagement)
                or parts["deduplication_execution_mode"] != b"sync"):
            raise AssertionError("submission differs from exact durable original evidence")
        self.posts.append((key, attempt))
        if key == self.fail_key and self.fail_once:
            self.fail_once = False
            # The synthetic provider itself guarantees no mutation or pending
            # asynchronous job here. The HTTP error alone proves nothing.
            self.no_effect.add((key, attempt))
            raise TimeoutError("synthetic pre-effect transport failure")
        if any(p["engagement"] == engagement and p["title"] == title for p in self.tests.values()):
            raise AssertionError("duplicate Test")
        native = 3000 + len(self.tests)
        history = 4000 + len(self.tests)
        product = self.contexts[engagement]["product"]
        self.tests[native] = {"id": native, "engagement": engagement, "title": title,
                              "test_type": work.test_type_id, "scan_type": "SARIF",
                              "test_type_name": _TYPES[key.analyzer_id], "build_id": attempt}
        finding = 5000 + len(self.tests)
        affected = [finding] if key.analyzer_id == _TRIVY else []
        self.histories[native] = [{"id": history, "test": native, "build_id": attempt,
                                  "type": "import", "findings_affected": affected}]
        self.findings[native] = [{"id": finding, "test": native, "active": True, "duplicate": False,
                                  "false_p": False, "is_mitigated": False, "out_of_scope": False,
                                  "risk_accepted": False, "verified": False}] if affected else []
        result = {"build_id": attempt, "deduplication_complete": True,
                  "deduplication_execution_mode": "sync", "product_type_id": 2,
                  "product_id": product, "engagement_id": engagement, "test": native,
                  "test_id": native, "scan_type": "SARIF"}
        self.accepted[(key, attempt)] = result
        return response(result, status=201)

    def authenticate(self, plan, running, actual, selected):
        """Correlate actual returned acceptance with the synthetic provider's exact effect."""
        key, attempt = running.key, running.current["attempt_id"]
        return (plan.stream.analyzer_id == key.analyzer_id and actual.status == 201
                and actual.payload == self.accepted.get((key, attempt))
                and selected.data == self.report_bytes[key.analyzer_id]
                and selected.sha256 == running.current["generation"]["artifact_sha256"])

    def no_effect_verified(self, plan, checkpoint, test_id, test_type_id):
        """Use independent synthetic no-effect evidence, not merely missing history."""
        return (test_id is None and test_type_id is None
                and (checkpoint.key, checkpoint.current["attempt_id"]) in self.no_effect
                and (checkpoint.key, checkpoint.current["attempt_id"]) not in self.accepted
                and plan.stream.analyzer_id == checkpoint.key.analyzer_id)


class ImportOnlyPortfolioTests(unittest.TestCase):
    """Exercise original publication, native import, explicit recovery and restart."""

    def setUp(self):
        """Build one real protected synthetic portfolio and retained original reports."""
        self.f = test_consumer_phase.ConsumerPhaseTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.report_root = Path(temporary.name) / REPORT_NAME
        _copy_reports("findings", self.report_root)
        self.report_bytes = {name: (self.report_root / "sarif" / (name + ".sarif")).read_bytes()
                             for name in (_TRIVY, _SEMGREP)}
        self.provider = _NativePortfolio(self.f, self.report_bytes)
        fixture = self.f.f.fixture
        self.configuration = resolve_configuration(self.f.settings).settings
        original = fixture.reader.read().by_id(fixture.original.project_id)
        self.projects = [original]
        for index in range(1, 100):
            # Each registry mutation consumes its own coordinated transaction.
            with fixture.writer.transaction() as tx:
                self.projects.append(tx.register(SourceBinding("forge", str(100 + index)),
                    SourceMetadata("org", "repo-" + str(index), False), "portfolio-" + str(index)))
        self.by_id = {project.project_id: project for project in self.projects}
        self.products = ProductProvisioner(self.f.identity,
            registry_id="bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb", observed_version="3.5.400",
            client_for=self.f.f.client_for, current_configuration=lambda _: ForgeConfiguration(
                self.configuration, validate_plugin_settings=self.f.validate),
            current_observation=self.observation, authorize=self.authorize_record,
            authorize_create=lambda record, work, type_id, name: (
                record.project_id == work.project_id and type_id == 2 and name == "Source Repositories"),
            timeout_seconds=0)
        self.engagements = EngagementProvisioner(self.products, authorize_engagement=lambda record, plan, product:
            record.project_id == plan.work.project_id and product.consumer_instance_id == "dd")
        self.bindings = TestBindings(self.engagements, authorize_stream=lambda record, plan:
            record.project_id == plan.work.project_id and record.source == plan.work.source,
            validate_plugin_settings=self.f.validate)
        self.sources, self.parents, self.work = [], [], []
        self.header = None
        for index, project in enumerate(self.projects):
            parent, context = self.prepare_parent(project, index)
            if index:
                initialize_generation_order(self.f.identity, project.project_id, "scanner",
                                            authorize_empty=lambda _: True)
            source = self.f.new_source(project=project, header=self.header, report_root=self.report_root)
            self.header = self.f.header
            self.sources.append(source)
            self.parents.append(ParentWork(parent))
            analyzers = (_SEMGREP, _TRIVY) if index == 73 else (_TRIVY,)
            inventory = tuple(StreamKey("dd", project.project_id, "scanner", name) for name in analyzers)
            for stream in inventory:
                work = self.prepare_stream(source, parent, stream, inventory, index)
                self.work.append(work)
                self.provider.streams[(context, megalinter_test_title(stream))] = work
                if index == 73 and stream.analyzer_id == _TRIVY:
                    self.provider.fail_key = work.unit.key
        # Remove the temporary original scanner output; the phase can only
        # read published generations. No checkout or scanner workspace exists.
        shutil.rmtree(self.report_root)
        self.provider.reads.clear()
        self.f.f.connection.request.reset_mock()

    def observation(self, record):
        """Return exact synthetic source observations without a source request."""
        return self.f.f.fixture.context, SourceObservation(record.source, record.metadata,
            "https://forge.example.invalid/" + record.metadata.canonical_path + ".git",
            "main", False, False)

    def authorize_record(self, record, work, context, observed):
        """Authorize only known exact synthetic source/consumer work."""
        return (record.project_id in self.by_id and record.source == work.source == observed.source
                and record.project_id == work.project_id and work.instance_id == "dd"
                and context == self.f.f.fixture.context)

    def prepare_parent(self, project, index):
        """Provision exact synthetic shared parents before the interruption scenario."""
        work = ProjectWork("deployment", project.project_id, project.source, "provision", "dd",
                           "portfolio-" + str(index), True)
        parent = EngagementPlan(work, 2, "Source Repositories", "nightly", "2026-12-04", "2027-01-03")
        if not index:
            return parent, 7
        self.products.initialize(work, authorize_empty=lambda record, scope: record.project_id == project.project_id)
        result = self.products.provision(work, product_type_id=2, product_type_name="Source Repositories")
        self.assertEqual(result.status, "confirmed")
        self.engagements.initialize(parent, authorize_empty=lambda record, plan, product:
            record.project_id == project.project_id and plan == parent)
        outcome = self.engagements.provision(parent)
        self.assertEqual(outcome.status, "confirmed")
        return parent, int(outcome.binding.native_id)

    def prepare_stream(self, source, parent, stream, inventory, index):
        """Create exact initial checkpoint and stream ordering using normal local boundaries."""
        manifest, scan = source.manifest, source.checkpoint
        row = next(row for row in scan.current["scan_evidence"]["analyzers"]
                   if row["analyzer_id"] == stream.analyzer_id)
        reference = ArtifactReference(manifest.identity, scan.header_sha256, scan.sha256, manifest.sha256,
                                      row["artifact"]["path"], row["artifact"]["sha256"])
        key = CheckpointKey("deployment", self.header.run_id, "consume", "consume_sarif",
                            project_id=stream.project_id, instance_id="dd", scanner_instance_id="scanner",
                            analyzer_id=stream.analyzer_id)
        pending = self.f.store.create(key, header_sha256=self.header.sha256, timestamp=_TIME)
        if index or stream.analyzer_id != _TRIVY:
            StreamOrdering(self.f.identity, validate_plugin_settings=self.f.validate).initialize(
                key, authorize_empty=lambda _: True)
        plan = TestPlan(replace(parent.work, operation="import"), stream, 2, "Source Repositories", inventory)
        return ConsumerWork(RetryUnit(key, True, EligibilityStatus.ALLOWED, True, True, reference),
                            pending.sha256, plan, 395 if stream.analyzer_id == _TRIVY else 396)

    def phase(self, expected):
        """Construct a fresh actual consumer phase with independent fictional guards."""
        remote = RemoteOperation(self.f.identity, clock=lambda: _TIME,
                                 validate_plugin_settings=self.f.validate, timeout_seconds=0)
        phase = ConsumerPhase(self.bindings, remote, validate_plugin_settings=self.f.validate)
        sources, parents = tuple(self.sources), tuple(self.parents)
        original = {source.manifest.identity: source for source in sources}
        units = {work.unit.key: work for work in expected}
        def authorized(header, work, checkpoint):
            """Require exact selected work and actual matching prior/running durable state."""
            return (header == self.header and units.get(work.unit.key) == work and checkpoint is not None
                    and checkpoint.key == work.unit.key and self.f.store.load(checkpoint.key) == checkpoint)
        def source_authority(header, work, source):
            """Authorize only the exact retained original generation and checkpoint."""
            ref = work.unit.artifact
            return (header == self.header and source == original.get(ref.generation)
                    and source.checkpoint.sha256 == ref.source_checkpoint_sha256)
        return phase.execute(run_id=self.header.run_id, header_sha256=self.header.sha256,
            consumer_instance_id="dd", expected=expected, sources=sources, parents=parents,
            current_deployment=lambda: self.configuration,
            verify_adapter=lambda header, old, new: header == self.header and old == new and new["id"] == "dd",
            verify_plan=lambda header, work, src: header == self.header and work == expected and src == sources,
            authorize_run=lambda header: header == self.header, authorize_source=source_authority,
            authorize_work=authorized, authorize_parent=lambda header, parent, work:
                header == self.header and parent.work.project_id == work.unit.key.project_id,
            freshness=lambda plan, checkpoint, selected: (
                units[checkpoint.key].plan == plan and selected.sha256 == checkpoint.current["generation"]["artifact_sha256"]),
            authorize_candidate=lambda plan, checkpoint, native, parser:
                units[checkpoint.key].plan == plan and units[checkpoint.key].test_type_id == parser
                and self.provider.accepted.get((checkpoint.key, checkpoint.current["attempt_id"]), {}).get("test_id") == native,
            verify_submission=self.provider.authenticate, integrity_verified=lambda: True, quiescent=lambda: True,
            contained=lambda outcome: False, independent=lambda previous, candidate: False)

    def selected(self):
        """Independently reselect exact current checkpoint digests, never rediscover work."""
        return tuple(replace(work, checkpoint_sha256=self.f.store.load(work.unit.key).sha256) for work in self.work)

    def test_interrupted_portfolio_retries_only_27_unfinished_projects(self):
        """73 full projects and one analyzer succeed before interruption; resume only remaining work."""
        self.assertEqual(len(self.sources), 100)
        self.assertEqual(len(self.work), 101)
        originals = {s.checkpoint.key: s.checkpoint for s in self.sources}
        with (patch("noctis_lorica.plugin_runner.invoke_plugin", side_effect=AssertionError("plugin invocation")) as plugin,
              patch("subprocess.Popen", side_effect=AssertionError("subprocess invocation")) as process):
            initial = self.phase(tuple(self.work))
            self.assertEqual(initial.status, "failure")
            self.assertTrue(initial.stopped)
            completed = {r.key: r.checkpoint for r in initial.streams if r.status == "complete"}
            self.assertEqual(len(completed), 74)
            self.assertEqual(len({key.project_id for key in completed} - {self.provider.fail_key.project_id}), 73)
            failed = self.f.store.load(self.provider.fail_key)
            self.assertEqual(failed.state, "indeterminate")
            self.assertEqual(len(self.provider.posts), 75)
            self.assertEqual(len(self.provider.tests), 74)
            blocked = self.phase(self.selected())
            self.assertEqual(blocked.status, "failure")
            self.assertTrue(blocked.stopped)
            self.assertEqual(len(self.provider.posts), 75)
            self.assertEqual(self.f.store.load(failed.key), failed)
            # A separate read-only recovery operation establishes conclusive
            # synthetic no-effect before any retry is permitted.
            work = next(w for w in self.work if w.unit.key == failed.key)
            recovery = ImportRecovery(self.bindings, RemoteOperation(self.f.identity, clock=lambda: _TIME,
                validate_plugin_settings=self.f.validate, timeout_seconds=0))
            reconciled = recovery.reconcile(work.plan, failed.key, expected_sha256=failed.sha256,
                authorize=lambda plan, cp, native, parser: plan == work.plan and cp == failed,
                quiescent=lambda plan, cp: plan == work.plan and cp == failed,
                test_id=None, test_type_id=None, verify_completion=lambda *_: False,
                verify_no_effect=self.provider.no_effect_verified).checkpoint
            self.assertEqual(reconciled.state, "failed")
            self.assertEqual(reconciled.current["reason"], "reconciled_no_effect")
            before = len(self.provider.posts)
            retry = self.phase(self.selected())
            self.assertEqual(retry.status, "success")
            self.assertFalse(retry.stopped)
            remaining = self.provider.posts[before:]
            self.assertEqual(len(remaining), 27)
            self.assertEqual({key for key, attempt in remaining}, {w.unit.key for w in self.work} - set(completed))
            self.assertEqual(len({key.project_id for key, attempt in remaining}), 27)
            self.assertEqual(len(self.provider.tests), 101)
            self.assertEqual(len(self.provider.histories), 101)
            self.assertTrue(all(len(rows) == 1 for rows in self.provider.histories.values()))
            for key, record in completed.items():
                self.assertEqual(self.f.store.load(key), record)
            final = self.f.store.load(failed.key)
            history = reconciled.document()["history"]
            self.assertEqual(final.document()["history"][:len(history)], history)
            self.assertNotEqual(final.current["attempt_id"], failed.current["attempt_id"])
            self.assertEqual(final.current["generation"], failed.current["generation"])
            self.assertEqual(final.state, "success")
            self.assertEqual({key: self.f.store.load(key) for key in originals}, originals)
            for source in self.sources:
                generation = source.manifest.identity
                path = self.f.identity.root / "reports" / generation.project_id / generation.run_id / generation.generation_id
                self.assertEqual((path / "manifest.json").read_bytes(), source.manifest.record)
                for name, data in self.report_bytes.items():
                    self.assertEqual((path / REPORT_NAME / "sarif" / (name + ".sarif")).read_bytes(), data)
            before = len(self.provider.posts)
            self.provider.reads.clear()
            repeated = self.phase(self.selected())
            self.assertEqual(repeated.status, "success")
            self.assertEqual(len(self.provider.posts), before)
            self.assertEqual(self.provider.reads, [])
            plugin.assert_not_called()
            process.assert_not_called()
        records = self.f.f.fixture.reader.read().records
        streams = [binding for record in records for binding in record.consumer_bindings if binding.kind == "stream"]
        self.assertEqual(len(streams), 101)
        self.assertEqual(len({binding.native_id for binding in streams}), 101)
        self.assertEqual(len(self.provider.products), 100)
        self.assertEqual(len(self.provider.contexts), 100)
