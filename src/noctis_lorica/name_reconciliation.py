"""Compose ADR-125 explicit local name reconciliation against native identity.

No remote mutation, implicit adoption, credential resolution or settings
rewrite occurs. The independently authorized caller supplies current
provider verification and complete relevant intent/scope evidence.
"""

from contextlib import ExitStack
from dataclasses import dataclass
from typing import Callable

from noctis_lorica.coordinated_names import NameClaim
from noctis_lorica.coordination import Coordinator, LockKey
from noctis_lorica.name_allocation import select_explicit_name
from noctis_lorica.project_registry import ConsumerBinding, ProjectRecord
from noctis_lorica.registry_mutation import (
    NameReconciliationCommand, RegistryMutationError, RegistryWriter, check_name_reconciliation,
)
from noctis_lorica.registry_reader import MAX_PROJECTS, RegistrySnapshot


@dataclass(frozen=True, slots=True, repr=False)
class ReconciliationDestination:
    """Represent an exact bound native project and trusted read-only verifier.

    The verifier runs under allocation and destination coordination but
    outside registry coordination. It must independently verify the exact
    current binding, requested name, ownership, and resolved related intent.
    """

    binding: ConsumerBinding
    verify: Callable[[ProjectRecord, NameReconciliationCommand], bool]

    def __post_init__(self) -> None:
        """Reject invalid or unbound destination collaborators."""
        if (type(self.binding) is not ConsumerBinding or self.binding.kind != "project"
                or not callable(self.verify)):
            raise RegistryMutationError("invalid reconciliation destination")


ReconciliationAuthorizer = Callable[
    [RegistrySnapshot, ProjectRecord, NameReconciliationCommand, tuple[NameClaim, ...]], bool
]


def _check(snapshot: RegistrySnapshot, record: ProjectRecord, command: NameReconciliationCommand,
           claims: tuple[NameClaim, ...], authorize: ReconciliationAuthorizer) -> None:
    """Recheck local reservations, pending claims and independent current authority.

    The supplied local authority verifies complete current configuration,
    including UUID-specific requested name, applicable destination scopes,
    name validity/equivalence, provider visibility, actor, relationship,
    source authority and relevant resolved provisioning/operation intent.
    No remote work or nested locks are permitted inside registry coordination.

    :param snapshot: Complete current coordinated registry.
    :param record: Exact expected active project.
    :param command: Explicit request and native identity.
    :param claims: Complete validated bootstrap declaration inventory.
    :param authorize: Independent trusted local authority.
    :raises ApplicationError: Stale, conflicting or denied request.
    """
    check_name_reconciliation(snapshot, record, command)
    reserved = {source for item in snapshot.records for source in (item.source, *item.historical_sources)}
    select_explicit_name(command.target, occupied=tuple(
        claim.name for claim in claims if claim.source not in reserved
    ))
    try:
        allowed = authorize(snapshot, record, command, claims)
    except Exception:
        raise RegistryMutationError("name reconciliation authority unavailable") from None
    if allowed is not True:
        raise RegistryMutationError("name reconciliation not authorized")


def reconcile_project_name(
    command: NameReconciliationCommand, *, destinations: tuple[ReconciliationDestination, ...],
    claims: tuple[NameClaim, ...], writer: RegistryWriter, coordinator: Coordinator,
    timeout_seconds: float, authorize: ReconciliationAuthorizer,
) -> ProjectRecord:
    """Reconcile one local allocation to an already verified native destination name.

    Require an independently authorized exact request, including every
    applicable current native project association. Unbound destinations,
    unresolved relevant operations and missing scope evidence must be
    denied by trusted composition. Neither a name match nor configuration
    alone establishes ownership. A provider-side rename, if needed, is
    a separate operation and must already be independently reconciled.

    Acquire name-allocation then destination-project locks in instance order,
    then brief registry transactions. Writer and coordinator must refer to
    the same independently verified root. Never invoke inside another lock
    scope. No provider call occurs under registry coordination. Compare the
    complete snapshot and repeat local authority before publishing one
    record. Return success only after all lock scopes exit normally.
    Publication uncertainty requires reconciliation, not automatic retry.

    :param command: Exact previous and requested name, project and bindings.
    :param destinations: Complete applicable trusted read-only verifiers.
    :param claims: Complete validated current bootstrap preferred-name claims.
    :param writer: Coordinated initialized registry writer.
    :param coordinator: Exclusive coordinator for the same root.
    :param timeout_seconds: Contention budget per lock, not a whole deadline.
    :param authorize: Trusted local current authority, exactly True to allow.
    :returns: Updated project with existing bindings and retired-name audit.
    :raises ApplicationError: Conflict, failed verification, denial or uncertain publication.
    """
    if (type(command) is not NameReconciliationCommand or type(destinations) is not tuple
            or any(type(item) is not ReconciliationDestination for item in destinations)
            or len(destinations) != len(command.bindings)
            or {item.binding for item in destinations} != set(command.bindings)
            or type(claims) is not tuple or len(claims) > MAX_PROJECTS
            or any(type(item) is not NameClaim for item in claims)
            or len({item.source for item in claims}) != len(claims)
            or not callable(authorize)):
        raise RegistryMutationError("invalid name reconciliation inputs")
    ordered = sorted(destinations, key=lambda item: item.binding.consumer_instance_id)
    with ExitStack() as locks:
        locks.enter_context(coordinator.acquire(LockKey("name-allocation"), timeout_seconds=timeout_seconds))
        for destination in ordered:
            key = LockKey("destination-project", (destination.binding.consumer_instance_id, command.project_id))
            locks.enter_context(coordinator.acquire(key, timeout_seconds=timeout_seconds))
        with writer.transaction() as transaction:
            snapshot = transaction.snapshot
            record = snapshot.by_id(command.project_id)
            if record is None:
                raise RegistryMutationError("name reconciliation project not found")
            _check(snapshot, record, command, claims, authorize)
        for destination in ordered:
            try:
                verified = destination.verify(record, command)
            except Exception:
                raise RegistryMutationError("native name verification requires reconciliation") from None
            if verified is not True:
                raise RegistryMutationError("native name verification requires reconciliation")
        with writer.transaction() as transaction:
            current = transaction.snapshot
            if current != snapshot or current.record_sizes != snapshot.record_sizes:
                raise RegistryMutationError("registry changed during name reconciliation")

            def permitted(observed, owner, request):
                """Recheck all current local policy at the mutation boundary."""
                _check(observed, owner, request, claims, authorize)
                return True

            replacement = transaction.reconcile_name(record, command, authorize=permitted)
    return replacement
