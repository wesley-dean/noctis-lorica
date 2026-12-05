"""Compose admitted discovery, immutable inventory and managed phase recovery.

ADR-130 preserves the original run/attempt and required discovery failure.
No scan, consumer, remote mutation, implicit retry or new persistence occurs.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.discovery_dispatch import dispatch_discovery
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence
from noctis_lorica.discovery_inventory import DiscoveryInventory, build_inventory
from noctis_lorica.discovery_inventory_store import InventoryAbsent, InventoryStore
from noctis_lorica.discovery_reconciliation import reconcile_discovery
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.outcome_aggregation import (
    AggregationResult, ExpectedWork, UnresolvedOutcome, WorkHistory, WorkKey, aggregate_outcomes,
)
from noctis_lorica.plugin_identity import resume_run_identity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, run_guarded_work
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.run_header import RunHeader, _canonical
from noctis_lorica.run_store import RunStore
from noctis_lorica.storage_preflight import StorageIdentity


class ManagedDiscoveryError(ApplicationError):
    """Indicate rejected or unresolved managed discovery or planning evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryResult:
    """Retain exact current checkpoint and inventory references, not authority."""

    checkpoint_sha256: str
    attempt_id: str
    inventory_sha256: str | None
    disposition: str | None
    history: WorkHistory


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryCandidate:
    """Retain exact canonical original candidate evidence and planning decision."""

    record: bytes
    status: EligibilityStatus

    def document(self) -> dict:
        """Return a fresh historical candidate, not a checkout grant."""
        return json.loads(self.record)


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryScanPlan:
    """Bind one scanner's candidate decisions to an exact verified discovery result."""

    discovery: DiscoveryResult
    scanner_instance_id: str
    candidates: tuple[DiscoveryCandidate, ...]

    @property
    def required_projects(self) -> tuple[str, ...]:
        """Return exact admitted project UUIDs for independently validated scan selection."""
        return tuple(item.document()["project_id"] for item in self.candidates
                     if item.status is EligibilityStatus.ALLOWED)


def _require(*checks: Callable[[], bool]) -> None:
    """Require literal independently established protection or authority."""
    if any(not callable(check) or check() is not True for check in checks):
        raise ManagedDiscoveryError("discovery authority or integrity unavailable")


class ManagedDiscovery:
    """Compose one exact original run with existing local persistence.

    Callers own stable qualified storage, operation ownership, retention
    exclusion, independent authority and current configuration. Callbacks
    under existing locks must be bounded local checks without nested locks.
    Running and indeterminate work require separately governed recovery.
    """

    def __init__(self, identity: StorageIdentity, *, run_id: str, header_sha256: str,
                 authorize: Callable[[RunHeader, str], bool],
                 integrity_verified: Callable[[], bool], quiescent: Callable[[], bool],
                 contained: Callable[[], bool],
                 validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                 known_credentials: tuple[str, ...] = ()) -> None:
        """Select one exact original discovery run and its trusted collaborators.

        :param identity: Independently verified persistent storage.
        :param run_id: Explicit original discovery run UUID.
        :param header_sha256: Independently retained original header digest.
        :param authorize: Independent current exact header/attempt authority.
        :param integrity_verified: Current shared and relevant local integrity.
        :param quiescent: Independent former-writer and retention protection.
        :param contained: Independent containment of incomplete discovery effects.
        :param validate_plugin_settings: Original trusted integration validator.
        :param known_credentials: Explicit already-known disclosure values.
        :raises ManagedDiscoveryError: Invalid or unavailable original scope.
        """
        try:
            _digest(header_sha256)
            self._identity = identity
            self._authorize = authorize
            self._integrity = integrity_verified
            self._quiescent = quiescent
            self._contained = contained
            self._validator = validate_plugin_settings
            self._known = known_credentials
            self._runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._checkpoints = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._inventories = InventoryStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._header = self._runs.load(run_id, expected_sha256=header_sha256,
                                           known_credentials=known_credentials)
            if "discovery" not in self._header.document()["phases"]:
                raise ManagedDiscoveryError("original run does not select discovery")
            self._key = CheckpointKey(self._header.deployment_id, run_id, "discovery", "phase")
            _require(self._integrity, self._quiescent)
        except Exception:
            raise ManagedDiscoveryError("original discovery scope unavailable") from None

    def _guard(self, header: RunHeader, attempt_id: str) -> bool:
        """Check exact current scope and independently established protection."""
        try:
            return (header == self._header and self._authorize(header, attempt_id) is True
                    and self._integrity() is True and self._quiescent() is True)
        except Exception:
            return False

    def _require_attempt(self, attempt_id: str) -> None:
        """Reject a changed header, scope or independent protection."""
        _require(lambda: self._guard(self._header, attempt_id))

    def execute(self, *, expected_checkpoint_sha256: str | None, timestamp: Callable[[], str],
                registry: PluginRegistry, working_directory: Path,
                dispatch_options: dict, reconciliation_options: dict,
                authorize_retention: Callable[[DiscoveryInventory], bool]) -> DiscoveryResult:
        """Execute exactly one new discovery attempt using original resolved inputs.

        None requests exclusive checkpoint creation. A supplied digest must
        select an existing pending version-three checkpoint. Never rerun
        terminal, failed or unresolved attempts through this entry point.
        Persist and reread running intent before dispatch or onboarding, and
        prepared digest before immutable publication. Exceptions after intent
        leave unresolved work for explicit reconciliation; do not retry or
        manufacture empty success. The original plugin identity is reverified.

        :param expected_checkpoint_sha256: Exact pending CAS digest or explicit creation.
        :param timestamp: Trusted canonical UTC timestamp supplier.
        :param registry: Trusted runtime registry matching original plugin identity.
        :param working_directory: Independently selected protected control directory.
        :param dispatch_options: Existing scoped dispatcher collaborators.
        :param reconciliation_options: Existing ADR-127 registry/policy collaborators.
        :param authorize_retention: Independent exact-record retention authority.
        :returns: Independently reread terminal discovery evidence.
        :raises ManagedDiscoveryError: Rejected or unresolved execution.
        """
        try:
            if (type(dispatch_options) is not dict or set(dispatch_options) != {
                    "nonsecret", "provider", "authorize", "authorize_observation"}
                    or type(reconciliation_options) is not dict or not callable(authorize_retention)):
                raise ManagedDiscoveryError("invalid discovery collaborators")
            attempt_id = new_attempt_id()
            self._require_attempt(attempt_id)
            settings = self._header.document()["configuration"]["snapshot"]["deployment"]
            configuration = ForgeConfiguration(settings, validate_plugin_settings=self._validator)
            pinned = resume_run_identity(registry, deployment_id=self._header.deployment_id,
                                         run_id=self._header.run_id, recorded=self._header.plugin_record())
            if expected_checkpoint_sha256 is None:
                prior = self._checkpoints.create(self._key, header_sha256=self._header.sha256,
                                                 timestamp=timestamp(), schema_version=3,
                                                 known_credentials=self._known)
            else:
                _digest(expected_checkpoint_sha256)
                prior = self._checkpoints.load(self._key, known_credentials=self._known)
                if prior.sha256 != expected_checkpoint_sha256:
                    raise ManagedDiscoveryError("discovery checkpoint revision changed")
            if prior.schema_version != 3 or prior.state != "pending":
                raise ManagedDiscoveryError("fresh pending managed discovery required")
            self._require_attempt(attempt_id)
            running = self._checkpoints.update(
                self._key, expected_sha256=prior.sha256, known_credentials=self._known,
                event=dict(prior.current, state="running", reason="started", timestamp=timestamp(),
                           attempt_id=attempt_id, discovery_evidence=unresolved_discovery_evidence()))
            self._require_attempt(attempt_id)
            dispatch = dispatch_discovery(configuration, registry, run_identity=pinned,
                                          working_directory=working_directory, **dispatch_options)
            self._require_attempt(attempt_id)
            reconciled = reconcile_discovery(self._identity, discovery_configuration=configuration,
                                             dispatch=dispatch, **reconciliation_options)
            self._require_attempt(attempt_id)
            inventory = build_inventory(self._header, attempt_id, reconciled, dispatch,
                                        validate_plugin_settings=self._validator, known_credentials=self._known)
            if not reconciled.complete:
                _require(self._contained)
            prepared = self._checkpoints.update(
                self._key, expected_sha256=running.sha256, known_credentials=self._known,
                event=dict(running.current, timestamp=timestamp(), reason="prepared",
                           discovery_evidence=unresolved_discovery_evidence(inventory.sha256)))
            self._require_attempt(attempt_id)
            self._inventories.create(
                self._header, inventory, authorize=self._guard,
                authorize_retention=authorize_retention, known_credentials=self._known)
            terminal = self._checkpoints.finish_discovery(
                self._key, expected_sha256=prepared.sha256, timestamp=timestamp(), publication="published",
                authorized=self._guard, quiescent=lambda: (self._quiescent() is True
                    and self._integrity() is True and (reconciled.complete or self._contained() is True)),
                known_credentials=self._known)
            return self.resume(checkpoint_sha256=terminal.sha256, attempt_id=attempt_id,
                               inventory_sha256=inventory.sha256)
        except Exception:
            raise ManagedDiscoveryError("managed discovery rejected or unresolved; inspect exact durable state") from None

    def _verified(self, checkpoint_sha256: str, attempt_id: str,
                  inventory_sha256: str | None) -> tuple[DiscoveryResult, DiscoveryInventory | None]:
        """Verify exact original checkpoint, historical references and current outcome."""
        _digest(checkpoint_sha256)
        self._require_attempt(attempt_id)
        checkpoint = self._checkpoints.load(self._key, known_credentials=self._known)
        if (checkpoint.schema_version != 3 or checkpoint.sha256 != checkpoint_sha256
                or checkpoint.header_sha256 != self._header.sha256
                or checkpoint.state not in ("success", "failed")
                or checkpoint.current["attempt_id"] != attempt_id
                or checkpoint.current["discovery_evidence"]["inventory_sha256"] != inventory_sha256):
            raise ManagedDiscoveryError("exact terminal discovery evidence required")
        outcomes, inventory = [], None
        for event in checkpoint.document()["history"]:
            state = event["state"]
            if state in ("pending", "running", "indeterminate"):
                outcomes.append(UnresolvedOutcome(state))
                continue
            evidence = event["discovery_evidence"]
            if evidence["publication"] == "published":
                observed = self._inventories.load(
                    self._header, event["attempt_id"], authorize=self._guard,
                    expected_sha256=evidence["inventory_sha256"], known_credentials=self._known)
                disposition = observed.document()["disposition"]
                if disposition != evidence["disposition"]:
                    raise ManagedDiscoveryError("inventory disposition changed")
                if event["attempt_id"] == attempt_id:
                    inventory = observed
                outcomes.append({"complete": ProcessingOutcome.COMPLETE,
                                 "partial": ProcessingOutcome.LOCAL_PARTIAL,
                                 "failed": ProcessingOutcome.LOCAL_FAILURE}[disposition])
            else:
                try:
                    self._inventories.load(self._header, event["attempt_id"], authorize=self._guard,
                                           known_credentials=self._known)
                except InventoryAbsent:
                    pass
                else:
                    raise ManagedDiscoveryError("unexpected inventory for no-effect attempt")
                outcomes.append(ProcessingOutcome.LOCAL_FAILURE)
        if checkpoint.state == "failed":
            _require(self._contained)
        self._require_attempt(attempt_id)
        if self._checkpoints.load(self._key, known_credentials=self._known) != checkpoint:
            raise ManagedDiscoveryError("checkpoint changed during inventory verification")
        work = WorkKey(self._header.deployment_id, self._header.run_id, "discovery", "inventory")
        result = DiscoveryResult(checkpoint.sha256, attempt_id, inventory_sha256,
                                 checkpoint.current["discovery_evidence"]["disposition"],
                                 WorkHistory(work, tuple(outcomes)))
        return result, inventory

    def resume(self, *, checkpoint_sha256: str, attempt_id: str,
               inventory_sha256: str | None) -> DiscoveryResult:
        """Read exact terminal evidence without dispatch, onboarding or retry.

        :param checkpoint_sha256: Independently selected exact checkpoint digest.
        :param attempt_id: Explicit original terminal attempt UUID.
        :param inventory_sha256: Exact original published digest, or null for no effect.
        :returns: Verified reference and expected-work history.
        :raises ManagedDiscoveryError: Unverified, stale or unresolved evidence.
        """
        try:
            result, _ = self._verified(checkpoint_sha256, attempt_id, inventory_sha256)
            return result
        except Exception:
            raise ManagedDiscoveryError("original discovery evidence unavailable or unverified") from None

    def _read_result(self, result: DiscoveryResult) -> DiscoveryInventory | None:
        """Revalidate a previously returned result against the actual durable state."""
        if type(result) is not DiscoveryResult:
            raise ManagedDiscoveryError("invalid discovery result")
        actual, inventory = self._verified(result.checkpoint_sha256, result.attempt_id, result.inventory_sha256)
        if actual != result:
            raise ManagedDiscoveryError("discovery result differs from durable evidence")
        return inventory

    def _scanner(self, instance_id: str) -> None:
        """Require an explicitly configured original enabled scanner and scan phase."""
        document = self._header.document()
        instances = document["configuration"]["snapshot"]["deployment"]["instances"]
        if ("scan" not in document["phases"] or not any(
                item["id"] == instance_id and item["kind"] == "scanner" and item["enabled"]
                for item in instances)):
            raise ManagedDiscoveryError("scanner outside original phase or configuration")

    def plan_scans(self, result: DiscoveryResult, *, scanner_instance_id: str, registry_id: str,
                   current_configuration: Callable, current_observation: Callable,
                   authorize_candidate: Callable, independent: Callable[[dict], bool]) -> DiscoveryScanPlan:
        """Recheck current eligible original candidates without choosing another revision.

        Each candidate is optional until current policy admits it. Denial
        is failed work, not an expected exclusion. An admitted candidate
        retains exactly the original normalized revision and access evidence.
        The authorizer receives the full candidate and current registry
        owner, work, observation and context; it must independently verify
        exact revision selection, original scoped reference, current policy
        and operation authority. Independence is separately required for
        incomplete discovery. No checkout, scanner or remote operation runs.

        :param result: Exact independently retained discovery result.
        :param scanner_instance_id: Original selected scanner.
        :param registry_id: Independently expected current registry UUID.
        :param current_configuration: Existing ADR-074 current configuration loader.
        :param current_observation: Existing independently current source evidence port.
        :param authorize_candidate: Independent full candidate/work authority.
        :param independent: Independently verify candidate independence from failed discovery.
        :returns: Ordered exact candidate decisions for separate scan selection.
        :raises ManagedDiscoveryError: Unsafe, stale or unresolved planning boundary.
        """
        try:
            inventory = self._read_result(result)
            self._scanner(scanner_instance_id)
            if inventory is None:
                raise ManagedDiscoveryError("no published inventory for scan planning")
            writer = JsonRegistryWriter(self._identity, registry_id=registry_id, timeout_seconds=30)
            candidates = []
            for row in inventory.document()["eligible"]:
                self._require_attempt(result.attempt_id)
                encoded = _canonical(row)
                work = ProjectWork(self._header.deployment_id, row["project_id"],
                                   SourceBinding(**row["source"]), "scan", scanner_instance_id,
                                   "plan-" + new_attempt_id(), False)

                def permit(owner, request, context, observed):
                    """Bind independent current authority to exact original candidate bytes."""
                    candidate = json.loads(encoded)
                    exact_scope = (context.instance_id, context.forge_instance_id, context.account_id,
                                   context.namespace)
                    if not any(exact_scope == (ref["instance_id"], ref["installation_id"],
                                               ref["account_id"], ref["namespace"])
                               for ref in candidate["access"]):
                        return False
                    configuration = current_configuration(owner)
                    if type(configuration) is not ForgeConfiguration:
                        return False
                    _, account = configuration.select(context)
                    if not any(exact_scope == (ref["instance_id"], ref["installation_id"],
                                               ref["account_id"], ref["namespace"])
                               and account["credential_id"] == ref["credential_id"]
                               for ref in candidate["access"]):
                        return False
                    return ((result.disposition == "complete" or independent(candidate) is True)
                            and self._guard(self._header, result.attempt_id)
                            and authorize_candidate(json.loads(encoded), owner, request, context, observed) is True)

                decision, _ = run_guarded_work(
                    writer, work, current_configuration=current_configuration,
                    current_observation=current_observation, authorize=permit,
                    execute=lambda *_: None)
                candidates.append(DiscoveryCandidate(encoded, decision.status))
            self._read_result(result)
            return DiscoveryScanPlan(result, scanner_instance_id, tuple(candidates))
        except Exception:
            raise ManagedDiscoveryError("discovery scan planning rejected or unverified") from None

    def aggregate(self, result: DiscoveryResult, *, plan: DiscoveryScanPlan | None = None,
                  scan_outcomes: AggregationResult | None = None,
                  verify_plan: Callable[[DiscoveryScanPlan], bool] | None = None,
                  verify_scan_outcomes: Callable[[DiscoveryScanPlan, AggregationResult], bool] | None = None
                  ) -> AggregationResult:
        """Combine required discovery and independently validated scan histories.

        For an originally selected scan phase a missing plan fails coverage.
        Match every original candidate exactly, preserving excluded/denied
        decisions and missing admitted scans. The scan verifier independently
        binds actual scan outcomes to exact original revision/plan/checkpoint
        evidence; the aggregate cannot establish that provenance from IDs.
        No consumer work is executed or reported as complete.

        :param result: Exact discovery outcome reference and history.
        :param plan: Previously authorized complete candidate decision set.
        :param scan_outcomes: Independently validated single-scanner portfolio aggregation.
        :param verify_plan: Independent verification of the complete original planning decisions.
        :param verify_scan_outcomes: Independent exact plan and scan evidence verifier.
        :returns: Required-work aggregation of discovery and selected scan scope.
        :raises ManagedDiscoveryError: Invalid or mismatched outcome evidence.
        """
        try:
            inventory = self._read_result(result)
            deployment, run = self._header.deployment_id, self._header.run_id
            expected = [ExpectedWork(result.history.key, WorkScope.ACCOUNT, True)]
            histories = [result.history]
            scan_selected = "scan" in self._header.document()["phases"]
            verified = not scan_selected
            if plan is not None:
                if (type(plan) is not DiscoveryScanPlan or plan.discovery != result or inventory is None
                        or type(plan.candidates) is not tuple):
                    raise ManagedDiscoveryError("invalid scan plan identity")
                self._scanner(plan.scanner_instance_id)
                rows = inventory.document()["eligible"]
                if (len(rows) != len(plan.candidates) or any(
                        type(item) is not DiscoveryCandidate or item.record != _canonical(row)
                        or type(item.status) is not EligibilityStatus
                        for row, item in zip(rows, plan.candidates))):
                    raise ManagedDiscoveryError("scan plan differs from original candidates")
                _require(lambda: callable(verify_plan) and verify_plan(plan) is True)
                verified = True
                admitted = []
                for item in plan.candidates:
                    key = WorkKey(deployment, run, "scan", item.document()["project_id"])
                    obligation = ExpectedWork(key, WorkScope.PROJECT, item.status is not EligibilityStatus.EXCLUDED)
                    expected.append(obligation)
                    if item.status is EligibilityStatus.ALLOWED:
                        admitted.append(obligation)
                    else:
                        outcome = (ProcessingOutcome.EXPECTED_EXCLUSION if item.status is EligibilityStatus.EXCLUDED
                                   else ProcessingOutcome.AUTHORIZATION_DENIED)
                        histories.append(WorkHistory(key, (outcome,)))
                if scan_outcomes is not None:
                    _require(lambda: callable(verify_scan_outcomes)
                             and verify_scan_outcomes(plan, scan_outcomes) is True)
                    integrity = ExpectedWork(WorkKey(deployment, run, "scan", "portfolio-integrity"),
                                             WorkScope.DEPLOYMENT, True)
                    portfolio_expected = (*admitted, integrity)
                    if (type(scan_outcomes) is not AggregationResult
                            or tuple(unit.expected for unit in scan_outcomes.units) != portfolio_expected):
                        raise ManagedDiscoveryError("scan outcomes differ from admitted original plan")
                    scan_histories = tuple(unit.history for unit in scan_outcomes.units if unit.history is not None)
                    checked = aggregate_outcomes(deployment_id=deployment, run_id=run,
                                                 expected=portfolio_expected, histories=scan_histories,
                                                 plan_verified=scan_outcomes.plan_verified)
                    if checked != scan_outcomes:
                        raise ManagedDiscoveryError("invalid scan outcome aggregation")
                    expected.append(integrity)
                    histories.extend(scan_histories)
                    verified = checked.plan_verified
            elif scan_outcomes is not None:
                raise ManagedDiscoveryError("scan outcomes require exact original plan")
            self._read_result(result)
            return aggregate_outcomes(deployment_id=deployment, run_id=run, expected=tuple(expected),
                                      histories=tuple(histories), plan_verified=verified)
        except Exception:
            raise ManagedDiscoveryError("discovery and scan aggregation rejected or unverified") from None
