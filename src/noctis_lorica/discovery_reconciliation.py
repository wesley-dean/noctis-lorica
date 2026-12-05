"""Compose admitted discovery, managed registration and current source reconciliation.

ADR-127 returns protected in-memory planning evidence, not a durable run
inventory or operational authorization. Shared registry and publication
failures propagate rather than being mislabeled as source exclusions.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Literal

from noctis_lorica.coordinated_names import (
    AllocationAuthorizer, AllocationRequest, NameClaim, NameDestination, NameReservationConflict,
)
from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_consolidation import ConsolidatedSource, consolidate_discovery
from noctis_lorica.discovery_coverage import DiscoveryCoverage, summarize_discovery_coverage
from noctis_lorica.discovery_dispatch import DiscoveryDispatch, DiscoveryExclusion
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.name_allocation import NameAllocationError
from noctis_lorica.project_registration import RegistrationAuthorizer, register_project
from noctis_lorica.project_registry import ProjectRecord, SourceBinding
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.registry_reader import MAX_PROJECTS, RegistrySnapshot
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.source_reconciliation import reconcile_source
from noctis_lorica.storage_preflight import StorageIdentity


class DiscoveryReconciliationError(ApplicationError):
    """Indicate invalid or unsafe shared reconciliation evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class EligibleProject:
    """Associate one current project with independently admitted resolved evidence.

    A planning candidate does not grant checkout, scan, retention or
    consumer permission. Preserve original access references only.
    """

    record: ProjectRecord
    source: ConsolidatedSource


@dataclass(frozen=True, slots=True, repr=False)
class ProjectAvailability:
    """Report run-relative observation of one registered current identity.

    Unknown includes absence, missing scope and conflicting or denied
    observation; it never means deleted, inaccessible or safe to prune.
    """

    project_id: str
    source: SourceBinding
    status: Literal["observed", "unknown"]


@dataclass(frozen=True, slots=True, repr=False)
class ReconciledInventory:
    """Retain scoped discovery coverage and independent eligible candidates."""

    deployment_id: str
    coverage: DiscoveryCoverage
    consolidation_complete: bool
    eligible: tuple[EligibleProject, ...]
    availability: tuple[ProjectAvailability, ...]
    exclusions: tuple[DiscoveryExclusion, ...]
    failures: tuple[DiscoveryExclusion, ...]

    @property
    def complete(self) -> bool:
        """Report discovery/reconciliation completion, not downstream success."""
        return self.coverage.complete and self.consolidation_complete and not self.failures


SourceAuthorizer = Callable[[ProjectRecord | None, ConsolidatedSource, OperationContext], bool]
InventoryAuthorizer = Callable[[RegistrySnapshot, DiscoveryCoverage], bool]
CurrentConfiguration = Callable[[ProjectRecord | None], ForgeConfiguration]


def _counts(values: Counter) -> tuple[DiscoveryExclusion, ...]:
    """Return deterministic aggregate reason counts without rejected identities."""
    return tuple(DiscoveryExclusion(reason, values[reason]) for reason in sorted(values))


def _configuration(load: CurrentConfiguration, record: ProjectRecord | None,
                   deployment_id: str) -> ForgeConfiguration:
    """Require a current trusted configuration for the exact deployment."""
    try:
        result = load(record)
    except Exception:
        raise DiscoveryReconciliationError("current configuration unavailable") from None
    if type(result) is not ForgeConfiguration or result.deployment_id != deployment_id:
        raise DiscoveryReconciliationError("current configuration mismatch")
    return result


def _admit(configuration: ForgeConfiguration, record: ProjectRecord | None,
           source: ConsolidatedSource, authorize: SourceAuthorizer, *,
           project_policy: bool = False,
           ) -> tuple[tuple[OperationContext, ...], bool]:
    """Filter original references against current policy and independent authority.

    A declared exclusion can be expected; unknown scope, malformed
    decisions and independent authority denial are incomplete. An allowed
    reference does not erase a failed one. When checking effective project
    policy, disabled forge instances are an expected optional exclusion.

    :param configuration: Current deployment or effective project settings.
    :param record: Exact current registry owner, if any.
    :param source: Trusted consistent source observation.
    :param authorize: Independent current observation/retention authority.
    :param project_policy: Interpret disabled instances as optional exclusion.
    :returns: Permitted original access references and whether any failed.
    """
    permitted = []
    failed = False
    for context in source.access:
        if project_policy and not configuration.permits_instance(context.instance_id, kind="forge"):
            continue
        decision = evaluate_repository_scope(
            configuration, context, source=source.source, metadata=source.metadata,
            fork=source.fork, private=source.private,
        )
        if decision is not RepositoryPolicyDecision.ALLOWED:
            failed = failed or decision in (
                RepositoryPolicyDecision.SCOPE_DENIED, RepositoryPolicyDecision.INVALID_OBSERVATION,
            )
            continue
        try:
            allowed = authorize(record, source, context)
        except Exception:
            allowed = False
        if allowed is True:
            permitted.append(context)
        else:
            failed = True
    return tuple(permitted), failed


def _inventory_authority(authorize: InventoryAuthorizer, snapshot: RegistrySnapshot,
                         coverage: DiscoveryCoverage) -> None:
    """Require independent permission to retain the protected inventory and coverage."""
    try:
        allowed = authorize(snapshot, coverage)
    except Exception:
        allowed = False
    if allowed is not True:
        raise DiscoveryReconciliationError("inventory retention not authorized")


def reconcile_discovery(
    identity: StorageIdentity, *, registry_id: str, discovery_configuration: ForgeConfiguration,
    dispatch: DiscoveryDispatch, claims: tuple[NameClaim, ...],
    current_deployment: Callable[[], dict], current_configuration: CurrentConfiguration,
    destinations_for: Callable[[ConsolidatedSource], tuple[NameDestination, ...]],
    authorize_source: SourceAuthorizer, authorize_inventory: InventoryAuthorizer,
    authorize_allocation: AllocationAuthorizer, authorize_initialization: RegistrationAuthorizer,
    timeout_seconds: float = 30, mode: int = 0o600,
) -> ReconciledInventory:
    """Reconcile one admitted dispatch with the registry and produce planning evidence.

    Use the original dispatch configuration for coverage, independently
    current deployment configuration for source admission and retention,
    and independently current effective project configuration for final
    optional planning eligibility. The latter must be resolved from valid
    UUID settings without fabricated defaults. Current configuration receives
    None for deployment scope, otherwise the exact existing active owner.
    All authorization/configuration callbacks under registry coordination
    must be bounded local checks without network or nested locks.

    Process consistent stable source identities in consolidation order.
    Preserve inactive owners, refuse historical identity reuse, validate
    existing settings or complete separately authorized pending registration,
    and reconcile only authorized metadata. Only a new identity receives
    explicit destination occupancy ports. Each source reservation is separate;
    no remote mutation, implicit retry, lifecycle restore or binding adoption.
    Definite pre-reservation name conflicts are localized. Other uncertain
    allocation, settings, registry, coordination or publication failures
    propagate; inspect durable effects before reentry.

    A resolved observation with current active owner, initialized settings
    and independently current admitted access is an optional candidate,
    never a grant. Empty sources are inapplicable; unresolved revision or
    withheld authority is incomplete. Missing/conflicting observations
    never change registry state. Check protected inventory authority and
    exact retained owners again at final coordinated observation.

    :param identity: Independently verified protected storage.
    :param registry_id: Independently expected initialized registry UUID.
    :param discovery_configuration: Effective configuration used for dispatch.
    :param dispatch: Independently admitted correlated results for one run.
    :param claims: Complete current validated bootstrap claims.
    :param current_deployment: Current validated deployment document loader.
    :param current_configuration: Deployment/effective project configuration loader.
    :param destinations_for: Explicit complete authorized occupancy selection for new sources.
    :param authorize_source: Independent current observation and metadata retention authority.
    :param authorize_inventory: Independent protected registry and coverage retention authority.
    :param authorize_allocation: Existing exact-candidate independent allocation authority.
    :param authorize_initialization: Existing independent phase-specific initialization authority.
    :param timeout_seconds: Per-lock contention budget, not a whole-operation deadline.
    :param mode: Protected exact mode for new durable records.
    :returns: Protected run-relative in-memory planning evidence after normal release.
    :raises ApplicationError: Invalid shared input, unsafe or uncertain state.
    """
    if (type(identity) is not StorageIdentity
            or type(discovery_configuration) is not ForgeConfiguration
            or discovery_configuration.deployment_id != identity.deployment_id
            or type(claims) is not tuple or len(claims) > MAX_PROJECTS
            or any(type(item) is not NameClaim for item in claims)
            or len({item.source for item in claims}) != len(claims)
            or not all(callable(item) for item in (
                current_deployment, current_configuration, destinations_for, authorize_source,
                authorize_inventory, authorize_allocation, authorize_initialization,
            ))):
        raise DiscoveryReconciliationError("invalid discovery reconciliation input")
    coverage = summarize_discovery_coverage(discovery_configuration, dispatch)
    consolidated = consolidate_discovery(discovery_configuration, dispatch)
    if len(consolidated.sources) > MAX_PROJECTS:
        raise DiscoveryReconciliationError("discovery reconciliation capacity exceeded")
    writer = JsonRegistryWriter(identity, registry_id=registry_id, timeout_seconds=timeout_seconds, mode=mode)
    failures, exclusions = Counter(), Counter()
    for item in consolidated.rejected:
        failures[item.reason] += item.count
    failures["conflicting_observations"] += len(consolidated.conflicts)
    if not consolidated.conflicts:
        del failures["conflicting_observations"]
    eligible = []
    observed = {}
    with writer.transaction() as transaction:
        _inventory_authority(authorize_inventory, transaction.snapshot, coverage)

    for source in consolidated.sources:
        with writer.transaction() as transaction:
            snapshot = transaction.snapshot
            prior = snapshot.by_source(source.source)
            current = _configuration(current_configuration, None, identity.deployment_id)
            access, incomplete = _admit(current, prior, source, authorize_source)
            if incomplete:
                failures["source_authority_incomplete"] += 1
            if not access:
                if not incomplete:
                    exclusions["source_policy_excluded"] += 1
                continue
            if prior is not None:
                observed[prior.project_id] = source.source
                if prior.lifecycle != "active":
                    exclusions["inactive"] += 1
                    continue
            elif snapshot.source_reservations(source.source):
                failures["historical_source_reserved"] += 1
                continue
        admitted = replace(source, access=access)
        request = AllocationRequest(
            source.source, source.metadata, destinations_for(admitted) if prior is None else (),
        )

        def current_source(record):
            """Refresh current retention permission for the same admitted source."""
            config = _configuration(current_configuration, None, identity.deployment_id)
            references, _ = _admit(config, record, admitted, authorize_source)
            return bool(references)

        def allocation(snapshot, selected, name, supplied_claims):
            """Recheck source admission before any candidate read or reservation."""
            return (current_source(snapshot.by_source(selected.source))
                    and authorize_allocation(snapshot, selected, name, supplied_claims) is True)

        def initialization(snapshot, selected, record, phase, settings):
            """Keep settings creation/recovery independently authorized."""
            return (current_source(record)
                    and authorize_initialization(snapshot, selected, record, phase, settings) is True)

        try:
            registration = register_project(
                identity, registry_id=registry_id, request=request, claims=claims,
                current_deployment=current_deployment, authorize_allocation=allocation,
                authorize_initialization=initialization, timeout_seconds=timeout_seconds, mode=mode,
            )
        except (NameAllocationError, NameReservationConflict):
            failures["name_conflict"] += 1
            continue
        record = registration.record
        if prior is not None and record.project_id != prior.project_id:
            raise DiscoveryReconciliationError("registry owner changed during reconciliation")
        observed[record.project_id] = source.source
        if record.lifecycle != "active":
            exclusions["inactive"] += 1
            continue

        # Select a currently permitted original context for metadata only;
        # this ordering is not checkout credential preference.
        with writer.transaction() as transaction:
            if transaction.snapshot.by_id(record.project_id) != record:
                raise DiscoveryReconciliationError("registry changed before metadata reconciliation")
            current = _configuration(current_configuration, None, identity.deployment_id)
            references, incomplete = _admit(current, record, admitted, authorize_source)
        if incomplete:
            failures["source_authority_incomplete"] += 1
        if not references:
            failures["source_authority_changed"] += 1
            observed.pop(record.project_id, None)
            continue
        context = references[0]

        def metadata_authority(owner, selected, observation):
            """Require the exact owner and current permitted original evidence."""
            config = _configuration(current_configuration, None, identity.deployment_id)
            allowed, _ = _admit(config, owner, admitted, authorize_source)
            return owner == record and selected in allowed

        reconciled = reconcile_source(
            writer, context, admitted.observation(),
            current_configuration=lambda: _configuration(current_configuration, None, identity.deployment_id),
            authorize=metadata_authority,
        )
        if reconciled is None:
            raise DiscoveryReconciliationError("registered source owner disappeared")
        record = reconciled.record
        with writer.transaction() as transaction:
            if transaction.snapshot.by_id(record.project_id) != record:
                raise DiscoveryReconciliationError("registry changed before project eligibility")
            effective = _configuration(current_configuration, record, identity.deployment_id)
            references, incomplete = _admit(effective, record, admitted, authorize_source, project_policy=True)
            if incomplete:
                failures["project_authority_incomplete"] += 1
            if not references:
                if not incomplete:
                    exclusions["project_policy_excluded"] += 1
                continue
            if record.initialization_state == "pending":
                raise DiscoveryReconciliationError("pending project escaped initialization")
            if source.source_state == "empty":
                exclusions["empty_source"] += 1
                continue
            if source.source_state != "resolved":
                failures["unresolved_revision"] += 1
                continue
            eligible.append(EligibleProject(record, replace(admitted, access=references)))

    with writer.transaction() as transaction:
        snapshot = transaction.snapshot
        _inventory_authority(authorize_inventory, snapshot, coverage)
        final = []
        for item in eligible:
            record = snapshot.by_id(item.record.project_id)
            if record != item.record:
                raise DiscoveryReconciliationError("eligible registry owner changed before inventory")
            effective = _configuration(current_configuration, record, identity.deployment_id)
            access, incomplete = _admit(effective, record, item.source, authorize_source, project_policy=True)
            if incomplete:
                failures["project_authority_incomplete"] += 1
            if access:
                final.append(EligibleProject(record, replace(item.source, access=access)))
            elif not incomplete:
                exclusions["project_policy_excluded"] += 1
        availability = tuple(ProjectAvailability(
            record.project_id, record.source,
            "observed" if observed.get(record.project_id) == record.source else "unknown",
        ) for record in snapshot.records)
    return ReconciledInventory(identity.deployment_id, coverage, consolidated.complete,
                               tuple(final), availability, _counts(exclusions), _counts(failures))
