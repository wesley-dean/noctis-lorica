"""Exercise managed scan composition with real storage and synthetic process evidence."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.megalinter_configuration import ResolvedMegaLinter, parse_megalinter_settings
from noctis_lorica.checkpoint_store import CheckpointStore, IndeterminateCheckpointPublicationError
from noctis_lorica.checkout import CheckoutError
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.exact_scan import ScanAttempt
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.managed_scan import execute_managed_scan
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.project_eligibility import EligibilityDecision, EligibilityStatus
from noctis_lorica.report_staging import REPORT_NAME
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.scan_workers import ScanJob, allocate_workspace
import test_checkpoint
import test_report_inventory
import test_scan_evidence


class ManagedScanTests(unittest.TestCase):
    """Verify one durable attempt around a synthetic exact-revision process port."""

    def setUp(self):
        """Reuse protected original header, order ledger and pending checkpoint."""
        self.f = test_scan_evidence.ScanEvidenceTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.identity = self.f.f.identity
        self.store = self.f.store
        self.key = self.f.key
        self.header = self.f.f.header
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.fixture = test_report_inventory.ReportInventoryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.expected = ("SEMGREP",)
        self.mode = "success"
        self.quiescent = Mock(return_value=True)
        self.contained = Mock(return_value=True)
        self.no_effect = Mock(return_value=True)
        self.execute = Mock(side_effect=self.observe)
        self.preparation_seen = False
        self.generation = new_generation_identity(
            self.key.deployment_id, self.key.run_id, self.key.project_id, self.key.instance_id)
        settings = parse_megalinter_settings({
            "image": "example/scanner", "tag": "reviewed-tag", "config_path": "/etc/noctis/megalinter.yml"})
        self.job = ScanJob(self.generation, ResolvedMegaLinter(
            self.key.instance_id, "example-scanner", settings, Path(settings.config_path), 1, 60))

    def observe(self, job, workspace):
        """Return process-validated synthetic evidence only after durable running intent."""
        running = self.store.load(self.key)
        self.assertEqual(running.state, "running")
        self.assertEqual(running.current["reason"], "started")
        self.assertEqual(running.current["generation"]["generation_id"], job.generation.generation_id)
        self.assertEqual(len(self.f.reservations()), 1)
        if self.mode == "checkout":
            raise CheckoutError("private fixture failure")
        if self.mode == "denied":
            return ScanAttempt(job, workspace, EligibilityDecision(EligibilityStatus.DENIED, "authorization_denied"))
        fixture = self.fixture
        original = next(row for row in self.header.document()["plugins"]["snapshot"]["instances"]
                        if row["instance_id"] == self.key.instance_id)
        fixture.provenance["plugin"] = {field: original[field] for field in fixture.provenance["plugin"]}
        fixture.provenance["scope"]["expected_analyzers"] = list(self.expected)
        fixture.request["instance_id"] = fixture.response["instance_id"] = self.key.instance_id
        fixture.request["parameters"].update(
            project_id=self.key.project_id, generation_id=job.generation.generation_id,
            source_workspace=str(workspace.source), output_root=str(workspace.output),
            expected_analyzers=list(self.expected))
        fixture.response["result"].update(project_id=self.key.project_id,
            generation_id=job.generation.generation_id, output_root=str(workspace.output))
        if self.mode != "no_output":
            shutil.copytree(fixture.f.source, workspace.output / REPORT_NAME)
        allowed = EligibilityDecision(EligibilityStatus.ALLOWED, "allowed")
        raw = json.dumps(fixture.request).encode()
        if self.mode in ("timeout", "no_output"):
            return ScanAttempt(job, workspace, allowed, raw, None, InvocationTimeout("private timeout"))
        if self.mode == "partial":
            fixture.response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
            fixture.response["result"]["execution"] = "failed"
            fixture.response["result"]["analyzers"].append({
                "analyzer_id": "OTHER", "status": "failed", "reason": "execution_failed",
                "findings_count": None, "sarif_supported": True})
        else:
            fixture.response["result"]["analyzers"][0]["findings_count"] = 7
        return ScanAttempt(job, workspace, allowed, raw, json.dumps(fixture.response).encode())

    def attempt(self, **overrides):
        """Allocate a fresh workspace and execute against explicit checkpoint selection."""
        workspace = allocate_workspace(self.root)
        options = dict(header_sha256=self.header.sha256,
                       expected_checkpoint_sha256=self.f.pending.sha256,
                       expected_analyzers=self.expected, timestamp=lambda: test_checkpoint.TIME,
                       execute=self.execute, provenance=lambda attempt: self.fixture.provenance,
                       authorized=lambda: True, integrity_verified=lambda: True,
                       quiescent=self.quiescent, contained=self.contained, no_effect=self.no_effect)
        options.update(overrides)
        return execute_managed_scan(self.identity, self.job, workspace, **options)

    def observe_prepared(self, publisher, staged, **options):
        """Check durable anchor and exact stage identity before real rename."""
        record = self.store.load(self.key)
        self.assertEqual(record.current["reason"], "prepared")
        self.assertEqual(record.current["attempt_id"], staged.staging_id)
        self.assertEqual(record.current["scan_evidence"]["prepared_manifest_sha256"],
                         options["expected_sha256"])
        self.assertEqual(len(self.f.reservations()), 1)
        self.preparation_seen = True
        return self.actual_publish(publisher, staged, **options)

    def test_success_and_duplicate_invocation_rejected(self):
        """Preserve original positive findings and avoid repeating confirmed work."""
        self.actual_publish = GenerationPublisher.publish
        with patch.object(GenerationPublisher, "publish", autospec=True, side_effect=self.observe_prepared):
            result = self.attempt()
        self.assertTrue(self.preparation_seen)
        self.assertIs(result.decision.outcome, ProcessingOutcome.COMPLETE)
        self.assertEqual(result.checkpoint.state, "success")
        self.assertEqual(result.checkpoint.current["scan_evidence"]["analyzers"][0]["findings_count"], 7)
        self.assertTrue(result.workspace.directory.exists())
        again = self.attempt(expected_checkpoint_sha256=result.checkpoint.sha256)
        self.assertFalse(again.decision.independent_eligible)
        self.execute.assert_called_once()
        self.assertEqual(len(self.f.reservations()), 1)

    def test_partial_retains_independent_evidence(self):
        """Use the same prepared anchor in incomplete preservation."""
        self.mode = "partial"
        self.expected = ("SEMGREP", "OTHER")
        self.actual_publish = GenerationPublisher.publish
        with patch.object(GenerationPublisher, "publish", autospec=True, side_effect=self.observe_prepared):
            result = self.attempt()
        self.assertTrue(self.preparation_seen)
        self.assertIs(result.decision.outcome, ProcessingOutcome.LOCAL_PARTIAL)
        self.assertEqual(result.checkpoint.state, "failed")
        rows = result.checkpoint.current["scan_evidence"]["analyzers"]
        self.assertIsNotNone(rows[0]["artifact"])
        self.assertIsNone(rows[1]["findings_count"])
        self.assertIsNone(rows[1]["artifact"])

    def test_timeout_with_reports(self):
        """Keep unknown analyzer coverage and original output on actual invocation failure."""
        self.mode = "timeout"
        result = self.attempt()
        self.assertIs(result.decision.outcome, ProcessingOutcome.LOCAL_FAILURE)
        self.assertEqual(result.checkpoint.state, "failed")
        evidence = result.checkpoint.current["scan_evidence"]
        self.assertEqual(evidence["publication"], "published")
        self.assertIsNone(evidence["analyzers"][0]["findings_count"])
        self.assertTrue((result.workspace.output / REPORT_NAME).is_dir())

    def test_no_output_and_no_implicit_retry(self):
        """Resolve no publication only with independent proof; preserve failed history."""
        self.mode = "no_output"
        result = self.attempt()
        self.assertIs(result.decision.outcome, ProcessingOutcome.LOCAL_FAILURE)
        self.assertEqual(result.checkpoint.current["scan_evidence"]["publication"], "no_effect")
        self.assertFalse((self.f.parent / self.generation.generation_id).exists())
        again = self.attempt(expected_checkpoint_sha256=result.checkpoint.sha256)
        self.assertFalse(again.decision.independent_eligible)
        self.execute.assert_called_once()
        self.assertEqual(len(self.f.reservations()), 1)

    def test_checkout_failure(self):
        """Retain contained prelaunch failure without fabricating a report."""
        self.mode = "checkout"
        result = self.attempt()
        self.assertIs(result.decision.outcome, ProcessingOutcome.LOCAL_FAILURE)
        self.assertEqual(result.checkpoint.current["scan_evidence"]["publication"], "no_effect")
        self.assertTrue(result.workspace.directory.exists())

    def test_unverified_quiescence_stops(self):
        """Do not read or preserve report bytes while former writers may still exist."""
        self.quiescent.return_value = False
        with patch("noctis_lorica.managed_scan.stage_report_tree") as stage:
            result = self.attempt()
            stage.assert_not_called()
        self.assertIs(result.decision.outcome, ProcessingOutcome.UNKNOWN_INTEGRITY)
        self.assertEqual(self.store.load(self.key).state, "running")
        self.assertTrue((result.workspace.output / REPORT_NAME).is_dir())

    def test_indeterminate_publication_blocks_reentry(self):
        """An uncertain rename retains prepared identity and cannot trigger retry."""
        with patch("noctis_lorica.generation_publication._rename_noreplace",
                   side_effect=OSError("private fixture failure")) as rename:
            result = self.attempt()
            rename.assert_called_once()
        self.assertIs(result.decision.outcome, ProcessingOutcome.UNKNOWN_INTEGRITY)
        durable = self.store.load(self.key)
        self.assertEqual(durable.current["reason"], "prepared")
        self.assertIsNotNone(durable.current["scan_evidence"]["prepared_manifest_sha256"])
        again = self.attempt(expected_checkpoint_sha256=durable.sha256, retry_authorized=lambda: True)
        self.assertFalse(again.decision.independent_eligible)
        self.execute.assert_called_once()

    def test_uncertain_preparation_never_renames(self):
        """Do not publish when prepared checkpoint CAS is unverified."""
        actual = CheckpointStore.update

        def update(store, key, **options):
            """Inject uncertainty at the preparation boundary."""
            if options["event"]["reason"] == "prepared":
                raise IndeterminateCheckpointPublicationError("private fixture failure")
            return actual(store, key, **options)

        with patch.object(CheckpointStore, "update", autospec=True, side_effect=update), \
                patch("noctis_lorica.generation_publication._rename_noreplace") as rename:
            result = self.attempt()
            rename.assert_not_called()
        self.assertIs(result.decision.outcome, ProcessingOutcome.UNKNOWN_INTEGRITY)
        self.assertEqual(self.store.load(self.key).current["reason"], "started")

    def test_stale_checkpoint_and_header_never_invoke(self):
        """Reject stale independent selections before execution or order reservation."""
        for changes in ({"expected_checkpoint_sha256": "0" * 64}, {"header_sha256": "0" * 64}):
            with self.subTest(changes=changes):
                result = self.attempt(**changes)
                self.assertFalse(result.decision.independent_eligible)
        self.execute.assert_not_called()
        self.assertEqual(self.f.reservations(), [])
