"""Coordinate single-record registry mutations under ADR-067.

This is a persistence boundary for already authorized application decisions.
It does not initialize missing storage, allocate destination names remotely,
create project settings, or perform remote migration operations.
"""

import json
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Callable, ContextManager, Iterator, Protocol

from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.name_allocation import select_explicit_name
from noctis_lorica.project_registry import (
    LIFECYCLE_TRANSITIONS, LifecycleEvent, ProjectRecord, SourceBinding, SourceMetadata,
    ConsumerBinding, NameReconciliationEvent, SourceMigrationEvent,
    _identifier, _text, _uuid, new_project_id,
    validate_registry_records,
)
from noctis_lorica.record_publication import IndeterminatePublicationError, publish_record
from noctis_lorica.registry_reader import (
    MAX_PROJECTS, MAX_RECORD_BYTES, MAX_REGISTRY_BYTES, JsonRegistryReader, RegistrySnapshot,
)
from noctis_lorica.storage_preflight import StorageIdentity


class RegistryMutationError(ApplicationError):
    """Indicate an invalid, stale or out-of-scope registry mutation."""


@dataclass(frozen=True, slots=True, repr=False)
class LifecycleCommand:
    """Describe one explicit, target-bound administrative lifecycle request.

    This is a request, not proof of authorization. The trusted composition
    boundary supplies the actor identity and independently checks permission.
    """

    deployment_id: str
    project_id: str
    action: str
    actor: str
    reason: str

    def __post_init__(self) -> None:
        """Require a valid target, explicit action and bounded audit metadata."""
        _identifier(self.deployment_id)
        _uuid(self.project_id)
        if self.action not in ("archive", "restore", "delete"):
            raise RegistryMutationError("invalid lifecycle command")
        _text(self.actor)
        _text(self.reason)


# Trusted, current policy check. No default allow or caller Boolean bypass.
LifecycleAuthorizer = Callable[[ProjectRecord, LifecycleCommand], bool]


@dataclass(frozen=True, slots=True, repr=False)
class SourceMigrationCommand:
    """Request an explicit, target-bound migration, not a grant.

    The expected previous binding prevents accidental replay or substitution.
    The trusted composition boundary establishes administrative identity.
    """

    deployment_id: str
    project_id: str
    previous: SourceBinding
    target: SourceBinding
    actor: str
    reason: str

    def __post_init__(self) -> None:
        """Require an exact project, distinct bindings and explicit audit fields.

        :raises ApplicationError: Invalid migration request.
        """
        _identifier(self.deployment_id)
        _uuid(self.project_id)
        _text(self.actor)
        _text(self.reason)
        if (type(self.previous) is not SourceBinding or type(self.target) is not SourceBinding
                or self.previous == self.target):
            raise RegistryMutationError("invalid source migration command")


SourceMigrationAuthorizer = Callable[[ProjectRecord, SourceMigrationCommand, SourceMetadata], bool]


@dataclass(frozen=True, slots=True, repr=False)
class NameReconciliationCommand:
    """Request one exact local name change, not a grant or remote rename.

    Bind the request to the project UUID, former name and all independently
    selected native project associations. An actor string is not authority.
    """

    deployment_id: str
    project_id: str
    previous: str
    target: str
    bindings: tuple[ConsumerBinding, ...]
    actor: str
    reason: str

    def __post_init__(self) -> None:
        """Reject malformed, unchanged or incompletely scoped commands."""
        _identifier(self.deployment_id)
        _uuid(self.project_id)
        for value in (self.previous, self.target, self.actor, self.reason):
            _text(value)
        if (self.previous == self.target or type(self.bindings) is not tuple or not self.bindings
                or len(self.bindings) > 128
                or any(type(item) is not ConsumerBinding or item.kind != "project" for item in self.bindings)
                or len({item.consumer_instance_id for item in self.bindings}) != len(self.bindings)):
            raise RegistryMutationError("invalid name reconciliation command")


NameReconciliationAuthorizer = Callable[[RegistrySnapshot, ProjectRecord, NameReconciliationCommand], bool]


def check_name_reconciliation(snapshot: RegistrySnapshot, record: ProjectRecord,
                              command: NameReconciliationCommand) -> None:
    """Validate the exact active owner and every local reservation.

    :param snapshot: Complete coordinated current registry.
    :param record: Expected full current record.
    :param command: Exact independently requested change and native associations.
    :raises ApplicationError: Stale, ineligible or conflicting request.
    """
    if (type(record) is not ProjectRecord or type(command) is not NameReconciliationCommand
            or command.project_id != record.project_id or command.deployment_id != record.deployment_id
            or command.previous != record.allocated_name or record.lifecycle != "active"
            or record.initialization_state == "pending"
            or snapshot.by_id(record.project_id) != record
            or set(command.bindings) != {item for item in record.consumer_bindings if item.kind == "project"}
            or any(item.consumer_instance_id not in {binding.consumer_instance_id for binding in command.bindings}
                   for item in record.consumer_bindings)):
        raise RegistryMutationError("stale or ineligible name reconciliation target")
    previous = snapshot.name_reservations(command.previous)
    if len(previous) != 1 or previous[0].historical or previous[0].record != record:
        raise RegistryMutationError("ambiguous current name reservation")
    select_explicit_name(command.target, occupied=snapshot.occupied_names)
    for binding in command.bindings:
        matches = snapshot.consumer_reservations(*binding.reservation)
        if len(matches) != 1 or matches[0].historical or matches[0].record != record:
            raise RegistryMutationError("ambiguous native destination reservation")


# Trusted local authorization; no network or nested registry coordination.
InitializationAuthorizer = Callable[[RegistrySnapshot, ProjectRecord], bool]


class RegistryMutation(Protocol):
    """One lock-scoped starting snapshot and at most one mutation attempt."""

    @property
    def snapshot(self) -> RegistrySnapshot:
        """Return the validated starting snapshot while the scope is active."""
        ...

    def register(self, source: SourceBinding, metadata: SourceMetadata, allocated_name: str) -> ProjectRecord:
        """Reserve one new identity or return its existing source owner."""
        ...

    def register_pending(self, source: SourceBinding, metadata: SourceMetadata, allocated_name: str, *,
                         authorize: InitializationAuthorizer) -> ProjectRecord:
        """Reserve a new project together with its durable initialization obligation."""
        ...

    def complete_initialization(self, expected: ProjectRecord, *,
                                authorize: InitializationAuthorizer) -> ProjectRecord:
        """Publish completion only after independently verified settings."""
        ...

    def update(self, expected: ProjectRecord, replacement: ProjectRecord) -> ProjectRecord:
        """Replace one unchanged expected record within protected-field policy."""
        ...

    def transition(self, expected: ProjectRecord, command: LifecycleCommand, *,
                   authorize: LifecycleAuthorizer) -> ProjectRecord:
        """Apply an independently authorized, audited lifecycle change."""
        ...


    def migrate_source(self, expected: ProjectRecord, command: SourceMigrationCommand,
                       metadata: SourceMetadata, *, authorize: SourceMigrationAuthorizer) -> ProjectRecord:
        """Publish an independently authorized binding migration and audit event."""
        ...


    def reconcile_name(self, expected: ProjectRecord, command: NameReconciliationCommand, *,
                       authorize: NameReconciliationAuthorizer) -> ProjectRecord:
        """Publish an independently authorized name change and audit event."""
        ...


class RegistryWriter(Protocol):
    """Application-owned coordinated registry mutation port."""

    def transaction(self) -> ContextManager[RegistryMutation]:
        """Hold registry coordination through one mutation scope."""
        ...


def _encode(record: ProjectRecord) -> bytes:
    """Serialize a closed versioned record after structural disclosure checks.

    :param record: Validated domain value.
    :returns: Deterministic ASCII-escaped UTF-8 JSON bytes.
    :raises ApplicationError: Recognized credential disclosure or excessive size.
    """
    document = asdict(record)
    for key in ("consumer_bindings", "historical_sources", "historical_consumers", "historical_names"):
        document[key] = list(document[key])
    if record.schema_version == 1:
        del document["lifecycle_history"]
    else:
        document["lifecycle_history"] = list(document["lifecycle_history"])
    if record.schema_version < 3:
        del document["source_migration_history"]
    else:
        document["source_migration_history"] = list(document["source_migration_history"])
    if record.schema_version < 4:
        del document["name_reconciliation_history"]
    else:
        events = list(document["name_reconciliation_history"])
        for event in events:
            event["bindings"] = list(event["bindings"])
        document["name_reconciliation_history"] = events
    if record.schema_version < 5:
        del document["initialization_state"]
    guard_nonsecret_json(document)
    data = json.dumps(document, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_RECORD_BYTES:
        raise RegistryMutationError("registry record exceeds byte limit")
    return data


class _Transaction:
    """Hold a starting snapshot inside a cooperative exclusive lock scope.

    This object is valid only during its owner's context and is not a security
    capability. Callers must not fork, share it across threads, or catch and
    retry an uncertain mutation inside the same scope.
    """

    def __init__(self, identity: StorageIdentity, reader: JsonRegistryReader,
                 snapshot: RegistrySnapshot, mode: int):
        """Retain already validated starting state and publication policy."""
        self._identity = identity
        self._reader = reader
        self._snapshot = snapshot
        self._mode = mode
        self._active = True
        self._attempted = False

    @property
    def snapshot(self) -> RegistrySnapshot:
        """Return the immutable starting inventory only while the scope is active."""
        if not self._active:
            raise RegistryMutationError("registry mutation scope closed")
        return self._snapshot

    def close(self) -> None:
        """Invalidate this scope before the coordinator releases ownership."""
        self._active = False

    def _begin(self) -> RegistrySnapshot:
        """Consume the single attempt, including a rejected or no-op mutation."""
        snapshot = self.snapshot
        if self._attempted:
            raise RegistryMutationError("registry mutation scope already used")
        self._attempted = True
        return snapshot

    def register(self, source: SourceBinding, metadata: SourceMetadata, allocated_name: str) -> ProjectRecord:
        """Return an existing current source owner or publish a new active record.

        An existing owner, including a tombstone, retains all persisted fields.
        A differing name or observation is not an implicit reconciliation.
        The caller must authorize registration and validate destination naming.

        :param source: Independently validated current native source identity.
        :param metadata: Validated observed source metadata.
        :param allocated_name: Exact caller-selected name candidate.
        :returns: Existing owner or locally published new project record.
        :raises ApplicationError: Invalid input, conflict or publication failure.
        """
        return self._register(source, metadata, allocated_name, pending_authorizer=None)

    def register_pending(self, source: SourceBinding, metadata: SourceMetadata, allocated_name: str, *,
                         authorize: InitializationAuthorizer) -> ProjectRecord:
        """Publish an exact new UUID/name and pending initialization in one record.

        The trusted local callback checks independent first-use authority and
        absence of prior settings/staging for the new UUID before publication.
        An existing current owner is retained, never implicitly upgraded.

        :param source: Independently admitted native source.
        :param metadata: Validated source observation.
        :param allocated_name: Exact selected allocation candidate.
        :param authorize: Independent current local first-use authorizer.
        :returns: Existing owner or durable new pending registration.
        """
        if not callable(authorize):
            raise RegistryMutationError("missing pending registration authority")
        return self._register(source, metadata, allocated_name, pending_authorizer=authorize)

    def _register(self, source: SourceBinding, metadata: SourceMetadata, allocated_name: str, *,
                  pending_authorizer: InitializationAuthorizer | None) -> ProjectRecord:
        """Publish a legacy reservation or a managed pending registration."""
        snapshot = self._begin()
        if type(source) is not SourceBinding or type(metadata) is not SourceMetadata:
            raise RegistryMutationError("invalid registration input")
        _text(allocated_name)
        existing = snapshot.by_source(source)
        if existing is not None:
            return existing
        if snapshot.source_reservations(source):
            raise RegistryMutationError("source has a historical reservation")
        select_explicit_name(allocated_name, occupied=snapshot.occupied_names)
        record = ProjectRecord(
            1 if pending_authorizer is None else 5, self._identity.deployment_id,
            new_project_id(), source, metadata, allocated_name, "active", (), (), (), (),
            initialization_state=None if pending_authorizer is None else "pending",
        )
        if pending_authorizer is not None:
            try:
                allowed = pending_authorizer(snapshot, record)
            except Exception:
                raise RegistryMutationError("pending registration authority unavailable") from None
            if allowed is not True:
                raise RegistryMutationError("pending registration denied")
        self._publish(record, previous=None)
        return record

    def complete_initialization(self, expected: ProjectRecord, *,
                                authorize: InitializationAuthorizer) -> ProjectRecord:
        """Complete the exact active pending record after current local verification.

        The caller must retain applicable coordination and independently
        corroborate protected UUID-keyed settings. No missing-state repair
        or legacy upgrade is inferred by this persistence operation.

        :param expected: Exact prior active managed pending record.
        :param authorize: Trusted local current authority and settings check.
        :returns: Published complete record after normal scope exit.
        :raises ApplicationError: Stale, ineligible, denied or uncertain mutation.
        """
        snapshot = self._begin()
        if (type(expected) is not ProjectRecord or expected.schema_version != 5
                or expected.initialization_state != "pending" or expected.lifecycle != "active"
                or snapshot.by_id(expected.project_id) != expected):
            raise RegistryMutationError("invalid pending initialization target")
        try:
            allowed = authorize(snapshot, expected)
        except Exception:
            raise RegistryMutationError("initialization completion authority unavailable") from None
        if allowed is not True:
            raise RegistryMutationError("initialization completion denied")
        replacement = replace(expected, initialization_state="complete")
        self._publish(replacement, previous=expected)
        return replacement

    def update(self, expected: ProjectRecord, replacement: ProjectRecord) -> ProjectRecord:
        """Compare the full prior value and update permitted fields only.

        Keep UUID, deployment, source, name, lifecycle and all historical
        reservations unchanged. Existing consumer bindings may not be removed,
        reordered or replaced; new bindings may be appended by an authorized
        caller. Tombstones are immutable. Later audited workflows require
        reviewed extensions rather than bypassing these protections.

        :param expected: Previously observed complete record, for stale detection.
        :param replacement: Validated candidate for that same project.
        :returns: Locally published replacement, or unchanged value on equality.
        :raises ApplicationError: Stale, prohibited or conflicting replacement.
        """
        snapshot = self._begin()
        if type(expected) is not ProjectRecord or type(replacement) is not ProjectRecord:
            raise RegistryMutationError("invalid registry update input")
        if snapshot.by_id(expected.project_id) != expected:
            raise RegistryMutationError("stale or missing registry record")
        if expected == replacement:
            return expected
        protected = ("schema_version", "deployment_id", "project_id", "source", "allocated_name",
                     "lifecycle", "historical_sources", "historical_consumers", "historical_names",
                     "lifecycle_history", "source_migration_history", "name_reconciliation_history", "initialization_state")
        if (expected.lifecycle == "deleted"
                or any(getattr(expected, key) != getattr(replacement, key) for key in protected)
                or replacement.consumer_bindings[:len(expected.consumer_bindings)] != expected.consumer_bindings):
            raise RegistryMutationError("registry update changes protected fields")
        self._publish(replacement, previous=expected)
        return replacement

    def transition(self, expected: ProjectRecord, command: LifecycleCommand, *,
                   authorize: LifecycleAuthorizer) -> ProjectRecord:
        """Apply a target-bound lifecycle command after current authorization.

        Authorization runs under registry coordination, including for repeated
        archive/delete requests. These repetitions are no-ops, not new events.
        A changed state and its audit event are published in the same record.
        The trusted caller supplies the actor and policy, not a CLI assertion.

        :param expected: Complete previously observed project record.
        :param command: Explicit deployment/project/action/actor/reason request.
        :param authorize: Trusted current policy check, returning exactly True to allow.
        :returns: Published record, or unchanged record for an authorized no-op.
        :raises ApplicationError: Stale target, denial, invalid transition or publication failure.
        """
        snapshot = self._begin()
        if (type(expected) is not ProjectRecord or type(command) is not LifecycleCommand
                or command.project_id != expected.project_id
                or command.deployment_id != expected.deployment_id
                or snapshot.by_id(expected.project_id) != expected):
            raise RegistryMutationError("stale or mismatched lifecycle target")
        try:
            allowed = authorize(expected, command)
        except Exception:
            raise RegistryMutationError("lifecycle authorization unavailable") from None
        if allowed is not True:
            raise RegistryMutationError("lifecycle authorization denied")
        if (expected.lifecycle, command.action) in (("archived", "archive"), ("deleted", "delete")):
            return expected
        target = LIFECYCLE_TRANSITIONS.get((expected.lifecycle, command.action))
        if target is None:
            raise RegistryMutationError("invalid lifecycle transition")
        timestamp = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
        event = LifecycleEvent(command.action, expected.lifecycle, target, command.actor, command.reason, timestamp)
        replacement = replace(expected, schema_version=max(2, expected.schema_version), lifecycle=target,
                              lifecycle_history=expected.lifecycle_history + (event,))
        self._publish(replacement, previous=expected)
        return replacement

    def migrate_source(self, expected: ProjectRecord, command: SourceMigrationCommand,
                       metadata: SourceMetadata, *, authorize: SourceMigrationAuthorizer) -> ProjectRecord:
        """Publish one explicit migration with reservation and history preservation.

        This persistence boundary requires independent current administrative
        and destination-source authorization, not simply a matching path.
        The authorizer is called under coordination; it must not perform
        remote I/O or acquire nested registry locks.

        :param expected: Complete expected current record.
        :param command: Exact previous and target bindings, actor and reason.
        :param metadata: Independently verified current target metadata.
        :param authorize: Trusted exact-target authorization callback.
        :returns: Published version-three record.
        :raises ApplicationError: Stale, inactive, reserved, denied or failed mutation.
        """
        snapshot = self._begin()
        if (type(expected) is not ProjectRecord or type(command) is not SourceMigrationCommand
                or type(metadata) is not SourceMetadata
                or command.deployment_id != expected.deployment_id
                or command.project_id != expected.project_id or command.previous != expected.source
                or snapshot.by_id(expected.project_id) != expected or expected.lifecycle != "active"
                or expected.initialization_state == "pending"):
            raise RegistryMutationError("stale or ineligible source migration target")
        if snapshot.source_reservations(command.target):
            raise RegistryMutationError("source migration target is reserved")
        try:
            allowed = authorize(expected, command, metadata)
        except Exception:
            raise RegistryMutationError("source migration authorization unavailable") from None
        if allowed is not True:
            raise RegistryMutationError("source migration authorization denied")
        timestamp = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
        event = SourceMigrationEvent(expected.source, command.target, command.actor, command.reason, timestamp)
        replacement = replace(
            expected, schema_version=max(3, expected.schema_version), source=command.target, metadata=metadata,
            historical_sources=expected.historical_sources + (expected.source,),
            source_migration_history=expected.source_migration_history + (event,),
        )
        self._publish(replacement, previous=expected)
        return replacement

    def reconcile_name(self, expected: ProjectRecord, command: NameReconciliationCommand, *,
                       authorize: NameReconciliationAuthorizer) -> ProjectRecord:
        """Publish the name, retired reservation and audit event atomically.

        The caller holds the ADR-125 allocation and destination locks and
        supplies independent current native verification and authorization.
        The local callback must not perform remote I/O or acquire locks.

        :param expected: Complete expected active registry owner.
        :param command: Exact explicit reconciliation request.
        :param authorize: Trusted local current authority, exactly True to permit.
        :returns: Observed published record; success requires normal scope exit.
        :raises ApplicationError: Conflict, denial, stale evidence or uncertain publication.
        """
        snapshot = self._begin()
        check_name_reconciliation(snapshot, expected, command)
        try:
            allowed = authorize(snapshot, expected, command)
        except Exception:
            raise RegistryMutationError("name reconciliation authorization unavailable") from None
        if allowed is not True:
            raise RegistryMutationError("name reconciliation authorization denied")
        timestamp = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
        event = NameReconciliationEvent(
            command.previous, command.target,
            tuple(sorted(command.bindings, key=lambda item: item.consumer_instance_id)),
            command.actor, command.reason, timestamp,
        )
        replacement = replace(
            expected, schema_version=max(4, expected.schema_version), allocated_name=command.target,
            historical_names=expected.historical_names + (expected.allocated_name,),
            name_reconciliation_history=expected.name_reconciliation_history + (event,),
        )
        self._publish(replacement, previous=expected)
        return replacement

    def _publish(self, record: ProjectRecord, *, previous: ProjectRecord | None) -> None:
        """Check full uniqueness and reader limits, publish one record, then read back.

        The starting snapshot is refreshed before publication to detect changes
        by noncooperating actors where observable. This is not filesystem CAS.
        Failures after publication are indeterminate; do not assume rollback.
        """
        snapshot = self.snapshot
        data = _encode(record)
        records = snapshot.records + (record,) if previous is None else tuple(
            record if item.project_id == previous.project_id else item for item in snapshot.records
        )
        records = tuple(sorted(records, key=lambda item: item.project_id))
        validate_registry_records(records, deployment_id=self._identity.deployment_id)
        sizes = dict(zip((item.project_id for item in snapshot.records), snapshot.record_sizes, strict=True))
        sizes[record.project_id] = len(data)
        if len(records) > MAX_PROJECTS or sum(sizes.values()) > MAX_REGISTRY_BYTES:
            raise RegistryMutationError("registry inventory exceeds limits")
        fresh = self._reader.read()
        if fresh.records != snapshot.records or fresh.record_sizes != snapshot.record_sizes:
            raise RegistryMutationError("registry changed during mutation scope")
        publish_record(self._identity, f"registry/projects/{record.project_id}.json", data,
                       allow_missing=previous is None, mode=self._mode)
        try:
            observed = self._reader.read()
            if observed.records != records or observed.record_sizes != tuple(sizes[item.project_id] for item in records):
                raise RegistryMutationError("registry readback mismatch")
        except Exception:
            raise IndeterminatePublicationError("registry publication outcome uncertain") from None


class JsonRegistryWriter:
    """Compose the existing reader, filesystem coordinator and publisher.

    Require an already initialized registry with independently retained identity.
    No missing directory or marker is created by this adapter. Successful use
    requires verified filesystem locking, trusted layout and cooperative access.
    """

    def __init__(self, identity: StorageIdentity, *, registry_id: str,
                 timeout_seconds: float, mode: int = 0o600):
        """Retain expected identity and explicit local publication settings.

        :param identity: Trusted local storage observation.
        :param registry_id: Independent expected initialized registry UUID.
        :param timeout_seconds: Explicit coordination contention budget.
        :param mode: New record mode, 0600, 0640 or 0660.
        :raises ApplicationError: Invalid expected identity or mode.
        """
        if registry_id is None or type(mode) is not int or mode not in (0o600, 0o640, 0o660):
            raise RegistryMutationError("invalid registry writer configuration")
        self._identity = identity
        self._reader = JsonRegistryReader(identity, registry_id=registry_id)
        self._coordinator = FilesystemCoordinator(identity)
        self._timeout = timeout_seconds
        self._mode = mode

    @contextmanager
    def transaction(self) -> Iterator[RegistryMutation]:
        """Acquire the deployment-wide registry lock before reading any records.

        :yields: Active one-attempt scope; invalid after context exit.
        :raises ApplicationError: Coordination, validation or publication failure.

        Treat a result as successful only after normal context exit. A later
        body or release failure does not undo a published record. Reconcile
        uncertain outcomes under coordination before retrying.
        """
        with self._coordinator.acquire(LockKey("registry"), timeout_seconds=self._timeout):
            transaction = _Transaction(self._identity, self._reader, self._reader.read(), self._mode)
            try:
                yield transaction
            finally:
                transaction.close()
