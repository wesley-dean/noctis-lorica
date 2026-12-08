"""Validate the bounded ADR-171 prepared-intelligence snapshot contract.

This Linux-only foundation reads protected operator-prepared inputs. It does
not prepare databases, authenticate upstream publishers, authorize scans,
interpret native database schemas, or dispatch scanners. A separately trusted
operator establishes stable ancestry, actual local storage behavior, upstream
verification, current clock, and exclusion of competing writers.
"""

import hashlib
import json
import os
import re
import stat
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.storage_preflight import _DIRECTORY_FLAGS, _READ_FLAGS, _root_path

MAX_RECORD_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 10000
MAX_TREE_BYTES = 8 * 1024**3
MAX_DEPTH = 16
MAX_AGE_SECONDS = 366 * 86400
_CHUNK_BYTES = 1024 * 1024
_FIELDS = {"schema_version", "snapshot_id", "analyzer_id", "analyzer_version",
           "local_image_id", "inputs", "inventory"}
_INPUT_FIELDS = {"schema", "distribution", "verification_record_id", "upstream_release",
                 "built_at", "expires_at", "acquired_at", "prepared_at", "max_age_seconds"}


class PreparedIntelligenceError(ApplicationError):
    """Indicate invalid, incompatible, unavailable, or unstable intelligence."""


@dataclass(frozen=True, slots=True, repr=False)
class PreparedIntelligence:
    """Retain exact canonical snapshot metadata, not execution authority."""

    record: bytes

    @property
    def sha256(self) -> str:
        """Return the digest of the complete canonical snapshot record."""
        return hashlib.sha256(self.record).hexdigest()

    def document(self) -> dict:
        """Return a fresh decoded record without mutating retained bytes."""
        return json.loads(self.record)


def _reject():
    """Raise a fixed diagnostic without disclosing paths or intelligence data."""
    raise PreparedIntelligenceError("prepared intelligence unavailable or invalid")


def _members(pairs):
    """Reject duplicate JSON member names before constructing an object."""
    result = {}
    for key, value in pairs:
        if key in result:
            _reject()
        result[key] = value
    return result


def _text(value):
    """Accept only bounded nonempty printable ASCII metadata."""
    if (type(value) is not str or not 1 <= len(value) <= 512
            or value != value.strip() or any(not 32 <= ord(c) <= 126 for c in value)):
        _reject()


def _digest(value):
    """Require an exact lowercase nonzero SHA-256 digest."""
    if (type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None
            or value == "0" * 64):
        _reject()


def _utc(value):
    """Parse only canonical UTC seconds; reject ambiguous or invalid times."""
    if type(value) is not str or len(value) != 20:
        _reject()
    result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if result.isoformat(timespec="seconds").replace("+00:00", "Z") != value:
        _reject()
    return result


def _relative(value):
    """Validate a conservative Linux relative path without normalizing it."""
    if type(value) is not str or not 1 <= len(value) <= 2048:
        _reject()
    parts = value.split("/")
    if (len(parts) > MAX_DEPTH or any(
            p in (".", "..") or re.fullmatch(r"[A-Za-z0-9._-]{1,128}", p) is None
            for p in parts)):
        _reject()
    return parts


def _input_metadata(value):
    """Validate timestamps, explicit policy and upstream verification metadata."""
    if type(value) is not dict or set(value) != _INPUT_FIELDS:
        _reject()
    for key in ("schema", "distribution", "verification_record_id"):
        _text(value[key])
    if value["upstream_release"] is not None:
        _text(value["upstream_release"])
    built, acquired, prepared = (_utc(value[key]) for key in
                                 ("built_at", "acquired_at", "prepared_at"))
    expiry = None if value["expires_at"] is None else _utc(value["expires_at"])
    if (not built <= acquired <= prepared or (expiry is not None and expiry <= prepared)
            or type(value["max_age_seconds"]) is not int
            or not 1 <= value["max_age_seconds"] <= MAX_AGE_SECONDS):
        _reject()


def _validate(value):
    """Validate the closed record and complete role-relative inventory."""
    if (type(value) is not dict or set(value) != _FIELDS
            or type(value["schema_version"]) is not int or value["schema_version"] != 1):
        _reject()
    _text(value["snapshot_id"])
    _text(value["analyzer_version"])
    image = value["local_image_id"]
    if type(image) is not str or not image.startswith("sha256:"):
        _reject()
    _digest(image[7:])
    inputs = value["inputs"]
    if type(inputs) is not dict:
        _reject()
    roles = set(inputs)
    if not ((value["analyzer_id"] == "REPOSITORY_SEMGREP" and roles == {"rules"})
            or (value["analyzer_id"] == "REPOSITORY_TRIVY"
                and roles in ({"db"}, {"db", "java-db"}))):
        _reject()
    for metadata in inputs.values():
        _input_metadata(metadata)
    rows = value["inventory"]
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ENTRIES:
        _reject()
    directories, populated = set(), set()
    previous, total = "", 0
    for row in rows:
        if type(row) is not dict or set(row) != {"path", "kind", "size", "sha256"}:
            _reject()
        path = row["path"]
        parts = _relative(path)
        if path <= previous or parts[0] not in roles:
            _reject()
        previous = path
        if len(parts) > 1 and "/".join(parts[:-1]) not in directories:
            _reject()
        if row["kind"] == "directory":
            if row["size"] is not None or row["sha256"] is not None:
                _reject()
            directories.add(path)
        elif row["kind"] == "file":
            if len(parts) < 2 or type(row["size"]) is not int or row["size"] < 0:
                _reject()
            total += row["size"]
            if total > MAX_TREE_BYTES:
                _reject()
            _digest(row["sha256"])
            if row["size"]:
                populated.add(parts[0])
        else:
            _reject()
    if not roles <= directories or populated != roles:
        _reject()


def parse_prepared_intelligence(
    record: bytes, *, known_credentials: tuple[str, ...] = (),
) -> PreparedIntelligence:
    """Validate canonical snapshot metadata without accessing local files.

    The snapshot digest binds every member and exact inventory. A syntactically
    valid record does not establish authenticity, compatibility or freshness.

    :param record: Exact canonical compact sorted-key ASCII JSON bytes.
    :param known_credentials: Explicit known values for disclosure checks.
    :returns: Immutable validated record.
    :raises PreparedIntelligenceError: Invalid or noncanonical record.
    """
    try:
        if type(record) is not bytes or not 1 <= len(record) <= MAX_RECORD_BYTES:
            _reject()
        value = json.loads(record.decode("ascii"), object_pairs_hook=_members)
        _validate(value)
        guard_nonsecret_json(value, known_credentials=known_credentials)
        if json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii") != record:
            _reject()
        return PreparedIntelligence(record)
    except (ApplicationError, ValueError, TypeError, OverflowError, RecursionError):
        raise PreparedIntelligenceError("invalid prepared intelligence record") from None


def _policy(value, expected, now):
    """Match independent exact compatibility and per-input freshness limits."""
    fields = {"snapshot_id", "analyzer_id", "analyzer_version", "local_image_id", "inputs"}
    if type(expected) is not dict or set(expected) != fields:
        _reject()
    if any(expected[key] != value[key] for key in fields - {"inputs"}):
        _reject()
    inputs = expected["inputs"]
    if type(inputs) is not dict or set(inputs) != set(value["inputs"]):
        _reject()
    if type(now) is not datetime or now.utcoffset() != timedelta(0):
        _reject()
    for role, metadata in value["inputs"].items():
        selected = inputs[role]
        if (type(selected) is not dict or set(selected) != {"schema", "max_age_seconds"}
                or type(selected["max_age_seconds"]) is not int
                or selected["schema"] != metadata["schema"]
                or selected["max_age_seconds"] != metadata["max_age_seconds"]):
            _reject()
        if (_utc(metadata["prepared_at"]) > now
                or now - _utc(metadata["built_at"]) >= timedelta(seconds=selected["max_age_seconds"])
                or (metadata["expires_at"] is not None and now >= _utc(metadata["expires_at"]))):
            _reject()


def _protected(info):
    """Check basic local ownership and prohibit group/other write permissions."""
    if info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o022:
        _reject()


def _state(info):
    """Extend existing local change stamps with explicit owner and group."""
    return (*_stamp(info), info.st_uid, info.st_gid)


@contextmanager
def _protected_root(path):
    """Open each lexical ancestor without following links; check local modes."""
    fd = os.open("/", _DIRECTORY_FLAGS)
    try:
        _protected(os.fstat(fd))
        for part in path.parts[1:]:
            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
            _protected(os.fstat(fd))
        yield fd
    finally:
        os.close(fd)


def _proc_bytes(path):
    """Read bounded trusted Linux kernel metadata without an ambient command."""
    with open(path, "rb") as stream:
        value = stream.read(_CHUNK_BYTES + 1)
    if len(value) > _CHUNK_BYTES:
        _reject()
    return value


def _mount_id(fd):
    """Obtain the actual Linux descriptor mount ID, including bind mounts."""
    lines = _proc_bytes(f"/proc/self/fdinfo/{fd}").splitlines()
    matches = [line.split()[1] for line in lines if line.startswith(b"mnt_id:")]
    if len(matches) != 1 or not matches[0].isdigit():
        _reject()
    return matches[0]


def _local_mount(mount):
    """Restrict the initial reference snapshot filesystem to selected ext4."""
    rows = _proc_bytes("/proc/self/mountinfo").splitlines()
    matches = [row for row in rows if row.split(b" ", 1)[0] == mount]
    if len(matches) != 1 or matches[0].split(b" - ", 1)[1].split()[0] != b"ext4":
        _reject()


def _check_object(fd, mount, expected):
    """Check exact local metadata, mode and mount after descriptor opening."""
    info = os.fstat(fd)
    _protected(info)
    if (_state(info) != expected or info.st_mode & 0o7000
            or _mount_id(fd) != mount):
        _reject()


def _hash(fd, size):
    """Hash exactly the bounded selected file length, rejecting changed size."""
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = os.read(fd, min(_CHUNK_BYTES, remaining))
        if not block:
            _reject()
        digest.update(block)
        remaining -= len(block)
    if os.read(fd, 1):
        _reject()
    return digest.hexdigest()


def _walk(fd, mount, prefix, rows, stamps, budget, *, hash_files):
    """Inspect every entry with no-follow descriptors and finite tree bounds.

    The second traversal reobserves all metadata and mount identities. External
    stable-writer protection remains necessary across both observations.
    """
    before = _state(os.fstat(fd))
    _check_object(fd, mount, before)
    with os.scandir(fd) as entries:
        for entry in entries:
            path = prefix + "/" + entry.name if prefix else entry.name
            _relative(path)
            if path in stamps or len(stamps) >= MAX_ENTRIES:
                _reject()
            info = os.stat(entry.name, dir_fd=fd, follow_symlinks=False)
            _protected(info)
            state = _state(info)
            stamps[path] = state
            directory = stat.S_ISDIR(info.st_mode)
            if not directory:
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size < 0:
                    _reject()
                budget[0] += info.st_size
                if budget[0] > MAX_TREE_BYTES:
                    _reject()
            child = os.open(entry.name, _DIRECTORY_FLAGS if directory else _READ_FLAGS, dir_fd=fd)
            try:
                _check_object(child, mount, state)
                if directory:
                    rows.append({"path": path, "kind": "directory", "size": None, "sha256": None})
                    _walk(child, mount, path, rows, stamps, budget, hash_files=hash_files)
                elif hash_files:
                    rows.append({"path": path, "kind": "file", "size": info.st_size,
                                 "sha256": _hash(child, info.st_size)})
                _check_object(child, mount, state)
            finally:
                os.close(child)
            if _state(os.stat(entry.name, dir_fd=fd, follow_symlinks=False)) != state:
                _reject()
    _check_object(fd, mount, before)


def verify_prepared_intelligence(
    record: bytes, *, expected_sha256: str, expected: dict, root: str | Path,
    excluded_roots: tuple[str | Path, ...], now: datetime,
    minimum_free_bytes: int, protected: Callable[[], bool],
    known_credentials: tuple[str, ...] = (),
) -> PreparedIntelligence:
    """Verify independently pinned metadata and the complete protected local tree.

    This read-only foundation selects no authority. The caller independently
    controls the record pin, root, exact analyzer/image/schema/age policy,
    trusted UTC clock and all disjoint storage/workspace/deployment roots.
    The protection collaborator must establish actual stable local ancestry,
    writer exclusion and qualified filesystem behavior, not reflect the record.
    Descriptor metadata and digests detect observed divergence, not hostile
    transient writes or later mount changes. Reverify at consequential uses.

    :param record: Exact canonical snapshot record obtained by trusted caller.
    :param expected_sha256: Independently retained canonical record digest.
    :param expected: Independent exact compatibility and per-role age policy.
    :param root: Independently selected absolute local prepared snapshot root.
    :param excluded_roots: All disjoint protected runtime and unrelated roots.
    :param now: Independently observed current UTC instant.
    :param minimum_free_bytes: Independently selected positive local capacity floor.
    :param protected: Independent current protection observation collaborator.
    :param known_credentials: Explicit known values for disclosure checks.
    :returns: Validated and locally corroborated canonical record.
    :raises PreparedIntelligenceError: Missing, changed or unqualified inputs.
    """
    try:
        parsed = parse_prepared_intelligence(record, known_credentials=known_credentials)
        _digest(expected_sha256)
        if parsed.sha256 != expected_sha256:
            _reject()
        value = parsed.document()
        _policy(value, expected, now)
        path = _root_path(root)
        if (type(excluded_roots) is not tuple or not 2 <= len(excluded_roots) <= 1024
                or type(minimum_free_bytes) is not int
                or not 1 <= minimum_free_bytes <= 2**53 - 1):
            _reject()
        for excluded in excluded_roots:
            other = _root_path(excluded)
            if path.is_relative_to(other) or other.is_relative_to(path):
                _reject()
        if not callable(protected) or protected() is not True:
            _reject()
        rows, stamps = [], {}
        with _protected_root(path) as fd:
            root_state = _state(os.fstat(fd))
            mount = _mount_id(fd)
            _local_mount(mount)
            capacity = os.fstatvfs(fd)
            if capacity.f_bavail * capacity.f_frsize < minimum_free_bytes:
                _reject()
            _walk(fd, mount, "", rows, stamps, [0], hash_files=True)
            if sorted(rows, key=lambda row: row["path"]) != value["inventory"]:
                _reject()
            with _protected_root(path) as reopened:
                _check_object(reopened, mount, root_state)
                second = {}
                _walk(reopened, mount, "", [], second, [0], hash_files=False)
                if second != stamps:
                    _reject()
                _check_object(reopened, mount, root_state)
            _check_object(fd, mount, root_state)
        if protected() is not True:
            _reject()
        return parsed
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError,
            OverflowError, IndexError, KeyError):
        raise PreparedIntelligenceError("prepared intelligence verification rejected") from None
