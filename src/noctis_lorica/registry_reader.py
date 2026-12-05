"""Read a complete protected registry under ADR-061 without mutating storage.

The caller supplies independent storage and registry identities and ensures
stable layout and applicable reader/writer coordination. Local change checks
are defense in depth, not a distributed snapshot or authenticity guarantee.
"""

import json
import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator, Protocol

from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import (
    ConsumerBinding, ProjectRecord, RegistryValidationError, SourceBinding, _identifier, _text, _uuid,
    parse_project_record, validate_registry_records,
)
from noctis_lorica.storage_preflight import (
    StorageIdentity, StoragePreflightError, _DIRECTORY_FLAGS, _READ_FLAGS,
    _check_marker, _open_root, _root_path, storage_marker,
)

MAX_RECORD_BYTES = 16 * 1024 * 1024
MAX_REGISTRY_BYTES = 64 * 1024 * 1024
MAX_PROJECTS = 10000


class RegistryReadError(ApplicationError):
    """Indicate missing, invalid or unstable registry state; never imply repair."""


class RegistryUninitializedError(RegistryReadError):
    """Indicate explicit uninitialized expectation and observed absence."""


@dataclass(frozen=True, slots=True, repr=False)
class ReservationMatch:
    """Identify a reserved value, its owner and whether it has been retired.

    Historical is independent of the owning project's lifecycle. A deleted
    record's current bindings are still reservations, not available identities.
    """

    record: ProjectRecord
    value: SourceBinding | ConsumerBinding | str
    historical: bool


@dataclass(frozen=True, slots=True, repr=False)
class RegistrySnapshot:
    """Hold a validated complete deployment snapshot in UUID order.

    Lookups include logical tombstones. A missing result is meaningful only
    for this observed snapshot and grants no allocation or execution authority.
    """

    records: tuple[ProjectRecord, ...]
    # Observed byte lengths in record order; not a portable membership manifest.
    record_sizes: tuple[int, ...] = field(default=(), compare=False, repr=False)

    def by_id(self, project_id: str) -> ProjectRecord | None:
        """Find an application UUID in the snapshot.

        :param project_id: Canonical non-nil application UUID.
        :returns: Matching record, or None.
        :raises RegistryValidationError: Malformed UUID.
        """
        _uuid(project_id)
        return next((item for item in self.records if item.project_id == project_id), None)

    def by_source(self, source: SourceBinding) -> ProjectRecord | None:
        """Find a current source binding, including archived/deleted projects.

        :param source: Validated installation-scoped native identity.
        :returns: Matching current binding owner, or None.
        :raises RegistryValidationError: Invalid binding type.
        """
        if type(source) is not SourceBinding:
            raise RegistryValidationError("invalid registry source lookup")
        return next((item for item in self.records if item.source == source), None)


    def source_reservations(self, source: SourceBinding) -> tuple[ReservationMatch, ...]:
        """Find exact current and retired source identities across all states.

        :param source: Installation-scoped native identity, not a source path.
        :returns: Matching reservations in snapshot and persisted history order.
        :raises RegistryValidationError: Invalid source binding type.
        """
        if type(source) is not SourceBinding:
            raise RegistryValidationError("invalid registry source lookup")
        return tuple(ReservationMatch(record, value, historical)
                     for record in self.records
                     for historical, values in ((False, (record.source,)), (True, record.historical_sources))
                     for value in values if value == source)

    def consumer_reservations(self, consumer_instance_id: str, kind: str,
                              native_id: str) -> tuple[ReservationMatch, ...]:
        """Find native-object reservations, independent of their analyzer slots.

        :param consumer_instance_id: Configured consumer instance identifier.
        :param kind: Project, context or stream object kind in registry vocabulary.
        :param native_id: Exact opaque consumer-native object identifier.
        :returns: Matching current and retired bindings across all states.
        :raises RegistryValidationError: Malformed lookup identity.
        """
        _identifier(consumer_instance_id)
        _text(native_id)
        if kind not in ("project", "context", "stream"):
            raise RegistryValidationError("invalid registry consumer binding kind")
        key = consumer_instance_id, kind, native_id
        return tuple(ReservationMatch(record, value, historical)
                     for record in self.records
                     for historical, values in ((False, record.consumer_bindings), (True, record.historical_consumers))
                     for value in values if value.reservation == key)

    def name_reservations(self, name: str) -> tuple[ReservationMatch, ...]:
        """Find current and retired names under ADR-063 ASCII case comparison.

        Return every match, including multiple legacy case variants, without
        guessing an owner or normalizing punctuation and Unicode spelling.

        :param name: Exact opaque requested or observed allocated name.
        :returns: All locally equivalent reservations, preserving stored spelling.
        :raises RegistryValidationError: Malformed lookup name.
        """
        _text(name)
        ascii_lower = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
        key = name.translate(ascii_lower)
        return tuple(ReservationMatch(record, value, historical)
                     for record in self.records
                     for historical, values in ((False, (record.allocated_name,)), (True, record.historical_names))
                     for value in values if value.translate(ascii_lower) == key)

    @property
    def occupied_names(self) -> tuple[str, ...]:
        """Return every exact current and retired name for local allocation.

        This immutable inventory includes tombstones and is independent of
        report retention. It is not remote occupancy or an allocation grant.
        """
        return tuple(name for record in self.records
                     for name in (record.allocated_name, *record.historical_names))


class RegistryReader(Protocol):
    """Application-owned read port; no initialization or write operations."""

    def read(self) -> RegistrySnapshot:
        """Return a complete validated snapshot or raise RegistryReadError."""
        ...


def registry_marker(identity: StorageIdentity, registry_id: str) -> bytes:
    """Construct exact marker bytes from independently selected identities.

    :param identity: Trusted local root observation.
    :param registry_id: Independently expected canonical registry UUID.
    :returns: Version-one ASCII marker bytes, not a storage operation.
    :raises RegistryValidationError: Invalid registry UUID.
    :raises StoragePreflightError: Invalid storage identity fields.
    """
    _uuid(registry_id)
    storage_marker(identity.deployment_id, identity.storage_id)
    return f"noctis-registry-v1\n{identity.deployment_id}\n{identity.storage_id}\n{registry_id}\n".encode("ascii")


def _stamp(info: os.stat_result) -> tuple:
    """Return a local change-detection stamp, excluding read-induced atime.

    :param info: Descriptor or no-follow stat result.
    :returns: Local metadata stamp, not a content digest.
    """
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _directory(fd: int, identity: StorageIdentity) -> tuple:
    """Check directory type, device and basic write protection.

    :param fd: Open directory descriptor.
    :param identity: Expected storage observation.
    :returns: Local directory stamp.
    :raises RegistryReadError: Unsafe directory.
    """
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_dev != identity.device or info.st_mode & 0o002:
        raise RegistryReadError("unsafe registry directory")
    return _stamp(info)


@contextmanager
def _root(identity: StorageIdentity) -> Iterator[int]:
    """Reopen and check the independently observed root without probe writes.

    :param identity: Trusted prior local storage observation.
    :yields: Verified root descriptor.
    :raises RegistryReadError: Changed root.
    :raises StoragePreflightError: Invalid storage marker or path.
    :raises OSError: Filesystem access failed.
    """
    with _open_root(_root_path(identity.root)) as fd:
        if _directory(fd, identity)[:2] != (identity.device, identity.inode):
            raise RegistryReadError("registry storage root changed")
        _check_marker(fd, storage_marker(identity.deployment_id, identity.storage_id), identity.device)
        yield fd


@contextmanager
def _child(parent: int, name: str, identity: StorageIdentity) -> Iterator[int]:
    """Open one existing directory without following links.

    :param parent: Verified parent descriptor.
    :param name: Fixed child directory name.
    :param identity: Expected storage observation.
    :yields: Checked child descriptor.
    :raises OSError: Directory access failed.
    :raises RegistryReadError: Unsafe directory.
    """
    fd = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
    try:
        _directory(fd, identity)
        yield fd
    finally:
        os.close(fd)


def _read(parent: int, name: str, identity: StorageIdentity, limit: int) -> tuple[bytes, tuple]:
    """Read a bounded protected regular file and check its local metadata.

    :param parent: Verified parent descriptor.
    :param name: Validated single-component name.
    :param identity: Expected storage observation.
    :param limit: Maximum bytes available to this read.
    :returns: Complete bytes and original local stamp.
    :raises RegistryReadError: Unsafe, oversized or changed file.
    :raises OSError: Filesystem access failed.
    """
    fd = os.open(name, _READ_FLAGS, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_dev != identity.device
                or info.st_nlink != 1 or info.st_mode & 0o7007
                or not 1 <= info.st_size <= limit):
            raise RegistryReadError("unsafe or oversized registry file")
        stamp = _stamp(info)
        data = stream.read(limit + 1)
        if (len(data) != info.st_size or _stamp(os.fstat(stream.fileno())) != stamp
                or _stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) != stamp):
            raise RegistryReadError("registry file changed during read")
    return data, stamp


def _unique(pairs: list[tuple[str, object]]) -> dict:
    """Reject duplicate decoded member names at every nesting level.

    :param pairs: JSON object member pairs.
    :returns: Unique member mapping.
    :raises RegistryReadError: Duplicate member.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise RegistryReadError("duplicate registry JSON member")
        result[key] = value
    return result


def _number(token: str) -> int:
    """Accept only exact integer tokens used by supported record versions.

    :param token: Decoder-supplied numeric token.
    :returns: Integer one through five.
    :raises RegistryReadError: Unsupported numeric value.
    """
    if token not in ("1", "2", "3", "4", "5"):
        raise RegistryReadError("invalid registry JSON number")
    return int(token)


def _decode(data: bytes, deployment_id: str) -> ProjectRecord:
    """Decode strict UTF-8 JSON, then apply the closed domain schema.

    All supported versions contain only one numeric field, schema_version. Reject
    floats, constants and unsupported integer tokens before numeric conversion.

    :param data: Bounded record bytes.
    :param deployment_id: Independent deployment identity.
    :returns: Validated immutable record.
    :raises RegistryReadError: Invalid encoding, syntax or domain record.
    """
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                           parse_int=_number, parse_float=_number, parse_constant=_number)
        return parse_project_record(value, deployment_id=deployment_id)
    except (ValueError, RecursionError, RegistryValidationError):
        raise RegistryReadError("invalid registry JSON or record schema") from None


def _names(fd: int) -> list[str]:
    """Enumerate bounded UUID filenames, rejecting staging and unknown entries.

    :param fd: Verified projects directory descriptor.
    :returns: Sorted canonical record filenames.
    :raises RegistryReadError: Invalid filename or excessive entries.
    :raises OSError: Enumeration failure.
    """
    names = []
    with os.scandir(fd) as entries:
        for entry in entries:
            if len(names) >= MAX_PROJECTS or not entry.name.endswith(".json"):
                raise RegistryReadError("invalid or excessive registry entries")
            try:
                _uuid(entry.name[:-5])
            except RegistryValidationError:
                raise RegistryReadError("invalid registry project filename") from None
            names.append(entry.name)
    return sorted(names)


class JsonRegistryReader:
    """Implement a read-only registry port for an explicitly expected store.

    None means the operator independently declares this deployment not yet
    initialized; it is never inferred from absence. An existing registry in
    that mode is an error. A UUID means the expected store must exist.
    """

    def __init__(self, identity: StorageIdentity, *, registry_id: str | None):
        """Retain independent expected identities, without filesystem access.

        :param identity: Trusted prior local storage observation.
        :param registry_id: Independent expected registry UUID or explicit None.
        :raises RegistryReadError: Invalid identity input.
        """
        if type(identity) is not StorageIdentity:
            raise RegistryReadError("invalid registry storage observation")
        try:
            self._marker = None if registry_id is None else registry_marker(identity, registry_id)
        except (RegistryValidationError, StoragePreflightError):
            raise RegistryReadError("invalid registry identity") from None
        self._identity = identity

    def read(self) -> RegistrySnapshot:
        """Read all records or fail without returning a partial snapshot.

        :returns: Complete validated registry snapshot, including tombstones.
        :raises RegistryUninitializedError: Explicitly uninitialized and absent.
        :raises RegistryReadError: Missing expected state, corruption or I/O failure.
        """
        identity = self._identity
        try:
            with _root(identity) as root:
                if self._marker is None:
                    try:
                        os.stat("registry", dir_fd=root, follow_symlinks=False)
                    except FileNotFoundError:
                        raise RegistryUninitializedError("registry explicitly uninitialized") from None
                    raise RegistryReadError("unexpected existing registry state")
                with _child(root, "registry", identity) as registry:
                    with _child(registry, "projects", identity) as projects:
                        return self._snapshot(registry, projects)
        except FileNotFoundError:
            raise RegistryReadError("expected registry path or file missing") from None
        except RegistryValidationError:
            raise RegistryReadError("registry contains duplicate or invalid reservations") from None
        except (OSError, ValueError, StoragePreflightError):
            raise RegistryReadError("expected registry unavailable or inconsistent") from None

    def _snapshot(self, registry: int, projects: int) -> RegistrySnapshot:
        """Validate a complete bounded directory inventory and recheck local stamps.

        :param registry: Verified registry descriptor.
        :param projects: Verified project directory descriptor.
        :returns: Complete immutable snapshot.
        :raises RegistryReadError: Invalid state or detected change.
        :raises RegistryValidationError: Global reservation conflict.
        :raises OSError: Filesystem operation failed.
        """
        identity = self._identity
        registry_stamp, projects_stamp = _directory(registry, identity), _directory(projects, identity)
        marker, marker_stamp = _read(registry, "identity", identity, len(self._marker))
        if marker != self._marker:
            raise RegistryReadError("registry identity mismatch")
        records, sizes, stamps, total = [], [], {}, 0
        for name in _names(projects):
            data, stamps[name] = _read(projects, name, identity, min(MAX_RECORD_BYTES, MAX_REGISTRY_BYTES - total))
            total += len(data)
            sizes.append(len(data))
            record = _decode(data, identity.deployment_id)
            if record.project_id + ".json" != name:
                raise RegistryReadError("registry filename UUID mismatch")
            records.append(record)
        result = tuple(records)
        validate_registry_records(result, deployment_id=identity.deployment_id)
        with _root(identity) as root, _child(root, "registry", identity) as current_registry:
            with _child(current_registry, "projects", identity) as current_projects:
                if (_directory(current_registry, identity) != registry_stamp
                        or _directory(current_projects, identity) != projects_stamp
                        or _stamp(os.stat("identity", dir_fd=current_registry, follow_symlinks=False)) != marker_stamp):
                    raise RegistryReadError("registry directories or identity changed")
                for name, stamp in stamps.items():
                    if _stamp(os.stat(name, dir_fd=current_projects, follow_symlinks=False)) != stamp:
                        raise RegistryReadError("registry file changed during snapshot")
                if _directory(current_projects, identity) != projects_stamp:
                    raise RegistryReadError("registry inventory changed during snapshot")
        return RegistrySnapshot(result, tuple(sizes))
