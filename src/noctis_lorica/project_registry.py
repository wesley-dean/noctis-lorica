"""Define immutable project registry records and pure identity invariants.

ADR-060 refines ADR-012, ADR-013 and ADR-016. No filesystem, destination,
credential, authorization, migration or mutation operations occur here.
Validated snapshots are not evidence of durable identity continuity.
"""

import re
import unicodedata
from dataclasses import dataclass, fields
from datetime import datetime
from uuid import UUID, uuid4

from noctis_lorica.errors import ApplicationError


class RegistryValidationError(ApplicationError):
    """Indicate invalid registry data using fixed, non-reflecting diagnostics."""


def _text(value: object, limit: int = 1024) -> str:
    """Check opaque nonempty text without normalization or interpretation.

    :param value: Decoded metadata or native identity.
    :param limit: Maximum character count.
    :returns: Original text.
    :raises RegistryValidationError: Invalid text.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise RegistryValidationError("invalid registry text")
    return value


def _identifier(value: object) -> None:
    """Require the ADR-039 configured identifier grammar.

    :param value: Deployment or configured installation/instance identifier.
    :raises RegistryValidationError: Invalid identifier.
    """
    if re.fullmatch(r"[a-z0-9]+(?:[-._][a-z0-9]+)*", _text(value, 128)) is None:
        raise RegistryValidationError("invalid registry instance identifier")


def _uuid(value: object) -> None:
    """Require a canonical non-nil application UUID as in ADR-045.

    :param value: Application-owned identity string.
    :raises RegistryValidationError: Invalid UUID.
    """
    if not isinstance(value, str) or len(value) != 36:
        raise RegistryValidationError("invalid registry UUID")
    try:
        parsed = UUID(value)
    except ValueError:
        raise RegistryValidationError("invalid registry UUID") from None
    if str(parsed) != value or not parsed.int:
        raise RegistryValidationError("invalid registry UUID")


def new_project_id() -> str:
    """Generate a UUIDv4 candidate; allocation requires coordinated uniqueness checks.

    :returns: Canonical candidate UUID, not a registered identity.
    """
    return str(uuid4())


@dataclass(frozen=True, slots=True, repr=False)
class SourceBinding:
    """Identify a source by stable forge installation and opaque native ID.

    Accounts, names and paths do not participate in equality or reservation.
    """

    forge_instance_id: str
    native_id: str

    def __post_init__(self) -> None:
        """Reject malformed identifiers at construction.

        :raises RegistryValidationError: Invalid source identity.
        """
        _identifier(self.forge_instance_id)
        _text(self.native_id)


@dataclass(frozen=True, slots=True, repr=False)
class SourceMetadata:
    """Store replaceable observed source names separately from identity.

    Upstream archival is an observation, not application lifecycle or authority.
    No account, endpoint, checkout URL or credential is persisted here.
    """

    namespace: str
    name: str
    archived: bool

    def __post_init__(self) -> None:
        """Validate ADR-044 name components and the observed archive flag.

        :raises RegistryValidationError: Invalid source metadata.
        """
        namespace = _text(self.namespace)
        _text(self.name, 255)
        for component in (*namespace.split("/"), self.name):
            _text(component, 255)
            if component in (".", "..") or "/" in component or "\\" in component:
                raise RegistryValidationError("invalid registry source name")
        if type(self.archived) is not bool:
            raise RegistryValidationError("invalid observed archive flag")

    @property
    def canonical_path(self) -> str:
        """Return the observed repository path, not a local path or identity."""
        return f"{self.namespace}/{self.name}"


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerBinding:
    """Bind a consumer-native object to a project, context or analyzer stream.

    Native IDs are scoped by consumer instance and object kind. Stream slots
    additionally identify the originating scanner and opaque analyzer ID.
    """

    consumer_instance_id: str
    kind: str
    native_id: str
    scanner_instance_id: str | None
    analyzer_id: str | None

    def __post_init__(self) -> None:
        """Validate the generic ADR-045 binding vocabulary and stream scope.

        :raises RegistryValidationError: Invalid binding or stream scope.
        """
        _identifier(self.consumer_instance_id)
        _text(self.native_id)
        if self.kind not in ("project", "context", "stream"):
            raise RegistryValidationError("invalid registry consumer binding kind")
        if self.kind == "stream":
            _identifier(self.scanner_instance_id)
            _text(self.analyzer_id)
        elif self.scanner_instance_id is not None or self.analyzer_id is not None:
            raise RegistryValidationError("unexpected registry stream scope")

    @property
    def reservation(self) -> tuple[str, str, str]:
        """Return the native-object reservation key, independent of slot."""
        return self.consumer_instance_id, self.kind, self.native_id

    @property
    def slot(self) -> tuple[str, str, str | None, str | None]:
        """Return the per-project active association slot."""
        return self.consumer_instance_id, self.kind, self.scanner_instance_id, self.analyzer_id


def _unique(values: tuple) -> None:
    """Reject duplicate reservation keys without reflecting their contents.

    :param values: Immutable sequence of validated hashable keys.
    :raises RegistryValidationError: Duplicate key.
    """
    if len(set(values)) != len(values):
        raise RegistryValidationError("duplicate registry identity or reservation")


def _typed_tuple(values: object, item_type: type) -> None:
    """Require an immutable collection containing exactly the expected type.

    :param values: Candidate immutable collection.
    :param item_type: Required concrete item type.
    :raises RegistryValidationError: Mutable or invalid collection.
    """
    if type(values) is not tuple or any(type(item) is not item_type for item in values):
        raise RegistryValidationError("invalid registry collection")


# The explicit transition vocabulary is shared by audit validation and mutation.
LIFECYCLE_TRANSITIONS = {
    ("active", "archive"): "archived",
    ("archived", "restore"): "active",
    ("active", "delete"): "deleted",
    ("archived", "delete"): "deleted",
}


@dataclass(frozen=True, slots=True, repr=False)
class LifecycleEvent:
    """Record one authorized lifecycle change in a version-two record.

    Array order is the durable transition order; wall-clock time is evidence,
    not a monotonic revision counter. Actor and reason are nonsecret audit
    metadata supplied by the trusted command boundary.
    """

    action: str
    previous: str
    current: str
    actor: str
    reason: str
    timestamp: str

    def __post_init__(self) -> None:
        """Reject invalid transitions and noncanonical UTC timestamps."""
        for value in (self.action, self.previous, self.current):
            _text(value, 16)
        if LIFECYCLE_TRANSITIONS.get((self.previous, self.action)) != self.current:
            raise RegistryValidationError("invalid lifecycle transition event")
        _text(self.actor)
        _text(self.reason)
        value = _text(self.timestamp, 27)
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value) is None:
            raise RegistryValidationError("invalid lifecycle event timestamp")
        try:
            datetime.fromisoformat(value)
        except ValueError:
            raise RegistryValidationError("invalid lifecycle event timestamp") from None


@dataclass(frozen=True, slots=True, repr=False)
class SourceMigrationEvent:
    """Record one explicit source rebinding; array order is authoritative.

    Actor and reason are nonsecret metadata supplied by trusted administration.
    The timestamp is evidence, not a monotonic sequence or proof of identity.
    """

    previous: SourceBinding
    current: SourceBinding
    actor: str
    reason: str
    timestamp: str

    def __post_init__(self) -> None:
        """Validate the binding change and audit metadata.

        :raises RegistryValidationError: Invalid event.
        """
        if (type(self.previous) is not SourceBinding or type(self.current) is not SourceBinding
                or self.previous == self.current):
            raise RegistryValidationError("invalid source migration event")
        _text(self.actor)
        _text(self.reason)
        value = _text(self.timestamp, 27)
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value) is None:
            raise RegistryValidationError("invalid source migration timestamp")
        try:
            datetime.fromisoformat(value)
        except ValueError:
            raise RegistryValidationError("invalid source migration timestamp") from None


@dataclass(frozen=True, slots=True, repr=False)
class NameReconciliationEvent:
    """Record one authorized local name change against verified native bindings.

    The array order records transitions. The timestamp and audit actor are
    evidence, not independent authentication or proof of remote continuity.
    """

    previous: str
    current: str
    bindings: tuple[ConsumerBinding, ...]
    actor: str
    reason: str
    timestamp: str

    def __post_init__(self) -> None:
        """Validate a distinct name change, native associations and audit fields."""
        for value in (self.previous, self.current, self.actor, self.reason):
            _text(value)
        _typed_tuple(self.bindings, ConsumerBinding)
        if (self.previous == self.current or not self.bindings
                or any(binding.kind != "project" for binding in self.bindings)):
            raise RegistryValidationError("invalid name reconciliation event")
        _unique(tuple(binding.consumer_instance_id for binding in self.bindings))
        value = _text(self.timestamp, 27)
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value) is None:
            raise RegistryValidationError("invalid name reconciliation timestamp")
        try:
            datetime.fromisoformat(value)
        except ValueError:
            raise RegistryValidationError("invalid name reconciliation timestamp") from None


@dataclass(frozen=True, slots=True, repr=False)
class ProjectRecord:
    """Represent a versioned project record, including retired reservations.

    A record is an immutable value; later authorized operations may replace
    metadata while preserving UUID and reservations. This constructor cannot
    establish continuity with prior records or permission to mutate storage.
    """

    schema_version: int
    deployment_id: str
    project_id: str
    source: SourceBinding
    metadata: SourceMetadata
    allocated_name: str
    lifecycle: str
    consumer_bindings: tuple[ConsumerBinding, ...]
    historical_sources: tuple[SourceBinding, ...]
    historical_consumers: tuple[ConsumerBinding, ...]
    historical_names: tuple[str, ...]
    lifecycle_history: tuple[LifecycleEvent, ...] = ()
    source_migration_history: tuple[SourceMigrationEvent, ...] = ()
    name_reconciliation_history: tuple[NameReconciliationEvent, ...] = ()
    initialization_state: str | None = None

    def __post_init__(self) -> None:
        """Validate record shape, identity and local reservation invariants.

        :raises RegistryValidationError: Invalid or inconsistent record.
        """
        if type(self.schema_version) is not int or self.schema_version not in (1, 2, 3, 4, 5):
            raise RegistryValidationError("unsupported registry record version")
        _identifier(self.deployment_id)
        _uuid(self.project_id)
        if type(self.source) is not SourceBinding or type(self.metadata) is not SourceMetadata:
            raise RegistryValidationError("invalid registry source record")
        _text(self.allocated_name)
        if self.lifecycle not in ("active", "archived", "deleted"):
            raise RegistryValidationError("invalid project lifecycle")
        _typed_tuple(self.consumer_bindings, ConsumerBinding)
        _typed_tuple(self.historical_sources, SourceBinding)
        _typed_tuple(self.historical_consumers, ConsumerBinding)
        _typed_tuple(self.historical_names, str)
        _typed_tuple(self.lifecycle_history, LifecycleEvent)
        if self.schema_version == 1 and self.lifecycle_history:
            raise RegistryValidationError("unexpected legacy lifecycle history")
        if self.schema_version == 2 and not self.lifecycle_history:
            raise RegistryValidationError("missing lifecycle history")
        if self.lifecycle_history:
            history = self.lifecycle_history
            if (history[-1].current != self.lifecycle
                    or any(left.current != right.previous for left, right in zip(history, history[1:]))):
                raise RegistryValidationError("inconsistent lifecycle history")
        _typed_tuple(self.source_migration_history, SourceMigrationEvent)
        migrations = self.source_migration_history
        if self.schema_version < 3 and migrations:
            raise RegistryValidationError("unexpected source migration history")
        if self.schema_version == 3 and not migrations:
            raise RegistryValidationError("missing source migration history")
        if migrations:
            if (migrations[-1].current != self.source
                    or any(left.current != right.previous for left, right in zip(migrations, migrations[1:]))
                    or tuple(event.previous for event in migrations) != self.historical_sources[-len(migrations):]):
                raise RegistryValidationError("inconsistent source migration history")
        _typed_tuple(self.name_reconciliation_history, NameReconciliationEvent)
        names = self.name_reconciliation_history
        if self.schema_version < 4 and names:
            raise RegistryValidationError("unexpected name reconciliation history")
        if self.schema_version == 4 and not names:
            raise RegistryValidationError("missing name reconciliation history")
        if names:
            associations = self.consumer_bindings + self.historical_consumers
            if (names[-1].current != self.allocated_name
                    or any(left.current != right.previous for left, right in zip(names, names[1:]))
                    or tuple(event.previous for event in names) != self.historical_names[-len(names):]
                    or any(binding not in associations for event in names for binding in event.bindings)):
                raise RegistryValidationError("inconsistent name reconciliation history")
        if self.schema_version < 5:
            if self.initialization_state is not None:
                raise RegistryValidationError("unexpected project initialization state")
        elif type(self.initialization_state) is not str or self.initialization_state not in ("pending", "complete"):
            raise RegistryValidationError("invalid project initialization state")
        if self.initialization_state == "pending" and (
                self.consumer_bindings or self.historical_consumers or self.historical_names
                or self.historical_sources or migrations or names):
            raise RegistryValidationError("pending project has consequential associations or history")
        for name in self.historical_names:
            _text(name)
        _unique((self.source, *self.historical_sources))
        _unique(tuple(item.reservation for item in self.consumer_bindings + self.historical_consumers))
        _unique(tuple(item.slot for item in self.consumer_bindings))
        _unique((self.allocated_name, *self.historical_names))


def _object(value: object, record_type: type) -> dict:
    """Require the exact decoded fields of a version-one record type.

    :param value: Decoded JSON object.
    :param record_type: Domain record class.
    :returns: Shallow copy, without mutating the input.
    :raises RegistryValidationError: Wrong object shape.
    """
    if not isinstance(value, dict) or value.keys() != {field.name for field in fields(record_type)}:
        raise RegistryValidationError("invalid registry record fields")
    return dict(value)


def _array(value: object, record_type: type) -> tuple:
    """Convert a decoded array to immutable validated domain values.

    :param value: Decoded JSON array.
    :param record_type: Item class, or str for historical names.
    :returns: Immutable collection independent of the input array.
    :raises RegistryValidationError: Invalid array or item.
    """
    if not isinstance(value, list):
        raise RegistryValidationError("invalid registry array")
    if record_type is str:
        return tuple(_text(item) for item in value)
    return tuple(record_type(**_object(item, record_type)) for item in value)


def parse_project_record(value: object, *, deployment_id: str) -> ProjectRecord:
    """Validate a finite decoded record against independent deployment identity.

    Raw JSON limits, duplicate keys, filename identity and local filesystem
    checks belong to the read adapter. Current configuration references and
    authorization are checked by operational use cases, not registry inspection.
    Historical installations need not remain configured. No input is modified.

    :param value: Finite acyclic decoded JSON record.
    :param deployment_id: Independently selected deployment identifier.
    :returns: Immutable validated project record.
    :raises RegistryValidationError: Invalid schema, ownership or invariants.
    """
    _identifier(deployment_id)
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int:
        raise RegistryValidationError("invalid registry record version")
    version = value["schema_version"]
    if version not in (1, 2, 3, 4, 5):
        raise RegistryValidationError("unsupported registry record version")
    expected = {field.name for field in fields(ProjectRecord)}
    if version < 5:
        expected.remove("initialization_state")
    if version < 4:
        expected.remove("name_reconciliation_history")
    if version < 3:
        expected.remove("source_migration_history")
    if version == 1:
        expected.remove("lifecycle_history")
    if value.keys() != expected:
        raise RegistryValidationError("invalid registry record fields")
    record = dict(value)
    if version >= 2:
        record["lifecycle_history"] = _array(record["lifecycle_history"], LifecycleEvent)
    if version >= 3:
        events = record["source_migration_history"]
        if not isinstance(events, list):
            raise RegistryValidationError("invalid source migration history")
        decoded = []
        for event in events:
            item = _object(event, SourceMigrationEvent)
            for key in ("previous", "current"):
                item[key] = SourceBinding(**_object(item[key], SourceBinding))
            decoded.append(SourceMigrationEvent(**item))
        record["source_migration_history"] = tuple(decoded)
    if version >= 4:
        events = record["name_reconciliation_history"]
        if not isinstance(events, list):
            raise RegistryValidationError("invalid name reconciliation history")
        decoded_names = []
        for event in events:
            item = _object(event, NameReconciliationEvent)
            item["bindings"] = _array(item["bindings"], ConsumerBinding)
            decoded_names.append(NameReconciliationEvent(**item))
        record["name_reconciliation_history"] = tuple(decoded_names)
    if record["deployment_id"] != deployment_id:
        raise RegistryValidationError("registry deployment mismatch")
    record["source"] = SourceBinding(**_object(record["source"], SourceBinding))
    record["metadata"] = SourceMetadata(**_object(record["metadata"], SourceMetadata))
    for key, record_type in (("consumer_bindings", ConsumerBinding),
                             ("historical_sources", SourceBinding),
                             ("historical_consumers", ConsumerBinding),
                             ("historical_names", str)):
        record[key] = _array(record[key], record_type)
    return ProjectRecord(**record)


def validate_registry_records(records: tuple[ProjectRecord, ...], *, deployment_id: str) -> None:
    """Check complete-snapshot uniqueness, including all logical tombstones.

    Exact allocated-name equality is only the registry invariant; allocation
    must separately check destination syntax, canonicalization and occupancy.
    This check grants no authority and does not coordinate competing writers.

    :param records: Complete immutable candidate snapshot, not a partial page.
    :param deployment_id: Independently selected deployment identifier.
    :raises RegistryValidationError: Wrong deployment, duplicate UUID or reservation.
    """
    _identifier(deployment_id)
    _typed_tuple(records, ProjectRecord)
    if any(record.deployment_id != deployment_id for record in records):
        raise RegistryValidationError("registry deployment mismatch")
    _unique(tuple(record.project_id for record in records))
    _unique(tuple(binding for record in records for binding in (record.source, *record.historical_sources)))
    _unique(tuple(binding.reservation for record in records
                  for binding in record.consumer_bindings + record.historical_consumers))
    _unique(tuple(name for record in records for name in (record.allocated_name, *record.historical_names)))
