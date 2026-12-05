"""Exercise bounded portfolio integration with actual local managed checkpoints."""

import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Lock
from unittest.mock import Mock
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import ResolvedMegaLinter, parse_megalinter_settings
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkout import CheckoutError
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.exact_scan import ScanAttempt
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.project_eligibility import EligibilityDecision, EligibilityStatus
from noctis_lorica.report_staging import REPORT_NAME
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.scan_portfolio import PlannedScan, ScanPortfolioError, execute_scan_portfolio
from noctis_lorica.scan_workers import ScanJob
import test_checkpoint
import test_report_inventory


class ScanPortfolioTests(unittest.TestCase):
    """Compose genuine local storage and concurrent synthetic scanner attempts."""

    def setUp(self):
        """Prepare one original run, four separate projects and exact selections."""
        self.f = test_checkpoint.CheckpointStoreTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.identity = self.f.identity
        self.header = self.f.header
        self.store = self.f.store
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        settings = parse_megalinter_settings({
            "image": "example/scanner", "tag": "reviewed-tag", "config_path": "/etc/noctis/megalinter.yml"})
        self.baseline = ResolvedMegaLinter("scanner-one", "example-scanner", settings,
                                           Path(settings.config_path), 2, 60)
        self.plans = []
        self.fixtures = {}
        self.modes = {}
        self.calls = []
        self.active = self.maximum = 0
        self.lock = Lock()
        self.barrier = None
        for _ in range(4):
            project = str(uuid4())
            generation = new_generation_identity(self.header.deployment_id, self.header.run_id,
                                                 project, self.baseline.instance_id)
            (self.f.root / "reports" / project / self.header.run_id).mkdir(parents=True, mode=0o700)
            initialize_generation_order(self.identity, project, self.baseline.instance_id,
                                        authorize_empty=lambda _: True)
            fixture = test_report_inventory.ReportInventoryTests()
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
            self.fixtures[project] = fixture
            self.modes[project] = "success"
            self.plans.append(PlannedScan(ScanJob(generation, self.baseline), None, ("SEMGREP",)))
        self.projects = tuple(plan.job.generation.project_id for plan in self.plans)

    def key(self, project):
        """Derive the original exact project/scanner checkpoint key."""
        return CheckpointKey(self.header.deployment_id, self.header.run_id, "scan", "scan",
                             project_id=project, instance_id=self.baseline.instance_id)

    def execute(self, job, workspace):
        """Produce correlated fixture evidence after independently observed durable intent."""
        project = job.generation.project_id
        running = self.store.load(self.key(project))
        if running.state != "running" or running.current["generation"]["generation_id"] != job.generation.generation_id:
            raise AssertionError("missing durable running intent")
        with self.lock:
            self.calls.append(project)
            self.active += 1
            self.maximum = max(self.maximum, self.active)
        try:
            if self.barrier is not None and project in self.projects[:2]:
                self.barrier.wait(timeout=10)
            mode = self.modes[project]
            if mode == "checkout":
                raise CheckoutError("synthetic private checkout failure")
            fixture = self.fixtures[project]
            original = next(row for row in self.header.document()["plugins"]["snapshot"]["instances"]
                            if row["instance_id"] == self.baseline.instance_id)
            fixture.provenance["plugin"] = {field: original[field] for field in fixture.provenance["plugin"]}
            expected = ["SEMGREP", "OTHER"] if mode == "partial" else ["SEMGREP"]
            fixture.provenance["scope"]["expected_analyzers"] = expected
            fixture.request["instance_id"] = fixture.response["instance_id"] = self.baseline.instance_id
            fixture.request["parameters"].update(project_id=project,
                generation_id=job.generation.generation_id, source_workspace=str(workspace.source),
                output_root=str(workspace.output), expected_analyzers=expected)
            fixture.response["result"].update(project_id=project,
                generation_id=job.generation.generation_id, output_root=str(workspace.output))
            shutil.copytree(fixture.f.source, workspace.output / REPORT_NAME)
            if mode == "partial":
                fixture.response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
                fixture.response["result"]["execution"] = "failed"
                fixture.response["result"]["analyzers"].append({
                    "analyzer_id": "OTHER", "status": "failed", "reason": "execution_failed",
                    "findings_count": None, "sarif_supported": True})
            return ScanAttempt(job, workspace, EligibilityDecision(EligibilityStatus.ALLOWED, "allowed"),
                               json.dumps(fixture.request).encode(), json.dumps(fixture.response).encode())
        finally:
            with self.lock:
                self.active -= 1

    def options(self, job, workspace):
        """Bind trusted per-attempt collaborators without overriding selection."""
        return dict(timestamp=lambda: test_checkpoint.TIME, execute=self.execute,
                    provenance=lambda _: self.fixtures[job.generation.project_id].provenance,
                    contained=lambda: True, no_effect=lambda: True)

    def run_portfolio(self, **overrides):
        """Run the finite original plan through actual managed scan and worker boundaries."""
        args = dict(run_id=self.header.run_id, header_sha256=self.header.sha256,
                    workspace_root=self.workspace, baseline=self.baseline, workers=2,
                    expected_projects=self.projects, scans=tuple(self.plans),
                    verify_plan=lambda *_: True, authorize=lambda _: True,
                    integrity_verified=lambda: True, independent=lambda *_: True,
                    quiescent=lambda *_: True, attempt_options=self.options)
        args.update(overrides)
        return execute_scan_portfolio(self.identity, **args)

    def test_independent_partial_checkout_failure_and_success(self):
        """Drain bounded waves, preserve partial references and continue independent work."""
        self.barrier = Barrier(2)
        self.modes[self.projects[0]] = "partial"
        self.plans[0] = replace(self.plans[0], expected_analyzers=("SEMGREP", "OTHER"))
        self.modes[self.projects[2]] = "checkout"
        independent = Mock(return_value=True)
        result = self.run_portfolio(independent=independent)
        self.assertEqual(self.maximum, 2)
        self.assertCountEqual(self.calls, self.projects)
        self.assertFalse(result.stopped)
        self.assertIs(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertEqual([row.project_id for row in result.projects], list(self.projects))
        self.assertEqual([row.outcome for row in result.projects],
                         [ProcessingOutcome.LOCAL_PARTIAL, ProcessingOutcome.COMPLETE,
                          ProcessingOutcome.LOCAL_FAILURE, ProcessingOutcome.COMPLETE])
        for row in result.projects:
            actual = self.store.load(row.checkpoint_key)
            self.assertEqual(actual.sha256, row.checkpoint_sha256)
            self.assertTrue(row.workspace.directory.exists())
        partial = self.store.load(self.key(self.projects[0])).current["scan_evidence"]
        self.assertIsNotNone(partial["analyzers"][0]["artifact"])
        self.assertIsNone(partial["analyzers"][1]["findings_count"])
        self.assertEqual(self.store.load(self.key(self.projects[2])).current["scan_evidence"]["publication"],
                         "no_effect")
        self.assertTrue(independent.called)

    def test_unknown_writer_drains_inflight_and_stops_next_wave(self):
        """Keep completed independent in-flight evidence, explicitly leave remaining work missing."""
        self.barrier = Barrier(2)
        result = self.run_portfolio(quiescent=lambda job, _: job.generation.project_id != self.projects[0])
        self.assertTrue(result.stopped)
        self.assertCountEqual(self.calls, self.projects[:2])
        self.assertEqual(self.store.load(self.key(self.projects[0])).state, "running")
        self.assertEqual(self.store.load(self.key(self.projects[1])).state, "success")
        self.assertIs(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertTrue(all(unit.history is None for unit in result.aggregation.units[2:4]))

    def test_shared_integrity_failure_drains_and_stops_lookahead(self):
        """Stop a wave following a narrower limit even with a consumed lookahead job."""
        self.plans[1] = replace(self.plans[1], job=ScanJob(
            self.plans[1].job.generation, replace(self.baseline, workers=1)))

        def options(job, workspace):
            """Simulate a storage/containment failure without fake terminal evidence."""
            result = self.options(job, workspace)
            result["execute"] = lambda *_: (_ for _ in ()).throw(RuntimeError("uncertain storage"))
            return result

        result = self.run_portfolio(attempt_options=options)
        self.assertTrue(result.stopped)
        self.assertEqual(len(result.projects), 1)
        self.assertEqual(self.store.load(self.key(self.projects[0])).state, "running")
        self.assertTrue(all(unit.history is None for unit in result.aggregation.units[1:4]))

    def test_missing_required_plan_entry_is_failure(self):
        """Never derive expected coverage by counting completed jobs."""
        result = self.run_portfolio(scans=tuple(self.plans[:1]))
        self.assertFalse(result.stopped)
        self.assertIs(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertTrue(all(unit.history is None for unit in result.aggregation.units[1:4]))

    def test_invalid_plan_never_invokes(self):
        """Reject duplicate, cross-run and unverified selections before admission."""
        other = new_generation_identity(self.header.deployment_id, str(uuid4()),
                                        self.projects[0], self.baseline.instance_id)
        for overrides in (
                {"scans": (self.plans[0], self.plans[0])},
                {"scans": (replace(self.plans[0], job=ScanJob(other, self.baseline)),)},
                {"verify_plan": lambda *_: False},
                {"header_sha256": "0" * 64}):
            with self.subTest(overrides=overrides), self.assertRaises(ScanPortfolioError):
                self.run_portfolio(**overrides)
        self.assertEqual(self.calls, [])

    def test_confirmed_attempt_not_repeated(self):
        """Refuse reentry into terminal state without changing its original bytes."""
        first = self.run_portfolio(scans=(self.plans[0],), expected_projects=(self.projects[0],))
        self.assertIs(first.aggregation.status, OperationalStatus.SUCCESS)
        record = self.store.load(self.key(self.projects[0]))
        again = replace(self.plans[0], expected_checkpoint_sha256=record.sha256)
        result = self.run_portfolio(scans=(again,), expected_projects=(self.projects[0],))
        self.assertTrue(result.stopped)
        self.assertEqual(self.calls, [self.projects[0]])
        self.assertEqual(self.store.load(self.key(self.projects[0])), record)

    def test_independence_denial_is_not_completion(self):
        """Do not run later work whose independence cannot be established."""
        self.modes[self.projects[0]] = "checkout"
        result = self.run_portfolio(workers=1, independent=lambda *_: False)
        self.assertEqual(self.calls, [self.projects[0]])
        self.assertIs(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertFalse(result.stopped)
        self.assertTrue(all(row.outcome is ProcessingOutcome.AUTHORIZATION_DENIED
                            for row in result.projects[1:]))
