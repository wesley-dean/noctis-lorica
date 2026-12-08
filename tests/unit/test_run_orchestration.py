"""Exercise complete-run application composition with protected offline phase fixtures."""

import copy
import unittest
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.consumer_phase import ConsumerPhaseResult, ConsumerResult
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.phase_authority import _context
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.run_orchestration import (
    ConsumerSelection, PhaseSelection, RunOrchestrationError, RunOrchestrator,
)
from test_checkpoint import TIME, finish, start
from test_defectdojo_client import settings
import test_scan_runtime


class RunOrchestrationTests(unittest.TestCase):
    """Execute actual discovery and scanning with a synthetic consumer application port.

    The fixture consumer records fictional semantic delivery outcomes through
    the real checkpoint store. Native consumer transport and receipt handling
    are separately exercised by test_consumer_runtime, not simulated as live
    qualification here.
    """

    def prepare(self, *, partial=False, deny_quiescence=False):
        """Install real synthetic source/scanner processes and independent issuer fixtures."""
        fixture = self.fixture = test_scan_runtime.ScanRuntimeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture.f
        self.f.f.settings["instances"][0]["accounts"] = self.f.f.settings["instances"][0]["accounts"][:1]
        fixture.install(multiple=partial, partial=partial)
        scanner = next(item for item in self.f.f.settings["instances"]
                       if item["id"] == "scanner-one")
        scanner["configuration"]["execution_identity"] = {"uid": 1000, "gid": 1000}
        self.f.value = self.f.discovery_selection()
        self.f.build()
        self.partial = partial
        if deny_quiescence:
            fixture.deny.add("quiescent")
        self.new_scope = self.f.scope
        self.discovery = self.phase_selection()
        self.events = []
        self.offers = ()
        self.lost = False

    def phase_selection(self):
        """Return the independent fixture's exact protected bytes."""
        return PhaseSelection(self.f.authority, _hash(self.f.authority.read_bytes()), self.f.evidence)

    def handoff(self, phase, evidence, offers):
        """Track admitted phase boundaries; fictional issuer controls local test state."""
        self.events.append(phase)
        if phase == "discovery":
            self.assertIsNone(evidence)
        elif phase != "summary":
            self.assertEqual(evidence.header.run_id, self.new_scope.run_id)
        return not self.lost

    def select_scan(self, scope, evidence):
        """Issue fixture scan authority only after actual durable discovery."""
        self.assertEqual(scope.run_id, self.new_scope.run_id)
        self.assertEqual(scope.header_sha256, evidence.header.sha256)
        self.fixture.header = evidence.header
        checkpoint, = evidence.checkpoints
        original = SimpleNamespace(attempt_id=evidence.inventory.attempt_id,
                                   inventory_sha256=evidence.inventory.sha256,
                                   checkpoint_sha256=checkpoint.sha256)
        self.fixture.select_original(original, multiple=self.partial, partial_scan=self.partial,
            expected_analyzers=["REPOSITORY_TRIVY", "REPOSITORY_SEMGREP"] if self.partial else ["REPOSITORY_TRIVY"])
        self.assertEqual(scope, self.f.scope)
        self.f.build()
        return self.phase_selection()

    def select_consumer(self, scope, offers, evidence):
        """Write a structurally valid exact protected plan for synthetic delivery."""
        self.offers = offers
        self.assertEqual(scope.header_sha256, evidence.header.sha256)
        self.assertTrue(offers)
        candidates = {row["project_id"]: row for row in evidence.inventory.document()["eligible"]}
        installed = next(row for row in evidence.header.document()["plugins"]["snapshot"]["instances"]
                         if row["instance_id"] == "dd")
        proof = "c" * 64
        projects, streams = {}, []
        for item in offers:
            key, ref = item.key, item.artifact
            candidate = candidates[key.project_id]
            access = candidate["access"][0]
            row = projects.setdefault(key.project_id, {
                "project_id": key.project_id,
                "source_context": asdict(_context(scope.deployment_id, access, access["request_id"])),
                "observation": candidate["observation"], "product_type_id": 2,
                "product_id": None, "engagement_id": None,
                "target_start": "2026-12-05", "target_end": "2027-01-05", "inventory": [],
                "evidence": dict.fromkeys(("current_source", "native_parent_scope", "stream_inventory"), proof),
                "initialize": {"product": proof, "engagement": proof}})
            row["inventory"].append({"scanner_instance_id": key.scanner_instance_id, "analyzer_id": key.analyzer_id})
            streams.append({"project_id": key.project_id, "scanner_instance_id": key.scanner_instance_id,
                "analyzer_id": key.analyzer_id, "required": True, "checkpoint_sha256": None,
                "artifact": dict(ref.event(), source_header_sha256=ref.source_header_sha256,
                                 source_checkpoint_sha256=ref.source_checkpoint_sha256),
                "test_type_id": 395, "native_test_id": None,
                "evidence": dict.fromkeys(("stream_authority", "freshness"), proof),
                "initialize": {"checkpoint": proof, "ordering": proof}})
        self.plan = {"schema_version": 1, "scope": asdict(scope), "consumer": {
                "plugin_id": installed["plugin_id"], "implementation": "defectdojo",
                "observed_version": "3.5.400", "manifest_sha256": installed["manifest_sha256"],
                "executable_sha256": installed["executable_sha256"], "credential_id": "consumer-reference",
                "environment_name": "NOCTIS_SECRET_DD", "settings": parse_defectdojo_settings(settings())},
            "current_deployment_sha256": _hash(_canonical(self.f.current())),
            "evidence": dict.fromkeys(("operation_authority", "expected_coverage", "installation",
                "provider_qualification", "protection", "containment_policy"), proof),
            "projects": list(projects.values()), "streams": streams}
        path = self.f.root / "consumer-plan.json"
        digest = self.f.write(path, self.plan)
        return ConsumerSelection(path, digest, self.phase_selection())

    def deliver(self, plan, **options):
        """Synthetic consumer port: record only selected, verified individual artifacts."""
        self.events.append("delivery")
        self.assertEqual(plan.document(), self.plan)
        self.assertEqual(options["expected_scope"].run_id, self.new_scope.run_id)
        results = []
        for index, offer in enumerate(self.offers):
            key, ref = offer.key, offer.artifact
            prior = self.f.store.create(key, header_sha256=ref.source_header_sha256, timestamp=TIME)
            running = self.f.store.update(key, expected_sha256=prior.sha256,
                event=start(prior, generation=ref.event(),
                            bindings={"project": str(index + 10), "context": str(index + 20),
                                      "stream": str(index + 30)}))
            terminal = self.f.store.update(key, expected_sha256=running.sha256,
                event=finish(running, "success", "confirmed"))
            results.append(ConsumerResult(key, terminal, "complete", "fixture"))
        return SimpleNamespace(execute=lambda: ConsumerPhaseResult("success", tuple(results), False))

    def orchestrator(self, **changes):
        """Compose the actual application with independently selected synthetic controls."""
        options = dict(scope=self.new_scope, discovery=self.discovery, scanner_instance_id="scanner-one",
            consumer_instance_id="dd", identity=self.f.identity, current_deployment=self.f.current,
            current_project=self.f.f.effective, base_directory=Path("/etc/noctis"),
            validate_plugin_settings=self.f.f.validate_settings, environment=self.f.environment,
            supervision=self.fixture.supervise, select_scan=self.select_scan, select_consumer=self.select_consumer,
            authorize_run=lambda header: header.run_id == self.new_scope.run_id,
            authorize_inventory=lambda header, attempt: header.run_id == self.new_scope.run_id,
            authorize_generation=lambda header, generation: header.run_id == generation.run_id == self.new_scope.run_id,
            integrity_verified=lambda: not self.lost, quiescent=lambda: not self.lost,
            authorize_handoff=self.handoff, verify_plan=lambda *_: True, clock=lambda: self.f.now)
        options.update(changes)
        return RunOrchestrator(**options)

    def test_complete_run_once(self):
        """Observe unique original run, actual phase order, durable delivery and success."""
        self.prepare()
        runtime = self.orchestrator()
        with patch("noctis_lorica.run_orchestration.ConsumerRuntime", side_effect=self.deliver) as consumer:
            result = runtime.execute()
            self.assertEqual(result.status, OperationalStatus.SUCCESS)
            self.assertEqual((result.discovery_status, result.scan_status, result.consumer_status),
                             ("success", "success", "success"))
            self.assertEqual(result.run_id, self.new_scope.run_id)
            self.assertEqual(result.summary.document()["status"], "success")
            self.assertEqual(result.summary.document()["checkpoint_counts"]["success"], 3)
            self.assertEqual(self.events, ["discovery", "scan", "scan", "consume", "consume", "delivery", "summary"])
            self.assertEqual(len(self.offers), 1)
            with self.assertRaises(RunOrchestrationError):
                runtime.execute()
            consumer.assert_called_once()
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"] * 2)

    def test_partial_scan_delivers_only_independent_success(self):
        """Retain failed original scan and deliver only the other successful source."""
        self.prepare(partial=True)
        with patch("noctis_lorica.run_orchestration.ConsumerRuntime", side_effect=self.deliver):
            result = self.orchestrator().execute()
        self.assertEqual(result.status, OperationalStatus.FAILURE)
        self.assertEqual((result.discovery_status, result.scan_status, result.consumer_status),
                         ("success", "failure", "success"))
        self.assertFalse(result.stopped)
        self.assertEqual(len(self.offers), 2)
        self.assertEqual(len({item.key.project_id for item in self.offers}), 1)
        summary = result.summary.document()
        self.assertEqual(summary["scan_checkpoint_counts"]["failed"], 1)
        self.assertEqual(summary["delivery_checkpoint_counts"]["success"], 2)

    def test_unresolved_scan_stops_consumption(self):
        """Missing former-writer protection prevents further delivery admission."""
        self.prepare(deny_quiescence=True)
        with patch("noctis_lorica.run_orchestration.ConsumerRuntime") as consumer:
            result = self.orchestrator().execute()
            consumer.assert_not_called()
        self.assertEqual(result.status, OperationalStatus.FAILURE)
        self.assertTrue(result.stopped)
        self.assertEqual(result.consumer_status, "not_started")

    def test_shared_protection_loss_stops_before_scan(self):
        """Never invoke a phase after current shared protection is lost."""
        self.prepare()
        def select(scope, evidence):
            """Withdraw protection at the exact handoff."""
            self.lost = True
            return self.discovery
        with (patch("noctis_lorica.run_orchestration.ScanRuntime") as scan,
              patch("noctis_lorica.run_orchestration.ConsumerRuntime") as consumer):
            result = self.orchestrator(select_scan=select).execute()
            scan.assert_not_called()
            consumer.assert_not_called()
        self.assertEqual(result.status, OperationalStatus.FAILURE)
        self.assertTrue(result.stopped)
        self.assertIsNone(result.summary)

    def test_omitted_offer_rejected_before_consumer(self):
        """Do not allow an independently selected subset to erase required coverage."""
        self.prepare()
        def omit(scope, offers, evidence):
            """Create a structurally valid empty but incomplete consumer plan."""
            selection = self.select_consumer(scope, offers, evidence)
            value = copy.deepcopy(self.plan)
            value.update(projects=[], streams=[])
            return ConsumerSelection(selection.plan_path, self.f.write(selection.plan_path, value),
                                     selection.authority)
        with patch("noctis_lorica.run_orchestration.ConsumerRuntime") as consumer:
            result = self.orchestrator(select_consumer=omit).execute()
            consumer.assert_not_called()
        self.assertEqual(result.status, OperationalStatus.FAILURE)
        self.assertTrue(result.stopped)
        self.assertEqual(result.consumer_status, "not_started")
        self.assertFalse(result.summary.document()["plan_verified"])
