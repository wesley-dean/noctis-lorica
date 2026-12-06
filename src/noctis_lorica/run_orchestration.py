"""Compose a new independently authorized run without external job orchestration."""

from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.consumer_authority import ConsumerAuthorityPlan, ConsumerScope
from noctis_lorica.consumer_evidence import _now
from noctis_lorica.consumer_phase import ConsumerPhaseResult
from noctis_lorica.consumer_runtime import ConsumerRuntime
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.discovery_runtime import DiscoveryRuntime
from noctis_lorica.errors import ApplicationError
from noctis_lorica.managed_discovery import DiscoveryResult
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.project_registry import _identifier
from noctis_lorica.resume_evidence import verify_resume_evidence
from noctis_lorica.retry_plan import ArtifactReference
from noctis_lorica.run_summary import RunSummary, SummaryExpectation, inspect_run_summary
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.scan_runtime import ScanRuntime, ScanRuntimeResult


class RunOrchestrationError(ApplicationError):
    """Indicate invalid complete-run composition or unavailable handoff evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class PhaseSelection:
    """Select independently retained authority bytes and issuer directory."""

    authority_path: Path
    authority_sha256: str
    evidence_directory: Path


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerSelection:
    """Select independently retained named-consumer plan and authority."""

    plan_path: Path
    plan_sha256: str
    authority: PhaseSelection


@dataclass(frozen=True, slots=True, repr=False)
class DeliveryOffer:
    """Describe one verified successful same-run individual artifact, not a grant."""

    key: CheckpointKey
    artifact: ArtifactReference


@dataclass(frozen=True, slots=True, repr=False)
class RunResult:
    """Keep observed phase outcomes and optional final historical summary."""

    run_id: str
    header_sha256: str | None
    status: OperationalStatus
    discovery_status: str
    scan_status: str
    consumer_status: str
    stopped: bool
    summary: RunSummary | None


class RunOrchestrator:
    """Sequence concrete existing runtimes once under separate independent authority.

    The trusted caller supplies independently selected new-run identity,
    phase selectors, read protection and exact handoff containment checks.
    Selectors run outside application locks and must be bounded; they do
    not obtain authority from the offered evidence alone. The runtime
    does not manufacture grants, poll an issuer, or recover prior work.
    """

    def __init__(self, *, scope: PhaseScope, discovery: PhaseSelection,
                 scanner_instance_id: str, consumer_instance_id: str,
                 identity, current_deployment, current_project, base_directory,
                 validate_plugin_settings, environment, supervision,
                 select_scan, select_consumer, authorize_run, authorize_inventory,
                 authorize_generation, integrity_verified, quiescent,
                 authorize_handoff, verify_plan, clock=_now, known_credentials=()):
        """Retain independent selectors and collaborators without performing work.

        :param scope: Preselected new discovery run; existing headers are rejected.
        :param discovery: Independent protected new-run authority selection.
        :param scanner_instance_id: Exact selected scanner identity.
        :param consumer_instance_id: Exact selected named DefectDojo consumer.
        :param identity: Independently observed protected storage identity.
        :param current_deployment: Trusted current resolved deployment loader.
        :param current_project: Trusted current UUID settings resolver.
        :param base_directory: Actual original configuration loader directory.
        :param validate_plugin_settings: Trusted integration schema validator.
        :param environment: Explicit live keyed credential mapping.
        :param supervision: Independent current scan supervisor observation port.
        :param select_scan: Bounded independent selector receiving scope and original evidence.
        :param select_consumer: Bounded independent selector receiving scope, offers and evidence.
        :param authorize_run: Independent current original header read authority.
        :param authorize_inventory: Independent exact inventory read authority.
        :param authorize_generation: Independent exact generation read authority.
        :param integrity_verified: Current shared integrity observation.
        :param quiescent: Independent current writer/retention protection for reads.
        :param authorize_handoff: Independent containment and dependency verification
            receiving next phase name, original evidence and exact offered artifacts.
        :param verify_plan: Independent complete expected summary coverage verifier.
        :param clock: Trusted aware UTC clock.
        :param known_credentials: Already-known disclosure values.
        """
        if (type(scope) is not PhaseScope or scope.phase != "discovery"
                or scope.header_sha256 is not None or type(discovery) is not PhaseSelection
                or (scope.deployment_id, scope.storage_id) != (identity.deployment_id, identity.storage_id)
                or not all(callable(fn) for fn in (select_scan, select_consumer, authorize_run,
                    authorize_inventory, authorize_generation, integrity_verified, quiescent,
                    authorize_handoff, verify_plan, supervision))):
            raise RunOrchestrationError("invalid complete-run selection")
        _identifier(scanner_instance_id)
        _identifier(consumer_instance_id)
        self._scope, self._discovery, self._identity = scope, discovery, identity
        self._scanner, self._consumer = scanner_instance_id, consumer_instance_id
        self._common = dict(identity=identity, current_deployment=current_deployment,
                            validate_plugin_settings=validate_plugin_settings, environment=environment,
                            clock=clock, known_credentials=known_credentials)
        self._project, self._base, self._supervision = current_project, base_directory, supervision
        self._select_scan, self._select_consumer = select_scan, select_consumer
        self._integrity, self._quiescent = integrity_verified, quiescent
        self._handoff, self._verify_plan = authorize_handoff, verify_plan
        self._reads = dict(authorize_run=authorize_run, authorize_inventory=authorize_inventory,
                           authorize_generation=authorize_generation, integrity_verified=self._protected,
                           quiescent=self._protected, validate_plugin_settings=validate_plugin_settings,
                           known_credentials=known_credentials, historical_headers={}, inventory_attempt_id=None)
        self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
        self._known = known_credentials
        self._used, self._lost = False, False

    def _protected(self):
        """Latch lost shared read protection for this invocation."""
        if not self._lost:
            try:
                self._lost = self._integrity() is not True or self._quiescent() is not True
            except Exception:
                self._lost = True
        return not self._lost

    def _require(self, phase, evidence=None, offers=()):
        """Require current independent handoff admission before the next phase."""
        if not self._protected() or self._handoff(phase, evidence, offers) is not True:
            raise RunOrchestrationError("independent run handoff denied")

    def _key(self, phase, project=None, analyzer=None):
        """Derive exact selected operation identity from the original run."""
        deployment, run = self._scope.deployment_id, self._scope.run_id
        if phase == "discovery":
            return CheckpointKey(deployment, run, phase, "phase")
        if phase == "scan":
            return CheckpointKey(deployment, run, phase, "scan",
                                 project_id=project, instance_id=self._scanner)
        return CheckpointKey(deployment, run, phase, "consume_sarif", project_id=project,
                             instance_id=self._consumer, scanner_instance_id=self._scanner,
                             analyzer_id=analyzer)

    def _phase_options(self, selection):
        """Require an explicit selection, never substitute an earlier phase grant."""
        if type(selection) is not PhaseSelection:
            raise RunOrchestrationError("independent phase selection missing")
        return dict(authority_path=selection.authority_path, authority_sha256=selection.authority_sha256,
                    evidence_directory=selection.evidence_directory, **self._common)

    def _observe(self, header_sha256, discovery):
        """Reverify actual original records and correlate exact discovery references."""
        evidence = verify_resume_evidence(self._identity, self._scope.run_id,
                    header_sha256=header_sha256, expected_keys=(), **self._reads)
        records = {item.key: item for item in evidence.checkpoints}
        checkpoint = records[self._key("discovery")]
        if (checkpoint.sha256 != discovery.checkpoint_sha256
                or checkpoint.current["attempt_id"] != discovery.attempt_id
                or checkpoint.current["discovery_evidence"]["disposition"] != discovery.disposition
                or (None if evidence.inventory is None else evidence.inventory.sha256)
                != discovery.inventory_sha256):
            raise RunOrchestrationError("original discovery handoff differs")
        if tuple(evidence.header.document()["phases"]) != ("discovery", "scan", "consume"):
            raise RunOrchestrationError("complete original phase selection required")
        return evidence

    def _offers(self, scan, evidence):
        """Correlate complete original candidate scope and successful source artifacts."""
        if (type(scan) is not ScanRuntimeResult or scan.plan.discovery != scan.discovery
                or scan.plan.scanner_instance_id != self._scanner or evidence.inventory is None
                or [item.document() for item in scan.plan.candidates] != evidence.inventory.document()["eligible"]):
            raise RunOrchestrationError("original scan plan differs")
        records = {item.key: item for item in evidence.checkpoints}
        candidates = {item.document()["project_id"]: item for item in scan.plan.candidates}
        projects = {item.project_id: item for item in scan.portfolio.projects}
        if len(projects) != len(scan.portfolio.projects) or set(projects) - set(candidates):
            raise RunOrchestrationError("unexpected scan result")
        if any(key.phase == "consume" or key.phase == "scan" and
               (key.project_id not in candidates or key != self._key("scan", key.project_id))
               for key in records):
            raise RunOrchestrationError("unexpected original checkpoint")
        offers = []
        expectations = []
        manifests = {item.identity: item for item in evidence.manifests}
        for project, candidate in candidates.items():
            key = self._key("scan", project)
            required = candidate.status is not EligibilityStatus.EXCLUDED
            expectations.append(SummaryExpectation(key, required, None if required else "policy_excluded"))
            result, checkpoint = projects.get(project), records.get(key)
            if result is not None and result.checkpoint_sha256 is not None and (
                    checkpoint is None or checkpoint.sha256 != result.checkpoint_sha256
                    or result.checkpoint_key != key):
                raise RunOrchestrationError("scan checkpoint changed")
            if checkpoint is None or checkpoint.state != "success":
                if result is not None and result.outcome is ProcessingOutcome.COMPLETE:
                    raise RunOrchestrationError("unconfirmed successful scan")
                continue
            if (candidate.status is not EligibilityStatus.ALLOWED or result is None
                    or result.outcome is not ProcessingOutcome.COMPLETE
                    or result.checkpoint_sha256 != checkpoint.sha256
                    or result.generation_id != checkpoint.current["generation"]["generation_id"]):
                raise RunOrchestrationError("unexpected successful scan")
            generation = GenerationIdentity(key.deployment_id, key.run_id, project,
                                            self._scanner, result.generation_id)
            manifest = manifests[generation]
            if manifest.sha256 != checkpoint.current["generation"]["manifest_sha256"]:
                raise RunOrchestrationError("successful source manifest differs")
            for row in checkpoint.current["scan_evidence"]["analyzers"]:
                artifact = row["artifact"]
                if row["status"] != "complete" or artifact is None:
                    continue
                reference = ArtifactReference(generation, evidence.header.sha256, checkpoint.sha256,
                                              manifest.sha256, artifact["path"], artifact["sha256"])
                offers.append(DeliveryOffer(self._key("consume", project, row["analyzer_id"]), reference))
        return tuple(offers), tuple(expectations)

    def _consumer_plan(self, selection, scope, offers):
        """Require the independently selected plan to cover exactly the offered artifacts."""
        if type(selection) is not ConsumerSelection:
            raise RunOrchestrationError("independent consumer selection missing")
        plan = ConsumerAuthorityPlan.load(selection.plan_path, expected_sha256=selection.plan_sha256,
                                         expected_scope=scope, known_credentials=self._known)
        expected = {item.key: item.artifact for item in offers}
        selected = {}
        for row in plan.document()["streams"]:
            key = self._key("consume", row["project_id"], row["analyzer_id"])
            ref = expected.get(key)
            if (key in selected or row["scanner_instance_id"] != self._scanner or ref is None
                    or row["artifact"] != dict(ref.event(), source_header_sha256=ref.source_header_sha256,
                                              source_checkpoint_sha256=ref.source_checkpoint_sha256)
                    or row["checkpoint_sha256"] is not None):
                raise RunOrchestrationError("consumer selection differs from new-run offers")
            selected[key] = row["required"]
        if set(selected) != set(expected):
            raise RunOrchestrationError("consumer coverage differs from offered artifacts")
        return plan, selected

    def execute(self):
        """Run discovery, original scan and named delivery in order, at most once.

        :returns: Fixed phase states, nonzero-equivalent failure status on
            incomplete work, and a verified historical summary when available.
        :raises RunOrchestrationError: Reuse of this invocation.
        """
        if self._used:
            raise RunOrchestrationError("complete run already invoked")
        self._used = True
        header_sha256, discovery, summary = None, None, None
        states = ["not_started", "not_started", "not_started"]
        expected = [SummaryExpectation(self._key("discovery"), True)]
        stopped, full_plan = False, False
        try:
            self._require("discovery")
            states[0] = "failure"
            discovery = DiscoveryRuntime(scope=self._scope, base_directory=self._base,
                current_project=self._project, **self._phase_options(self._discovery)).execute()
            if type(discovery) is not DiscoveryResult or not self._protected():
                raise RunOrchestrationError("discovery outcome unavailable")
            checkpoint = self._store.load(self._key("discovery"), known_credentials=self._known)
            header_sha256 = checkpoint.header_sha256
            evidence = self._observe(header_sha256, discovery)
            states[0] = "success" if discovery.disposition == "complete" else "failure"
            if evidence.inventory is None:
                raise RunOrchestrationError("original inventory unavailable")
            expected.extend(SummaryExpectation(self._key("scan", item["project_id"]), True)
                            for item in evidence.inventory.document()["eligible"])
            if any(item.key != self._key("discovery") for item in evidence.checkpoints):
                raise RunOrchestrationError("new run already contains downstream work")
            self._require("scan", evidence)
            scope = PhaseScope(self._scope.deployment_id, self._scope.storage_id, self._scope.registry_id,
                               self._scope.run_id, "scan", header_sha256)
            selection = self._select_scan(scope, evidence)
            if self._observe(header_sha256, discovery) != evidence:
                raise RunOrchestrationError("discovery evidence changed during scan selection")
            self._require("scan", evidence)
            states[1] = "failure"
            runtime = ScanRuntime(scope=scope, current_project=self._project, supervision=self._supervision,
                                  **self._phase_options(selection))
            if runtime._policy["scanner_instance_id"] != self._scanner or any(
                    prior is not None for prior in runtime._prior.values()):
                raise RunOrchestrationError("new-run scanner or checkpoint selection differs")
            scan = runtime.execute()
            if type(scan) is not ScanRuntimeResult or scan.discovery != discovery:
                raise RunOrchestrationError("scan result scope differs")
            states[1] = str(scan.portfolio.aggregation.status)
            if scan.portfolio.stopped or not scan.aggregation.plan_verified or not self._protected():
                raise RunOrchestrationError("scan integrity or coverage unavailable")
            evidence = self._observe(header_sha256, discovery)
            offers, scans = self._offers(scan, evidence)
            expected = [expected[0], *scans]
            expected.extend(SummaryExpectation(item.key, True) for item in offers)
            self._require("consume", evidence, offers)
            scope = ConsumerScope(self._scope.deployment_id, self._scope.storage_id, self._scope.registry_id,
                                  self._scope.run_id, header_sha256, self._consumer)
            selection = self._select_consumer(scope, offers, evidence)
            plan, selected = self._consumer_plan(selection, scope, offers)
            if self._observe(header_sha256, discovery) != evidence:
                raise RunOrchestrationError("scan evidence changed during consumer selection")
            self._require("consume", evidence, offers)
            states[2] = "failure"
            delivered = ConsumerRuntime(plan, expected_scope=scope, expected_sha256=selection.plan_sha256,
                                        **self._phase_options(selection.authority)).execute()
            if type(delivered) is not ConsumerPhaseResult or not self._protected():
                raise RunOrchestrationError("consumer outcome unavailable")
            results = {row.key: row for row in delivered.streams}
            if len(results) != len(delivered.streams) or set(results) != set(selected):
                raise RunOrchestrationError("consumer outcome coverage differs")
            prior_records = evidence.checkpoints
            evidence = self._observe(header_sha256, discovery)
            records = {row.key: row for row in evidence.checkpoints}
            if (any(records.get(row.key) != row for row in prior_records)
                    or set(records) - {row.key for row in prior_records} - set(selected)):
                raise RunOrchestrationError("original or unselected checkpoint changed")
            offered = {item.key: item.artifact for item in offers}
            for key, row in results.items():
                if row.checkpoint != records.get(key):
                    raise RunOrchestrationError("consumer checkpoint changed")
                if row.status == "complete" and (row.checkpoint is None or row.checkpoint.state != "success"
                        or row.checkpoint.current["generation"] != offered[key].event()):
                    raise RunOrchestrationError("unconfirmed successful delivery")
                if row.status == "excluded" and selected[key]:
                    raise RunOrchestrationError("required delivery excluded")
            expected = [expected[0], *scans, *(SummaryExpectation(key, False, "policy_excluded")
                        if not selected[key] and results[key].status == "excluded"
                        else SummaryExpectation(key, True) for key in selected)]
            full_plan = True
            states[2] = ("success" if delivered.status == "success" and not delivered.stopped
                         and all(row.status in ("complete", "excluded") for row in results.values())
                         else "failure")
            stopped = delivered.stopped
        except Exception:
            stopped = True

        if header_sha256 is not None and type(discovery) is DiscoveryResult and self._protected():
            try:
                evidence = self._observe(header_sha256, discovery)
                self._require("summary", evidence)
                def verify_plan(observed, obligations):
                    """Bind the final summary to exact observed evidence and independent coverage."""
                    return (full_plan and observed == evidence
                            and self._verify_plan(observed, obligations) is True)
                summary = inspect_run_summary(self._identity, self._scope.run_id,
                    header_sha256=header_sha256, expected=tuple(expected),
                    verify_plan=verify_plan, **self._reads)
            except Exception:
                stopped = True
        success = (not stopped and all(state == "success" for state in states)
                   and summary is not None and summary.document()["status"] == "success")
        return RunResult(self._scope.run_id, header_sha256,
                         OperationalStatus.SUCCESS if success else OperationalStatus.FAILURE,
                         *states, stopped, summary)
