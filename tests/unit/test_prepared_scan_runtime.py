"""Exercise the managed original prepared profile with protected local fixtures.

Actual checkout, protected original authority, checkpoints, report staging,
publication, terminal verification and historical read are exercised.
The scanner invocation and external issuer are explicitly synthetic.
Historical empirical reports are reused unchanged; no live scanner,
native database or supervisor qualification is claimed.
"""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.adapters.megalinter_scanner import (
    RawScanEvidence, REPORT_NAME, _write_evidence, prepare_scan,
)
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.exact_scan import _encode
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.intelligence_provenance import (
    IntelligenceProvenanceError, verify_manifest_intelligence,
)
from noctis_lorica.intelligence_selection import REFERENCE_IMAGE
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import build_manifest
from noctis_lorica.scan_runtime import ProtectedScanSupervisor, ScanRuntime
import test_intelligence_selection
import test_megalinter_coverage
import test_scan_runtime

TRIVY = "REPOSITORY_TRIVY"
CONTAINER = "c" * 64


class PreparedScanRuntimeTests(unittest.TestCase):
    """Exercise the new managed handoff against a fictional scanner operation."""

    def setUp(self):
        """Select actual protected original intent and independently retained bytes."""
        self.f = test_scan_runtime.ScanRuntimeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.f.f.settings["instances"][0]["accounts"] = self.f.f.f.settings["instances"][0]["accounts"][:1]
        self.f.install()
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        self.profile = test_intelligence_selection.trivy_selection(Path(temporary.name))
        row = self.profile["analyzers"][TRIVY]
        self.database = Path(row["root"]) / "db/trivy.db"
        self.database.parent.mkdir(mode=0o700)
        self.database.write_bytes(b"x")
        self.database.chmod(0o600)
        old = Path(row["record_path"])
        record = json.loads(old.read_bytes())
        record["inventory"][1]["sha256"] = _hash(b"x")
        data = _canonical(record)
        row["sha256"] = _hash(data)
        old.unlink()
        self.metadata = old.with_name(row["sha256"] + ".json")
        self.metadata.write_bytes(data)
        self.metadata.chmod(0o600)
        row["record_path"] = str(self.metadata)
        scanner = next(item for item in self.f.f.f.settings["instances"] if item["id"] == "scanner-one")
        scanner["configuration"].update(image=REFERENCE_IMAGE, prepared_intelligence=self.profile,
                                         execution_identity={"uid": 1000, "gid": 1000})
        self.f.header = self.f.f.m.header()
        original = self.f.f.m.execute(self.f.f.m.manager(self.f.header), self.f.header)
        self.f.select_original(original, expected_analyzers=[TRIVY])
        self.f.f.value["schema_version"] = 2
        self.f.f.value["selection"]["scan"]["prepared_intelligence"] = self.profile
        self.f.docker.write_text(self.f.docker.read_text().replace("example/scanner", REFERENCE_IMAGE),
                                 encoding="utf-8")
        self.f.f.build()
        self.mode = "success"
        self.requests = []
        self.original_reports = {}
        actual_reader = ProtectedScanSupervisor.__call__
        self.reader = self.f.observer
        self.f.observer = lambda query: actual_reader(self.reader, query)

        def observe(reader, query):
            """Read independent fixture records; legacy parent claims use its existing fixture."""
            if query["claim"].startswith("offline_"):
                return actual_reader(reader, query)
            return self.f.supervise(query)

        self.enterContext(patch.object(ProtectedScanSupervisor, "__call__", new=observe))
        self.enterContext(patch("noctis_lorica.prepared_intelligence._local_mount"))
        self.enterContext(patch("noctis_lorica.exact_scan.invoke_reference_scan", side_effect=self.invoke))

    def runtime(self):
        """Use the real managed runtime with its selected protected observation transport."""
        f = self.f.f
        return ScanRuntime(scope=f.scope, authority_path=f.authority,
            authority_sha256=_hash(f.authority.read_bytes()), evidence_directory=f.evidence,
            identity=f.identity, current_deployment=f.current, current_project=f.f.effective,
            validate_plugin_settings=f.f.validate_settings, environment=f.environment,
            supervision=self.reader, clock=lambda: f.now)

    def invoke(self, registry, context, request, *, job, workspace, **options):
        """Simulate one observed scanner result, never a production evidence issuer."""
        self.requests.append(request)
        f = self.f.f
        handoff = request["configuration"]["offline_handoff"]
        actual = f.store.load(self.f.key(job.generation.project_id))
        self.assertEqual((actual.state, actual.current["reason"]), ("running", "started"))
        self.assertEqual(handoff, {"schema_version": 1, "scope": asdict(f.scope),
            "authority_path": str(f.authority), "authority_sha256": _hash(f.authority.read_bytes()),
            "evidence_directory": str(f.evidence), "supervision_directory": str(self.reader.directory),
            "attempt_id": actual.current["attempt_id"]})
        plan = prepare_scan(request)
        test_megalinter_coverage._copy_reports("findings", plan.reports)
        self.original_reports = {path.relative_to(plan.reports): path.read_bytes()
                                 for path in plan.reports.rglob("*") if path.is_file()}
        shared = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
        if self.mode == "failure":
            return dict(shared, outcome="failure", result=None,
                        errors=[{"code": "operation_failed", "retryable": False}])
        coverage = classify_reports(plan.reports, [TRIVY])
        params = request["parameters"]
        result = {key: params[key] for key in
                  ("project_id", "generation_id", "revision", "output_root", "configuration_digest")}
        result.update(tool={"name": "MegaLinter", "version": coverage.version, "image_digest": "a" * 64},
                      execution="completed", analyzers=list(coverage.analyzers),
                      artifacts=list(coverage.artifacts))
        if self.mode == "missing_raw":
            return dict(shared, outcome="success", errors=[], result=result)
        mounts = [{"Type": "bind", "Source": str(path), "Destination": dest,
                   "RW": writable, "Propagation": "rprivate"} for path, dest, writable in (
            (workspace.source, "/tmp/lint", False),
            (Path(plan.policy.config_path), "/etc/noctis/central.yml", False),
            (plan.reports, "/tmp/noctis-reports", True),
            (workspace.directory / "prepared-intelligence/trivy", "/tmp/noctis-trivy-cache", True))]
        mounts_digest = _hash(_canonical(mounts))
        pins = {TRIVY: self.profile["analyzers"][TRIVY]["sha256"]}
        raw = _encode(request)
        observations = {}
        for claim in ("offline_prepare", "offline_launch", "offline_quiescent"):
            prepare = claim == "offline_prepare"
            query = {"authority_sha256": handoff["authority_sha256"], "scope": asdict(f.scope),
                     "supervisor_id": "supervisor", "claim": claim,
                     "generation": asdict(job.generation), "attempt_id": actual.current["attempt_id"],
                     "workspace": str(workspace.directory), "request_sha256": _hash(raw),
                     "execution_identity": {"uid": 1000, "gid": 1000},
                     "intelligence_selection_sha256": _hash(_canonical(self.profile)),
                     "container_id": None if prepare else CONTAINER,
                     "mounts_sha256": None if prepare else mounts_digest}
            proof = {"schema_version": 2, "query": query, "record_id": claim.replace("_", "-"),
                     "observed_at": "2026-12-05T21:00:00Z", "expires_at": "2026-12-05T21:04:00Z",
                     "established": True}
            f.write(self.reader.directory / (_hash(_canonical(query)) + ".json"), proof)
            observations[claim.removeprefix("offline_")] = proof
        evidence = dict(observations, selected_sha256=pins, request_sha256=_hash(raw),
            mounts_sha256=mounts_digest, mounts={"snapshot_sha256": pins,
                "mounts": sorted(({"destination": item["Destination"], "writable": item["RW"]}
                                  for item in mounts), key=lambda item: item["destination"])},
            final={"snapshot_sha256": pins, "originals_unchanged": True})
        _write_evidence(plan, request, RawScanEvidence("exited", 0, False, "confirmed",
            "noctis-scan-" + job.generation.generation_id, CONTAINER, "present", True),
            intelligence=evidence)
        return dict(shared, outcome="success", errors=[], result=result)

    def manifest(self, checkpoint):
        """Observe the exact published original manifest independently."""
        generation = checkpoint.current["generation"]
        manifest, digest, canonical = inspect_generation(
            self.f.f.identity, checkpoint.key.project_id, checkpoint.key.run_id,
            generation["generation_id"], expected_sha256=generation["manifest_sha256"],
            quiescent=lambda: True)
        self.assertTrue(canonical)
        self.assertEqual(digest, manifest.sha256)
        return manifest

    def test_managed_profile_publishes_exact_pins_and_historical_read(self):
        """The actual managed path binds original request, raw and terminal evidence."""
        result = self.runtime().execute()
        project = self.f.rows[0]["project_id"]
        checkpoint = self.f.checkpoint(project)
        self.assertEqual(checkpoint.state, "success")
        self.assertEqual(len(self.requests), 1)
        self.assertIs(result.portfolio.projects[0].outcome, ProcessingOutcome.COMPLETE)
        manifest = self.manifest(checkpoint)
        row, = manifest.document()["analyzers"]
        self.assertEqual(row["intelligence_sha256"], self.profile["analyzers"][TRIVY]["sha256"])
        self.assertEqual(row["analyzer_version"], "0.76.1")
        self.assertEqual(row["findings_count"], 3)
        self.metadata.unlink()
        self.database.unlink()
        verify_manifest_intelligence(self.f.header, manifest)
        altered = manifest.document()
        altered["analyzers"][0]["intelligence_sha256"] = "e" * 64
        with self.assertRaises(IntelligenceProvenanceError):
            verify_manifest_intelligence(self.f.header, build_manifest(altered))

    def test_missing_raw_cannot_establish_completion(self):
        """A success response without independently corroborated raw evidence is unresolved."""
        self.mode = "missing_raw"
        result = self.runtime().execute()
        checkpoint = self.f.checkpoint(self.f.rows[0]["project_id"])
        self.assertNotEqual(checkpoint.state, "success")
        self.assertIsNone(checkpoint.current["generation"]["manifest_sha256"])
        self.assertIs(result.portfolio.projects[0].outcome, ProcessingOutcome.UNKNOWN_INTEGRITY)

    def test_failed_response_preserves_original_selection_without_measured_version(self):
        """Safely preserved diagnostic reports retain exact pins but unknown coverage."""
        self.mode = "failure"
        result = self.runtime().execute()
        checkpoint = self.f.checkpoint(self.f.rows[0]["project_id"])
        self.assertEqual(checkpoint.state, "failed")
        self.assertIs(result.portfolio.projects[0].outcome, ProcessingOutcome.LOCAL_FAILURE)
        manifest = self.manifest(checkpoint)
        row, = manifest.document()["analyzers"]
        self.assertEqual(row["intelligence_sha256"], self.profile["analyzers"][TRIVY]["sha256"])
        self.assertIsNone(row["analyzer_version"])
        self.assertIsNone(row["findings_count"])
