"""Exercise exact protected executable handoff and actual private staging.

Docker commands and independently published supervisor assertions are
fictional. Prepared bytes are inert and report fixtures are historical.
Only the local filesystem-type qualification is mocked; the descriptor
reads, protected evidence validation, copy and hash checks are real.
"""

import copy
import json
import os
import unittest
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from noctis_lorica.adapters import megalinter_intelligence as offline
from noctis_lorica.adapters.megalinter_scanner import (
    RAW_EVIDENCE_NAME, REPORT_NAME, ScannerExecutionError, execute_request,
)
from noctis_lorica.offline_scan_handoff import OfflineHandoffError, OfflineScanHandoff
from noctis_lorica.intelligence_provenance import (
    IntelligenceProvenanceError, verify_offline_execution,
)
from noctis_lorica.observation_protocol import parse_observation_response
from noctis_lorica.phase_authority import PhaseScope, _CLAIMS, _projection
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity
import test_megalinter_coverage
import test_megalinter_intelligence

CONTAINER = "c" * 64
PROJECT = "f5ca3918-ea18-43d3-b5ba-05031525f35a"
GENERATION = "b7f9303f-28e0-4c44-8fa4-a3e7d85238ca"
RUN = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ATTEMPT = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
START = "2026-12-07T11:00:00Z"
END = "2026-12-07T13:00:00Z"


@unittest.skipIf(not os.geteuid() or not os.getegid(), "non-root execution profile required")
class SupervisedScannerTests(unittest.TestCase):
    """Corroborate protected records and exact synthetic runtime observations."""

    def setUp(self):
        """Select independent fixture authority and protected attempt inputs."""
        self.f = test_megalinter_intelligence.OfflineIntelligenceTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        plan = self.f.plan
        self.root = self.f.root
        plan.storage_root.mkdir(mode=0o700)
        plan.reports.rmdir()
        self.control = self.root / "control"
        self.control.mkdir(mode=0o700)
        self.evidence = self.root / "issuer"
        self.supervision = self.root / "supervisor"
        self.records = self.root / "records"
        for directory in (self.evidence, self.supervision, self.records):
            directory.mkdir(mode=0o700)
        self.authority = self.root / "authority.json"
        rows = {}
        for analyzer, selection in zip(self.f.analyzers, self.f.selections, strict=True):
            record = self.records / (selection.sha256 + ".json")
            record.write_bytes(selection.record)
            record.chmod(0o600)
            rows[analyzer] = {"root": str(selection.root), "record_path": str(record),
                              "sha256": selection.sha256, "expected": json.loads(selection.expected)}
        self.profile = {"schema_version": 1, "minimum_free_bytes": 1, "analyzers": rows}
        identity = asdict(plan.policy.execution_identity)
        runtime = {"executable": str(plan.executable), "socket": str(plan.socket),
                   "config_directory": str(plan.config_directory)}
        image = {"repository_digest": plan.repository_digest, "local_image_id": plan.local_image_id,
                 "declared_version": plan.declared_version,
                 "configuration_sha256": _hash(self.f.yaml.read_bytes())}
        self.scope = PhaseScope("deployment", "dddddddd-dddd-4ddd-8ddd-dddddddddddd",
                                "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee", RUN, "scan", "a" * 64)
        self.generation = GenerationIdentity("deployment", RUN, PROJECT, "scanner-one", GENERATION)
        scan = {"scanner_instance_id": "scanner-one", "plugin_id": "megalinter",
                "workspace_root": str(plan.workspace_root), "workers": 1, "runtime": runtime,
                "execution_identity": identity, "prepared_intelligence": self.profile,
                "discovery_checkpoint_sha256": "a" * 64, "inventory_sha256": "b" * 64,
                "inventory_attempt_id": "ffffffff-ffff-4fff-8fff-ffffffffffff",
                "projects": [{"project_id": PROJECT, "disposition": "scan",
                              "generation_id": GENERATION, "image": image,
                              "expected_analyzers": list(self.f.analyzers)}]}
        self.authority_value = {"schema_version": 2, "scope": asdict(self.scope),
            "issued_at": START, "expires_at": END, "supervisor_id": "supervisor",
            "selection": {"configuration_sha256": "a" * 64, "plugin_identity_sha256": "b" * 64,
                          "control_directory": str(self.control), "nonsecret": {},
                          "forge_scopes": [], "discovery": None, "scan": scan}, "evidence": {}}
        self.request = {"contract_version": 1, "request_id": "fixture-request",
            "instance_id": "scanner-one", "operation": "scan",
            "configuration": {"policy": {"image": plan.policy.image, "digest": plan.repository_digest,
                              "config_path": str(self.f.yaml), "execution_identity": identity,
                              "prepared_intelligence": self.profile},
                "repository_digest": plan.repository_digest, "local_image_id": plan.local_image_id,
                "declared_version": plan.declared_version, "runtime": runtime,
                "storage_root": str(plan.storage_root), "workspace_root": str(plan.workspace_root),
                "excluded_roots": [], "timeout_seconds": 60,
                "offline_handoff": {"schema_version": 1, "scope": asdict(self.scope),
                    "authority_path": str(self.authority), "authority_sha256": "",
                    "evidence_directory": str(self.evidence), "supervision_directory": str(self.supervision),
                    "attempt_id": ATTEMPT}},
            "parameters": {"project_id": PROJECT, "generation_id": GENERATION,
                "revision": {"algorithm": "sha1", "oid": "d" * 40},
                "source_workspace": str(plan.source), "output_root": str(plan.output),
                "configuration_digest": image["configuration_sha256"],
                "expected_analyzers": list(self.f.analyzers)}}
        self.publish_authority()
        stage = plan.source.parent / "prepared-intelligence"
        self.mounts = [
            {"Type": "bind", "Source": str(path), "Destination": destination,
             "RW": writable, "Propagation": "rprivate"}
            for path, destination, writable in (
                (plan.source, "/tmp/lint", False),
                (self.f.yaml, "/etc/noctis/central.yml", False),
                (plan.reports, "/tmp/noctis-reports", True),
                (stage / "semgrep/rules", "/etc/noctis/semgrep-rules", False),
                (stage / "trivy", "/tmp/noctis-trivy-cache", True))]
        self.now = self.f.now
        self.commands = []
        self.runtime = Mock()
        self.runtime.command.side_effect = self.command
        self.cleanup_fails = False
        self.volume_projection = b"null"
        self.volume_inspect_fails = False
        self.user_mismatch = False
        self.mount_mismatch = False
        self.change_original = False
        self.expire_after_start = False
        self.withdraw_on_start = False
        self.control_report = "findings"
        self.publish_observations()

    @staticmethod
    def write(path, value):
        """Publish an independently selected synthetic protected record."""
        data = _canonical(value)
        path.write_bytes(data)
        path.chmod(0o600)
        return _hash(data)

    def publish_authority(self):
        """Build fictional issuer records from separately selected fixture facts."""
        value = self.authority_value
        for claim in _CLAIMS:
            basis = {"system_id": "fixture-system", "record_id": "fixture-record"}
            if claim == "protection":
                basis.update(supervisor_id="supervisor", ownership_control_id="ownership",
                    retention_control_id="retention", egress_control_id="egress",
                    deadline_control_id="deadline", installation_control_id="installation",
                    containment_policy_id="containment", former_writer_control_id="former-writer")
            if claim == "phase_policy":
                basis.update(supervisor_id="supervisor", initialization_audit_id="initialization",
                    source_authority_record_id="source-authority", inventory_authority_record_id="inventory",
                    resource_budget_record_id="budget", daemon_control_id="daemon",
                    intelligence_control_id="intelligence")
            proof = {"schema_version": 2, "scope": asdict(self.scope), "claim": claim,
                     "issuer": "fixture-issuer", "observed_at": START, "expires_at": END,
                     "basis": basis, "observation": _projection(value, claim)}
            pin = _hash(_canonical(proof))
            self.write(self.evidence / (pin + ".json"), proof)
            value["evidence"][claim] = {"issuer": "fixture-issuer", "sha256": pin}
        pin = self.write(self.authority, value)
        self.request["configuration"]["offline_handoff"]["authority_sha256"] = pin

    def query(self, claim):
        """Independently choose the full exact expected query for a fixture stage."""
        prepare = claim == "offline_prepare"
        return {"authority_sha256": self.request["configuration"]["offline_handoff"]["authority_sha256"],
                "scope": asdict(self.scope), "supervisor_id": "supervisor", "claim": claim,
                "generation": asdict(self.generation), "attempt_id": ATTEMPT,
                "workspace": str(self.f.attempt), "request_sha256": _hash(_canonical(self.request)),
                "execution_identity": asdict(self.f.plan.policy.execution_identity),
                "intelligence_selection_sha256": _hash(_canonical(self.profile)),
                "container_id": None if prepare else CONTAINER,
                "mounts_sha256": None if prepare else _hash(_canonical(self.mounts))}

    def publish_observations(self):
        """Publish synthetic exact records before invoking the executable boundary."""
        self.proofs = {}
        for claim in ("offline_prepare", "offline_launch", "offline_quiescent"):
            query = self.query(claim)
            path = self.supervision / (_hash(_canonical(query)) + ".json")
            proof = {"schema_version": 2, "query": query, "record_id": claim.replace("_", "-"),
                     "observed_at": "2026-12-07T11:59:00Z", "expires_at": "2026-12-07T12:04:00Z",
                     "established": True}
            self.write(path, proof)
            self.proofs[claim] = path

    def command(self, arguments, deadline):
        """Capture exact fake Docker commands; never communicate with a daemon."""
        self.commands.append(arguments)
        plan = self.f.plan
        if arguments[:2] == ("image", "inspect"):
            if arguments[3] == '{{if .Config}}{{json (index .Config "Volumes")}}{{else}}invalid{{end}}':
                if self.volume_inspect_fails:
                    raise ScannerExecutionError("fixture image inspection failed")
                return self.volume_projection
            return _canonical({"Id": plan.local_image_id, "RepoTags": [],
                "RepoDigests": [plan.policy.image + "@" + plan.repository_digest],
                "Version": plan.declared_version})
        if arguments[:2] == ("container", "create"):
            return CONTAINER.encode()
        if arguments[:2] == ("container", "inspect"):
            if arguments[3] == offline.CONTAINER_MOUNTS_FORMAT:
                mounts = copy.deepcopy(self.mounts)
                if self.mount_mismatch:
                    mounts[3]["RW"] = True
                return _canonical(mounts)
            user = plan.policy.execution_identity.docker_user
            return (plan.local_image_id + "\t" + ("1:1" if self.user_mismatch else user)).encode()
        if arguments[:2] == ("container", "start"):
            test_megalinter_coverage._copy_reports(self.control_report, plan.reports)
            if self.change_original:
                (self.f.rules / "rules/fixture.yml").write_bytes(b"changed")
            if self.expire_after_start:
                self.now = datetime(2026, 12, 7, 12, 5, tzinfo=timezone.utc)
            if self.withdraw_on_start:
                self.authority.unlink()
            return CONTAINER.encode()
        if arguments[:2] == ("container", "wait"):
            return b"0"
        if arguments[:2] == ("container", "rm"):
            if self.cleanup_fails:
                raise InvocationTimeout("fixture cleanup unavailable")
            return CONTAINER.encode()
        raise AssertionError("unexpected synthetic Docker command")

    def invoke(self):
        """Invoke the actual common wire handler using the synthetic runtime."""
        raw = _canonical(self.request)
        response, status = execute_request(raw, {}, runtime_factory=lambda *_: self.runtime,
                                           clock=lambda: self.now)
        return parse_observation_response(response, request=raw), status

    def raw(self):
        """Read the protected transient raw evidence outside the report mount."""
        return json.loads((self.f.output / RAW_EVIDENCE_NAME).read_bytes())

    def test_exact_supervised_execution_and_native_coverage(self):
        """Verify private staging, exact created-ID commands and actual classifier fixtures."""
        response, status = self.invoke()
        self.assertEqual((response["outcome"], status), ("success", 0))
        self.assertEqual([row["findings_count"] for row in response["result"]["analyzers"]], [0, 3])
        raw = self.raw()
        self.assertEqual(raw["schema_version"], 2)
        evidence = raw["offline_intelligence"]
        self.assertEqual(evidence["selected_sha256"],
                         {key: row["sha256"] for key, row in self.profile["analyzers"].items()})
        self.assertEqual(evidence["mounts"]["snapshot_sha256"], evidence["selected_sha256"])
        self.assertEqual(evidence["final"]["snapshot_sha256"], evidence["selected_sha256"])
        self.assertTrue(evidence["final"]["originals_unchanged"])
        self.assertEqual(evidence["mounts_sha256"], _hash(_canonical(self.mounts)))
        self.assertEqual(evidence["launch"]["query"]["container_id"], CONTAINER)
        self.assertIn(("container", "start", "--", CONTAINER), self.commands)
        self.assertIn(("container", "rm", "--force", "--volumes", "--", CONTAINER), self.commands)
        self.assertEqual((self.f.rules / "rules/fixture.yml").read_bytes(), b"fixture, not native rules")

    def test_empty_image_volumes_permit_supervised_execution(self):
        """An explicit empty volume declaration is equivalent to no declaration."""
        self.volume_projection = b"{}"
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("success", 0))

    def test_declared_image_volumes_prevent_create(self):
        """Never create a container with declared image volumes."""
        self.volume_projection = b'{"/unexpected":{}}'
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertFalse(any(args[:2] == ("container", "create") for args in self.commands))
        self.assertEqual(self.raw()["process"]["stage"], "inspect_image")

    def test_missing_image_config_prevents_create(self):
        """A missing or empty image configuration cannot imply no volumes."""
        self.volume_projection = b"invalid"
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertFalse(any(args[:2] == ("container", "create") for args in self.commands))

    def test_volume_inspection_failure_prevents_create(self):
        """A failed Docker inspection is not a successful null projection."""
        self.volume_inspect_fails = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertFalse(any(args[:2] == ("container", "create") for args in self.commands))

    def test_missing_preparation_does_not_invoke_daemon(self):
        """Missing current protection cannot even inspect the daemon."""
        self.proofs["offline_prepare"].unlink()
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertEqual(self.commands, [])
        self.assertIsNone(self.raw()["offline_intelligence"]["prepare"])

    def test_missing_launch_never_starts_and_cleans_exact_id(self):
        """Do not infer current launch authority from preparation or created metadata."""
        self.proofs["offline_launch"].unlink()
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertNotIn(("container", "start", "--", CONTAINER), self.commands)
        self.assertIn(("container", "rm", "--force", "--volumes", "--", CONTAINER), self.commands)

    def test_mismatched_mount_never_starts(self):
        """A writable rules mount cannot match the independent exact observation."""
        self.mount_mismatch = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertNotIn(("container", "start", "--", CONTAINER), self.commands)

    def test_mismatched_user_never_starts(self):
        """Reject a created image user that differs from independently selected identity."""
        self.user_mismatch = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertNotIn(("container", "start", "--", CONTAINER), self.commands)

    def test_missing_quiescence_cannot_observe_reports(self):
        """Confirmed Docker removal alone does not permit native evidence classification."""
        self.proofs["offline_quiescent"].unlink()
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        raw = self.raw()
        self.assertEqual(raw["process"]["cleanup"], "confirmed")
        self.assertEqual(raw["process"]["report_state"], "unobserved")
        self.assertIsNone(raw["offline_intelligence"]["final"])

    def test_uncertain_cleanup_cannot_observe_reports(self):
        """Uncertain exact-ID cleanup prohibits classification even with a fixture record."""
        self.cleanup_fails = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertEqual(self.raw()["process"]["cleanup"], "uncertain")
        self.assertIsNone(self.raw()["offline_intelligence"]["final"])

    def test_changed_original_cannot_complete(self):
        """An input changed by a competing writer invalidates final observations."""
        self.change_original = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertIsNone(self.raw()["offline_intelligence"]["final"])

    def test_expired_supervision_cannot_complete(self):
        """Expired current observations after execution cannot establish native coverage."""
        self.expire_after_start = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertIsNone(self.raw()["offline_intelligence"]["final"])

    def test_withdrawn_authority_cannot_complete(self):
        """Current authority withdrawal after start fails even if removal succeeds."""
        self.withdraw_on_start = True
        result, status = self.invoke()
        self.assertEqual((result["outcome"], status), ("failure", 1))
        self.assertIsNone(self.raw()["offline_intelligence"]["final"])

    def test_exact_request_and_issuer_revocation(self):
        """A changed wire request cannot use the original observation key."""
        handoff = OfflineScanHandoff(_canonical(self.request), clock=lambda: self.now)
        self.assertTrue(handoff.current())
        self.assertEqual(handoff.observe("offline_prepare")["query"], self.query("offline_prepare"))
        changed = copy.deepcopy(self.request)
        changed["request_id"] = "different-request"
        other = OfflineScanHandoff(_canonical(changed), clock=lambda: self.now)
        with self.assertRaises(OfflineHandoffError):
            other.observe("offline_prepare")
        pin = self.authority_value["evidence"]["phase_policy"]["sha256"]
        (self.evidence / (pin + ".json")).unlink()
        self.assertFalse(handoff.current())
        with self.assertRaises(OfflineHandoffError):
            handoff.observe("offline_prepare")

    def verify_publication(self, response):
        """Independently reobserve raw stage records and actual report coverage."""
        return verify_offline_execution(_canonical(self.profile), _canonical(self.request),
            _canonical(response), output=self.f.output, clock=lambda: self.now,
            protected=lambda: True)

    def test_parent_rechecks_actual_raw_evidence_and_native_reports(self):
        """The parent independently compares actual bytes and selected digest pins."""
        response, status = self.invoke()
        self.assertEqual((response["outcome"], status), ("success", 0))
        metadata = self.verify_publication(response)
        self.assertEqual(metadata, {
            analyzer: {"intelligence_sha256": self.profile["analyzers"][analyzer]["sha256"],
                       "analyzer_version": version}
            for analyzer, version in (("REPOSITORY_SEMGREP", "1.182.1"),
                                      ("REPOSITORY_TRIVY", "0.76.1"))})
        forged = copy.deepcopy(response)
        forged["result"]["analyzers"][1]["findings_count"] += 1
        with self.assertRaises(IntelligenceProvenanceError):
            self.verify_publication(forged)
        self.proofs["offline_launch"].unlink()
        with self.assertRaises(IntelligenceProvenanceError):
            self.verify_publication(response)

    def test_parent_accepts_historical_stage_expiry_not_current_quiescence_expiry(self):
        """Preparation/launch are historical records; quiescence remains current."""
        for claim in ("offline_prepare", "offline_launch"):
            path = self.proofs[claim]
            proof = json.loads(path.read_bytes())
            proof["expires_at"] = "2026-12-07T12:01:00Z"
            self.write(path, proof)
        response, status = self.invoke()
        self.assertEqual(status, 0)
        self.now = datetime(2026, 12, 7, 12, 2, tzinfo=timezone.utc)
        self.assertEqual(set(self.verify_publication(response)), set(self.f.analyzers))
        self.now = datetime(2026, 12, 7, 12, 4, tzinfo=timezone.utc)
        with self.assertRaises(IntelligenceProvenanceError):
            self.verify_publication(response)

    def test_parent_rejects_changed_original_after_child_observation(self):
        """Do not publish a successful response after trusted input divergence."""
        response, status = self.invoke()
        self.assertEqual(status, 0)
        (self.f.rules / "rules/fixture.yml").write_bytes(b"changed after child observation")
        with self.assertRaises(IntelligenceProvenanceError):
            self.verify_publication(response)

    def test_parent_failure_keeps_selected_pins_not_measured_versions(self):
        """Failure/null with independently protected output retains only selected intent."""
        self.proofs["offline_prepare"].unlink()
        response, status = self.invoke()
        self.assertEqual((response["outcome"], status), ("failure", 1))
        self.assertEqual(self.verify_publication(response),
            {name: {"intelligence_sha256": row["sha256"]}
             for name, row in self.profile["analyzers"].items()})
