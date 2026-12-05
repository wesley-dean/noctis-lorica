"""Exercise deterministic checkpoint retry selection with synthetic evidence."""

import copy
import json
import unittest
from dataclasses import replace

from noctis_lorica.checkpoint import CheckpointKey, abandoned_event, advance_checkpoint, new_checkpoint
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.retry_plan import (
    ArtifactReference, RetryDisposition, RetryPlanError, RetryUnit, SourceEvidence, plan_retry,
)
from noctis_lorica.run_header import new_run_id
from noctis_lorica.scan_evidence import published_evidence, unresolved_evidence
from noctis_lorica.scan_manifest import build_manifest
from test_checkpoint import DIGEST, TIME, finish, start
from test_scan_manifest import FIXTURE


class RetryPlanTests(unittest.TestCase):
    """Preserve confirmed work and independently expected incomplete units."""

    def setUp(self):
        """Select fictional original run and canonical manifest declaration."""
        self.run = new_run_id()
        self.example = json.loads(FIXTURE.read_bytes())

    def source(self, analyzers=("SEMGREP",)):
        """Build internally correlated synthetic source records, not live evidence."""
        project = new_run_id()
        document = copy.deepcopy(self.example)
        document.update(deployment_id="deployment", run_id=self.run,
                        project_id=project, generation_id=new_run_id())
        template = document["analyzers"][0]
        document["scope"]["expected_analyzers"] = list(analyzers)
        document["analyzers"] = [dict(template, analyzer_id=name) for name in analyzers]
        document["artifacts"] = [
            {"path": "sarif/" + name.lower() + ".sarif", "role": "individual_sarif", "analyzer_id": name}
            for name in analyzers]
        document["artifacts"].sort(key=lambda item: item["path"])
        document["inventory"] = [{"path": "sarif", "kind": "directory", "size": None, "sha256": None}]
        document["inventory"] += [
            {"path": item["path"], "kind": "file", "size": 100, "sha256": "1" * 64}
            for item in sorted(document["artifacts"], key=lambda item: item["path"])]
        manifest = build_manifest(document)
        key = CheckpointKey("deployment", self.run, "scan", "scan",
                            project_id=project, instance_id="scanner-one")
        pending = new_checkpoint(key, DIGEST, TIME, schema_version=2)
        generation = {"run_id": self.run, "generation_id": manifest.identity.generation_id,
                      "manifest_sha256": None, "artifact_path": None, "artifact_sha256": None}
        running = advance_checkpoint(pending, dict(start(pending, generation=generation),
                                                   scan_evidence=unresolved_evidence(list(analyzers))))
        prepared = advance_checkpoint(running, dict(
            running.current, reason="prepared",
            scan_evidence=unresolved_evidence(list(analyzers), prepared_manifest_sha256=manifest.sha256)))
        terminal = advance_checkpoint(prepared, finish(
            prepared, "success", "confirmed", generation=dict(generation, manifest_sha256=manifest.sha256),
            scan_evidence=published_evidence(manifest)))
        return SourceEvidence(terminal, manifest)

    def consumer(self, source, analyzer="SEMGREP", state="pending"):
        """Construct one exact destination unit and durable synthetic history."""
        manifest, scan = source.manifest, source.checkpoint
        row = next(item for item in scan.current["scan_evidence"]["analyzers"]
                   if item["analyzer_id"] == analyzer)
        artifact = ArtifactReference(manifest.identity, scan.header_sha256, scan.sha256, manifest.sha256,
                                     row["artifact"]["path"], row["artifact"]["sha256"])
        key = CheckpointKey("deployment", self.run, "consume", "consume_sarif",
                            project_id=manifest.identity.project_id, instance_id="dd",
                            scanner_instance_id="scanner-one", analyzer_id=analyzer)
        unit = RetryUnit(key, True, EligibilityStatus.ALLOWED, True, True, artifact)
        record = new_checkpoint(key, DIGEST, TIME)
        if state != "pending":
            record = advance_checkpoint(record, start(
                record, generation=artifact.event(), bindings={"project": "10", "context": "20", "stream": "30"}))
            if state == "indeterminate":
                record = advance_checkpoint(record, abandoned_event(record, TIME))
            elif state == "reconciled":
                record = advance_checkpoint(record, abandoned_event(record, TIME))
                record = advance_checkpoint(record, finish(record, "failed", "reconciled_no_effect"))
            elif state != "running":
                record = advance_checkpoint(record, finish(
                    record, state, "confirmed" if state == "success" else "definite_failure"))
        return unit, record

    def plan(self, units, records, sources=(), **changes):
        """Plan one exact selected phase with independent fictional guards."""
        options = dict(deployment_id="deployment", run_id=self.run, phase="consume", header_sha256=DIGEST,
                       expected=tuple(units), checkpoints=tuple(records), sources=tuple(sources),
                       plan_verified=True, integrity_verified=True)
        options.update(changes)
        return plan_retry(**options)

    def test_100_projects_73_confirmed(self):
        """Select precisely the 27 remaining imports, no successful scan or import."""
        sources = tuple(self.source() for _ in range(100))
        pairs = [self.consumer(source, state="success" if index < 73 else "failed" if index < 85
                               else "pending") for index, source in enumerate(sources)]
        units, records = zip(*pairs)
        plan = self.plan(units, records, sources)
        self.assertEqual(tuple(row.unit for row in plan.selected), units[73:])
        self.assertEqual(len(plan.blocked), 0)
        self.assertEqual(sum(row.disposition is RetryDisposition.COMPLETE for row in plan.decisions), 73)
        self.assertEqual(tuple(row.checkpoint for row in plan.decisions), records)

    def test_analyzer_units_and_unknown_remote_effects(self):
        """Select only the fourth analyzer; block running and indeterminate attempts."""
        names = ("SEMGREP", "CHECKOV", "GRYPE", "TRIVY")
        source = self.source(names)
        pairs = [self.consumer(source, name, "success" if index < 3 else "reconciled")
                 for index, name in enumerate(names)]
        units, records = zip(*pairs)
        result = self.plan(units, records, (source,))
        self.assertEqual(tuple(row.unit for row in result.selected), units[3:])
        for state in ("running", "indeterminate"):
            unit, record = self.consumer(source, names[3], state)
            result = self.plan((*units[:3], unit), (*records[:3], record), (source,))
            self.assertEqual(result.selected, ())
            self.assertEqual(result.blocked[0].reason, "reconciliation_required")

    def test_missing_denied_stale_and_wrong_artifact(self):
        """Retain missing work and never select without exact verified source."""
        source = self.source()
        unit, record = self.consumer(source, state="failed")
        for changes in ({"eligibility": EligibilityStatus.DENIED}, {"fresh": False}, {"independent": False},
                        {"artifact": replace(unit.artifact, artifact_sha256="0" * 64)},
                        {"artifact": replace(unit.artifact, source_checkpoint_sha256="0" * 64)}):
            candidate = replace(unit, **changes)
            plan = self.plan((candidate,), (record,), (source,))
            self.assertEqual(plan.selected, ())
            self.assertEqual(len(plan.blocked), 1)
        self.assertEqual(self.plan((unit,), (), (source,)).blocked[0].reason, "checkpoint_missing")
        self.assertEqual(self.plan((unit,), (record,)).blocked[0].reason,
                         "confirmed_original_source_unavailable")
        for flags in ({"plan_verified": False}, {"integrity_verified": False}):
            self.assertEqual(self.plan((unit,), (record,), (source,), **flags).selected, ())
        for units, records in (((unit, unit), (record,)), ((unit,), (record, record)), ((), (record,))):
            with self.assertRaises(RetryPlanError):
                self.plan(units, records, (source,))

    def test_scan_success_and_expected_skip(self):
        """Skip confirmed scan work, keep required exclusions blocked."""
        source = self.source()
        scan = source.checkpoint
        unit = RetryUnit(scan.key, True, EligibilityStatus.ALLOWED, True, True)
        pending = new_checkpoint(scan.key, DIGEST, TIME, schema_version=2)
        plan = self.plan((unit,), (scan,), phase="scan")
        self.assertEqual(plan.selected, ())
        self.assertIs(plan.decisions[0].disposition, RetryDisposition.COMPLETE)
        self.assertIs(self.plan((unit,), (pending,), phase="scan").selected[0].disposition,
                      RetryDisposition.PENDING)
        skipped = advance_checkpoint(pending, dict(pending.current, state="skipped", reason="not_required"))
        optional = replace(unit, required=False, eligibility=EligibilityStatus.EXCLUDED)
        self.assertIs(self.plan((optional,), (skipped,), phase="scan").decisions[0].disposition,
                      RetryDisposition.EXCLUDED)
        self.assertEqual(len(self.plan((unit,), (skipped,), phase="scan").blocked), 1)
