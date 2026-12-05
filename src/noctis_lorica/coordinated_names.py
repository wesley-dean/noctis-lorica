"""Coordinate new name reservation without treating destination names as identity.

ADR-124 separates the serialized allocation boundary, read-only destination
observations and short single-record registry mutation scopes. Trusted
composition owns current source, configuration, destination and read authority.
"""

from dataclasses import dataclass
from typing import Callable, Literal, Protocol

from noctis_lorica.coordination import Coordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.name_allocation import select_automatic_name, select_explicit_name
from noctis_lorica.project_registry import (
    ConsumerBinding, ProjectRecord, SourceBinding, SourceMetadata, _identifier,
)
from noctis_lorica.registry_mutation import RegistryMutation, RegistryWriter
from noctis_lorica.registry_reader import MAX_PROJECTS, RegistrySnapshot

# Bound distinct remote candidates per source; the selected candidate is
# observed a second time. The caller also owns a whole-operation deadline.
MAX_REMOTE_CANDIDATES = 128
MAX_DESTINATIONS = 128


class CoordinatedNameError(ApplicationError):
    """Indicate denied, stale or unresolved allocation without raw diagnostics."""


class NameReservationConflict(CoordinatedNameError):
    """Identify a definite explicit remote-name conflict before any reservation."""


class OccupancyObservation(Protocol):
    """Read-only consumer occupancy result compatible with ADR-108.

    A name-only observation cannot contain an association. Only a complete
    missing or occupied result is usable; every other result is unresolved.
    """

    @property
    def status(self) -> Literal["missing", "occupied", "bound", "ambiguous"]:
        """Return the bounded observation disposition."""
        ...

    @property
    def binding(self) -> ConsumerBinding | None:
        """Return no binding for name-only observations."""
        ...

    @property
    def reason(self) -> str | None:
        """Return a fixed ambiguity reason, not a remote response."""
        ...


@dataclass(frozen=True, slots=True, repr=False)
class NameDestination:
    """Represent one independently selected, authorized consumer read port.

    The read collaborator must implement complete bounded occupancy for
    the exact candidate, with current endpoint/query/credential authority.
    A DefectDojoLookup.product_occupancy method or a scoped per-query
    wrapper can supply this port; no destination is selected implicitly.
    """

    consumer_instance_id: str
    read: Callable[[str], OccupancyObservation]

    def __post_init__(self) -> None:
        """Validate the local instance identity and callable shape."""
        _identifier(self.consumer_instance_id)
        if not callable(self.read):
            raise CoordinatedNameError("invalid destination occupancy port")


@dataclass(frozen=True, slots=True, repr=False)
class NameClaim:
    """Represent one validated bootstrap preferred-name declaration.

    The complete supplied declaration inventory includes sources outside the
    submitted batch. Existing and historical sources have no fresh claim.
    This value is neither a current authorization nor a persistent record.
    """

    source: SourceBinding
    name: str

    def __post_init__(self) -> None:
        """Validate the exact source and opaque preferred-name grammar."""
        if type(self.source) is not SourceBinding:
            raise CoordinatedNameError("invalid preferred name source")
        select_explicit_name(self.name, occupied=())


@dataclass(frozen=True, slots=True, repr=False)
class AllocationRequest:
    """Describe one admitted source and its explicitly selected destinations.

    Metadata is an observation, not identity or eligibility. A new source
    requires at least one destination in this use case; an existing owner
    can be observed without destination reads.
    """

    source: SourceBinding
    metadata: SourceMetadata
    destinations: tuple[NameDestination, ...]

    def __post_init__(self) -> None:
        """Reject malformed requests and duplicate destination scopes."""
        if (type(self.source) is not SourceBinding or type(self.metadata) is not SourceMetadata
                or type(self.destinations) is not tuple
                or len(self.destinations) > MAX_DESTINATIONS
                or any(type(item) is not NameDestination for item in self.destinations)):
            raise CoordinatedNameError("invalid name allocation request")
        instances = {item.consumer_instance_id for item in self.destinations}
        if len(instances) != len(self.destinations):
            raise CoordinatedNameError("duplicate destination occupancy scope")


# This trusted local predicate must verify the current source admission,
# exact candidate, complete claims and destinations, destination visibility,
# collation (including all local reservations), syntax and current permission.
# No network, remote work or nested lock acquisition is permitted.
AllocationAuthorizer = Callable[
    [RegistrySnapshot, AllocationRequest, str, tuple[NameClaim, ...]], bool
]


def _authorize(authorize: AllocationAuthorizer, snapshot: RegistrySnapshot,
               request: AllocationRequest, name: str, claims: tuple[NameClaim, ...]) -> None:
    """Require independent current authority, using only bounded local inputs."""
    try:
        allowed = authorize(snapshot, request, name, claims)
    except Exception:
        raise CoordinatedNameError("name allocation authority unavailable") from None
    if allowed is not True:
        raise CoordinatedNameError("name allocation not authorized")


def _observe(snapshot: RegistrySnapshot, request: AllocationRequest, name: str,
             claims: tuple[NameClaim, ...], authorize: AllocationAuthorizer) -> bool:
    """Observe every selected destination outside registry coordination.

    Ambiguity in any destination blocks allocation even when another reports
    occupied. No native identity is extracted and no lookup failure is
    interpreted as absence.

    :param snapshot: Last coordinated inventory for the local authority check.
    :param request: Exact source and destination selection.
    :param name: Candidate exact spelling.
    :param claims: Complete supplied bootstrap declaration inventory.
    :param authorize: Independent bounded local policy predicate.
    :returns: True if at least one destination is positively occupied.
    :raises CoordinatedNameError: Denied, malformed or ambiguous observation.
    """
    occupied = False
    for destination in sorted(request.destinations, key=lambda item: item.consumer_instance_id):
        _authorize(authorize, snapshot, request, name, claims)
        try:
            result = destination.read(name)
            status, binding, reason = result.status, result.binding, result.reason
        except Exception:
            raise CoordinatedNameError("destination occupancy requires reconciliation") from None
        if (type(status) is not str or status not in ("missing", "occupied")
                or binding is not None or reason is not None):
            raise CoordinatedNameError("destination occupancy requires reconciliation")
        occupied = occupied or status == "occupied"
    return occupied


def _reserve_one(writer: RegistryWriter, request: AllocationRequest,
                 claims: tuple[NameClaim, ...], authorize: AllocationAuthorizer, *,
                 reserve: Callable[[RegistryMutation, AllocationRequest, str], ProjectRecord] | None = None,
                 ) -> ProjectRecord:
    """Select and reserve one candidate under the enclosing allocation lock.

    Retain existing owners unchanged. On new registration, protect pending
    claims before checking remote candidates, reobserve the selected name,
    and compare the complete local starting snapshot before publication.
    A changed observation is not an instruction to retry or rename.

    :param writer: Coordinated registry port for the selected root.
    :param request: One admitted source and its selected destinations.
    :param claims: Complete supplied bootstrap declaration inventory.
    :param authorize: Independent current local authority predicate.
    :param reserve: Internal exact-candidate publication collaborator, or legacy register.
    :returns: Existing or newly reserved registry record after normal release.
    :raises ApplicationError: Conflict, ambiguity, denial or storage failure.
    """
    with writer.transaction() as mutation:
        snapshot = mutation.snapshot
        existing = snapshot.by_source(request.source)
        if existing is not None:
            return existing
        if snapshot.source_reservations(request.source):
            raise CoordinatedNameError("source has a historical reservation")

    if not request.destinations:
        raise CoordinatedNameError("new name allocation requires destination occupancy")

    reserved_sources = {
        source for record in snapshot.records for source in (record.source, *record.historical_sources)
    }
    requested = next((claim.name for claim in claims if claim.source == request.source), None)
    occupied = snapshot.occupied_names + tuple(
        claim.name for claim in claims
        if claim.source != request.source and claim.source not in reserved_sources
    )
    for _ in range(MAX_REMOTE_CANDIDATES):
        if requested is None:
            candidate = select_automatic_name(request.metadata.name, occupied=occupied)
        else:
            candidate = select_explicit_name(requested, occupied=occupied)
        if _observe(snapshot, request, candidate, claims, authorize):
            if requested is not None:
                raise NameReservationConflict("explicit name conflicts with destination occupancy")
            occupied += (candidate,)
            continue
        # A second bounded observation detects some intervening external changes,
        # but cannot establish an atomic reservation in an independent provider.
        if _observe(snapshot, request, candidate, claims, authorize):
            raise CoordinatedNameError("destination occupancy changed; reconciliation required")
        with writer.transaction() as mutation:
            current = mutation.snapshot
            if current != snapshot or current.record_sizes != snapshot.record_sizes:
                raise CoordinatedNameError("registry changed; name allocation requires reconciliation")
            _authorize(authorize, current, request, candidate, claims)
            record = (mutation.register(request.source, request.metadata, candidate)
                      if reserve is None else reserve(mutation, request, candidate))
        return record
    raise CoordinatedNameError("remote name candidate budget exhausted")


def allocate_project_names(
    requests: tuple[AllocationRequest, ...], *, claims: tuple[NameClaim, ...],
    writer: RegistryWriter, coordinator: Coordinator, timeout_seconds: float,
    authorize: AllocationAuthorizer,
) -> tuple[ProjectRecord, ...]:
    """Reserve names in stable installation/native-ID order under ADR-124.

    Acquire the deployment-wide name-allocation lock before any brief
    registry transaction. The writer and coordinator must refer to the
    same independently expected protected deployment/storage/registry.
    Never call from inside registry coordination. No destination read
    occurs under the registry lock. The caller owns a whole-operation
    deadline, complete current bootstrap declarations, source observations
    and independent current permission for all reads and new reservations.
    Authorizers use local evidence only and must revalidate current claims,
    name syntax, collation and sufficient provider visibility.

    The returned records are in source-key order. Each reservation is a
    separate durable mutation. A failure stops the batch; earlier records
    may already be durable and must be inspected, not rolled back or
    blindly repeated. No result is returned on failed outer lock release.
    No provider create/adopt, settings initialization, retry or rename occurs.

    :param requests: Complete submitted batch with unique stable source keys.
    :param claims: All validated bootstrap declarations, including outside batch.
    :param writer: Registry port for the independently selected initialized root.
    :param coordinator: Shared exclusive allocation coordinator for the same root.
    :param timeout_seconds: Explicit allocation lock contention budget.
    :param authorize: Independent current local source and naming authority.
    :returns: Preserved or newly reserved records after normal lock release.
    :raises ApplicationError: Invalid input, conflict, ambiguity or storage failure.
    """
    if (type(requests) is not tuple or len(requests) > MAX_PROJECTS
            or any(type(item) is not AllocationRequest for item in requests)
            or type(claims) is not tuple or len(claims) > MAX_PROJECTS
            or any(type(item) is not NameClaim for item in claims)
            or not callable(authorize)):
        raise CoordinatedNameError("invalid name allocation inputs")
    if (len({item.source for item in requests}) != len(requests)
            or len({item.source for item in claims}) != len(claims)):
        raise CoordinatedNameError("duplicate source in name allocation inputs")
    ordered = sorted(requests, key=lambda item: (item.source.forge_instance_id, item.source.native_id))
    with coordinator.acquire(LockKey("name-allocation"), timeout_seconds=timeout_seconds):
        records = tuple(_reserve_one(writer, request, claims, authorize) for request in ordered)
    return records
