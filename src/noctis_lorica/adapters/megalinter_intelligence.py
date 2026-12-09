"""Prepare the dormant ADR-171 offline MegaLinter launch profile.

Only the pinned reference image, Semgrep rules and Trivy databases are
supported. The caller owns independent selection, protection, deadline
enforcement, actual runtime observations and former-writer quiescence.
Nothing here invokes Docker, authorizes a scan, classifies reports or
publishes durable evidence. Task #468 must integrate these boundaries
before the managed runtime can admit the profile.
"""

import hashlib
import json
import os
import re
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from noctis_lorica import prepared_intelligence as snapshot
from noctis_lorica.adapters.megalinter_scanner import (
    ScanPlan, ScannerExecutionError, _create_arguments, _mount,
    verify_local_execution_identity,
)
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.storage_preflight import _DIRECTORY_FLAGS, _READ_FLAGS, _root_path

_SEMGREP = "REPOSITORY_SEMGREP"
_TRIVY = "REPOSITORY_TRIVY"
_IMAGE = "ghcr.io/oxsecurity/megalinter-security"
_VERSIONS = {_SEMGREP: "1.182.1", _TRIVY: "0.76.1"}
_STAGE = "prepared-intelligence"
_RULES = "/etc/noctis/semgrep-rules"
_CACHE = "/tmp/noctis-trivy-cache"
_NATIVE = {
    "db": ("trivy.db", 2, "trivy-db-v2"),
    "java-db": ("trivy-java.db", 1, "trivy-java-db-v1"),
}
# These arguments are reviewed against the pinned vendor sources, not yet
# qualified against the installed container. The empty config and ignorefile
# arguments are intentional and use MegaLinter's documented shlex parsing.
_TRIVY_ARGS = (
    "--config '' --ignorefile '' --cache-dir " + _CACHE
    + " --offline-scan --skip-db-update --skip-java-db-update"
    " --skip-check-update --skip-version-check --disable-telemetry"
    " --skip-vex-repo-update"
)
# Docker 29.1.3 omits an unset Volumes map member. Index returns null for
# that member; missing, null or empty Config must not imply no volumes.
IMAGE_VOLUMES_FORMAT = '{{if .Config}}{{json (index .Config "Volumes")}}{{else}}invalid{{end}}'
CONTAINER_MOUNTS_FORMAT = "{{json .Mounts}}"


@dataclass(frozen=True, slots=True, repr=False)
class IntelligenceSelection:
    """Retain a separately selected exact record and independent policy.

    Expected is canonical compact JSON for the independent policy, not
    reconstructed from the candidate record. The caller selects root and
    record digest independently and establishes their protection.
    """

    root: Path
    record: bytes
    sha256: str
    expected: bytes


@dataclass(frozen=True, slots=True, repr=False)
class OfflineIntelligence:
    """Identify one freshly prepared private attempt, not a launch grant."""

    plan: ScanPlan
    selections: tuple[IntelligenceSelection, ...]
    analyzers: tuple[str, ...]
    stage: Path
    minimum_free_bytes: int

    def location(self, analyzer: str) -> Path:
        """Return the fixed attempt-private copy root for a selected analyzer."""
        if analyzer == _SEMGREP and analyzer in self.analyzers:
            return self.stage / "semgrep"
        if analyzer == _TRIVY and analyzer in self.analyzers:
            return self.stage / "trivy"
        _reject()


def _reject():
    """Fail with a fixed diagnostic that cannot disclose intelligence paths."""
    raise ScannerExecutionError("offline intelligence unavailable or inconsistent")


def _remaining(deadline):
    """Refuse work after the externally enforced monotonic attempt deadline."""
    if type(deadline) not in (int, float) or not time.monotonic() < deadline < float("inf"):
        _reject()


def _current(now, protected, deadline):
    """Check current independent protection and obtain a fresh UTC observation."""
    _remaining(deadline)
    if not callable(protected) or protected() is not True or not callable(now):
        _reject()
    return now()


def _canonical(value):
    """Encode the exact canonical nonsecret JSON policy representation."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


def _policy(selection):
    """Decode the independent policy without accepting duplicate or extra data."""
    if type(selection) is not IntelligenceSelection or type(selection.expected) is not bytes:
        _reject()
    if not 1 <= len(selection.expected) <= 65536:
        _reject()
    value = json.loads(selection.expected.decode("ascii"), object_pairs_hook=snapshot._members)
    if _canonical(value) != selection.expected:
        _reject()
    return value


def _excluded(plan):
    """Retain all independently selected protected runtime roots."""
    return (plan.storage_root, plan.workspace_root, plan.policy.config_path,
            plan.executable, plan.socket, plan.config_directory, *plan.excluded_roots)


def _verify_selection(prepared, selection, *, now, protected, deadline):
    """Corroborate the exact selected record and its original local bytes."""
    _remaining(deadline)
    document = snapshot.verify_prepared_intelligence(
        selection.record, expected_sha256=selection.sha256,
        expected=_policy(selection), root=selection.root,
        excluded_roots=_excluded(prepared.plan), now=_current(now, protected, deadline),
        minimum_free_bytes=prepared.minimum_free_bytes, protected=protected,
    ).document()
    snapshot._policy(document, _policy(selection), _current(now, protected, deadline))
    analyzer = document["analyzer_id"]
    if (analyzer not in prepared.analyzers or document["analyzer_version"] != _VERSIONS[analyzer]
            or document["local_image_id"] != prepared.plan.local_image_id):
        _reject()
    return document


def _private(fd):
    """Require a private directory or file owned by the actual local executor."""
    info = os.fstat(fd)
    mode = 0o700 if stat.S_ISDIR(info.st_mode) else 0o600
    if ((info.st_uid, info.st_gid) != (os.geteuid(), os.getegid())
            or stat.S_IMODE(info.st_mode) != mode):
        _reject()


def _write_all(fd, data):
    """Write one complete bounded block without accepting a short write."""
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            _reject()
        view = view[written:]


def _copy_file(source, target, row, deadline):
    """Copy and independently hash one exact source file, without linking."""
    digest = hashlib.sha256()
    remaining = row["size"]
    while remaining:
        _remaining(deadline)
        block = os.read(source, min(1024 * 1024, remaining))
        if not block:
            _reject()
        _write_all(target, block)
        digest.update(block)
        remaining -= len(block)
    if os.read(source, 1) or digest.hexdigest() != row["sha256"]:
        _reject()
    os.fsync(target)
    _remaining(deadline)


def _copy_tree(source, target, mount, target_mount, children, prefix, deadline):
    """Copy exactly the governed inventory with no-follow relative operations.

    The caller has independently verified the complete original tree.
    Recheck source descriptors, file digests and mount identities while
    copying. Exclusive target creation prevents reuse or overwriting.
    """
    _remaining(deadline)
    source_state = snapshot._state(os.fstat(source))
    snapshot._check_object(source, mount, source_state)
    _private(target)
    if snapshot._mount_id(target) != target_mount:
        _reject()
    for row in children.get(prefix, ()):
        _remaining(deadline)
        name = row["path"].rsplit("/", 1)[-1]
        info = os.stat(name, dir_fd=source, follow_symlinks=False)
        directory = row["kind"] == "directory"
        if (directory and not stat.S_ISDIR(info.st_mode)) or (
                not directory and (not stat.S_ISREG(info.st_mode)
                                   or info.st_nlink != 1 or info.st_size != row["size"])):
            _reject()
        source_child = os.open(name, _DIRECTORY_FLAGS if directory else _READ_FLAGS, dir_fd=source)
        try:
            state = snapshot._state(info)
            snapshot._check_object(source_child, mount, state)
            if directory:
                os.mkdir(name, 0o700, dir_fd=target)
                target_child = os.open(name, _DIRECTORY_FLAGS, dir_fd=target)
            else:
                target_child = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                       | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=target)
            try:
                _private(target_child)
                if snapshot._mount_id(target_child) != target_mount:
                    _reject()
                if directory:
                    _copy_tree(source_child, target_child, mount, target_mount,
                               children, row["path"], deadline)
                else:
                    _copy_file(source_child, target_child, row, deadline)
            finally:
                os.close(target_child)
            snapshot._check_object(source_child, mount, state)
            if snapshot._state(os.stat(name, dir_fd=source, follow_symlinks=False)) != state:
                _reject()
        finally:
            os.close(source_child)
    snapshot._check_object(source, mount, source_state)


def _copy_snapshot(selection, document, destination, deadline):
    """Create a fresh private complete copy on the qualified local filesystem."""
    children = {}
    for row in document["inventory"]:
        parent = row["path"].rpartition("/")[0]
        children.setdefault(parent, []).append(row)
    with snapshot._protected_root(selection.root) as source:
        mount = snapshot._mount_id(source)
        snapshot._local_mount(mount)
        with snapshot._protected_root(destination.parent) as parent:
            _private(parent)
            os.mkdir(destination.name, 0o700, dir_fd=parent)
            target = os.open(destination.name, _DIRECTORY_FLAGS, dir_fd=parent)
            try:
                target_mount = snapshot._mount_id(parent)
                snapshot._local_mount(target_mount)
                _copy_tree(source, target, mount, target_mount, children, "", deadline)
            finally:
                os.close(target)


def _verify_copy(root, document, deadline):
    """Verify every prepared copy entry and detect observed metadata changes."""
    _remaining(deadline)
    rows, stamps = [], {}
    with snapshot._protected_root(root) as fd:
        _private(fd)
        mount = snapshot._mount_id(fd)
        snapshot._local_mount(mount)
        with snapshot._protected_root(root.parent) as parent:
            if snapshot._mount_id(parent) != mount:
                _reject()
        state = snapshot._state(os.fstat(fd))
        snapshot._walk(fd, mount, "", rows, stamps, [0], hash_files=True)
        if sorted(rows, key=lambda row: row["path"]) != document["inventory"]:
            _reject()
        for observed in stamps.values():
            mode = observed[2]
            if (observed[-2:] != (os.geteuid(), os.getegid())
                    or stat.S_IMODE(mode) != (0o700 if stat.S_ISDIR(mode) else 0o600)):
                _reject()
        with snapshot._protected_root(root) as reopened:
            snapshot._check_object(reopened, mount, state)
            second = {}
            snapshot._walk(reopened, mount, "", [], second, [0], hash_files=False)
            if second != stamps:
                _reject()
        snapshot._check_object(fd, mount, state)
    _remaining(deadline)


def _native_time(value):
    """Normalize an actual upstream RFC3339 UTC timestamp conservatively."""
    if type(value) is not str or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z", value) is None:
        _reject()
    parsed = datetime.fromisoformat(value.removesuffix("Z") + "+00:00")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _metadata(root, role, row, mount):
    """Read a bounded native metadata file and corroborate its exact bytes."""
    if row["size"] > 65536 or row["size"] == 0:
        _reject()
    with snapshot._protected_root(root / role) as parent:
        if snapshot._mount_id(parent) != mount:
            _reject()
        fd = os.open("metadata.json", _READ_FLAGS, dir_fd=parent)
        try:
            info = os.fstat(fd)
            state = snapshot._state(info)
            snapshot._check_object(fd, mount, state)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != row["size"]:
                _reject()
            with os.fdopen(os.dup(fd), "rb") as stream:
                data = stream.read(65537)
            if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
                _reject()
            snapshot._check_object(fd, mount, state)
            value = json.loads(data.decode("utf-8"), object_pairs_hook=snapshot._members)
        finally:
            os.close(fd)
    return value


def _native_layout(root, document):
    """Require the known bounded native file layout and Trivy metadata schema.

    Metadata corroboration does not parse the database or authenticate its
    publisher. Trivy NextUpdate is used as a conservative refresh deadline,
    not an assertion that upstream defines it as a hard expiry.
    """
    rows = {row["path"]: row for row in document["inventory"]}
    if document["analyzer_id"] == _SEMGREP:
        if document["inputs"]["rules"]["schema"] != "semgrep-yaml-v1":
            _reject()
        if any(not path.endswith((".yaml", ".yml")) for path, row in rows.items()
               if row["kind"] == "file"):
            _reject()
        return
    expected = set()
    with snapshot._protected_root(root) as fd:
        mount = snapshot._mount_id(fd)
        for role, metadata in document["inputs"].items():
            filename, version, schema = _NATIVE[role]
            database, metadata_path = role + "/" + filename, role + "/metadata.json"
            expected.update((role, database, metadata_path))
            if (metadata["schema"] != schema or role not in rows
                    or rows[role]["kind"] != "directory"
                    or database not in rows or rows[database]["kind"] != "file"
                    or rows[database]["size"] <= 0 or metadata_path not in rows
                    or rows[metadata_path]["kind"] != "file"):
                _reject()
            value = _metadata(root, role, rows[metadata_path], mount)
            if (type(value) is not dict or not {"Version", "UpdatedAt", "NextUpdate"} <= set(value)
                    or not set(value) <= {"Version", "UpdatedAt", "NextUpdate", "DownloadedAt"}
                    or type(value["Version"]) is not int or value["Version"] != version
                    or _native_time(value["UpdatedAt"]) != metadata["built_at"]
                    or _native_time(value["NextUpdate"]) != metadata["expires_at"]):
                _reject()
    if set(rows) != expected:
        _reject()


def _shape(plan, selections, analyzers, minimum_free_bytes):
    """Validate the closed MVP profile and independently selected attempt paths."""
    if (type(plan) is not ScanPlan or plan.policy.image != _IMAGE
            or type(analyzers) is not tuple or not analyzers
            or any(item not in _VERSIONS for item in analyzers)
            or len(set(analyzers)) != len(analyzers)
            or type(selections) is not tuple or len(selections) != len(analyzers)
            or type(minimum_free_bytes) is not int
            or not 1 <= minimum_free_bytes <= 2**53 - 1):
        _reject()
    if (plan.source.parent != plan.output.parent or plan.source == plan.output
            or not plan.source.parent.is_relative_to(plan.workspace_root)
            or plan.source.parent == plan.workspace_root):
        _reject()
    identity = plan.policy.execution_identity
    if identity is None or (identity.uid, identity.gid) != (os.geteuid(), os.getegid()):
        _reject()
    for path in (plan.source.parent, plan.source, plan.output):
        private_directory(path)
    roots = []
    observed_roots = set()
    for selection in selections:
        if type(selection) is not IntelligenceSelection or not isinstance(selection.root, Path):
            _reject()
        path = _root_path(selection.root)
        if any(path.is_relative_to(other) or other.is_relative_to(path) for other in roots):
            _reject()
        with snapshot._protected_root(path) as fd:
            info = os.fstat(fd)
            key = (info.st_dev, info.st_ino)
            if key in observed_roots:
                _reject()
            observed_roots.add(key)
        roots.append(path)


def prepare_offline_intelligence(
    plan: ScanPlan, selections: tuple[IntelligenceSelection, ...], analyzers: tuple[str, ...],
    *, now: Callable, protected: Callable[[], bool], deadline: float, minimum_free_bytes: int,
) -> OfflineIntelligence:
    """Create one verified private intelligence copy per required analyzer.

    Original prepared inputs are never mounted. Keep a partially prepared
    attempt on failure, never reuse its stage, and do not remove anything
    until the independently controlled workspace cleanup boundary permits it.
    The absolute monotonic deadline is checked between bounded operations;
    the caller separately enforces the entire attempt deadline.

    :param plan: Independently checked base scanner plan.
    :param selections: Exact independent selections in required analyzer order.
    :param analyzers: Complete ordered required native analyzer identities.
    :param now: Independent current UTC clock collaborator.
    :param protected: Independent current ancestry, disjointness and writer protection.
    :param deadline: Absolute externally enforced monotonic attempt deadline.
    :param minimum_free_bytes: Positive independently selected spare capacity floor.
    :returns: Prepared private copy handle, not launch authority.
    :raises ScannerExecutionError: Invalid, unsafe or incomplete preparation.
    """
    try:
        _shape(plan, selections, analyzers, minimum_free_bytes)
        stage = plan.source.parent / _STAGE
        prepared = OfflineIntelligence(plan, selections, analyzers, stage, minimum_free_bytes)
        documents = [_verify_selection(prepared, selection, now=now, protected=protected,
                                       deadline=deadline) for selection in selections]
        if tuple(doc["analyzer_id"] for doc in documents) != analyzers:
            _reject()
        total = sum(row["size"] for doc in documents for row in doc["inventory"]
                    if row["kind"] == "file")
        with snapshot._protected_root(stage.parent) as parent:
            _private(parent)
            snapshot._local_mount(snapshot._mount_id(parent))
            capacity = os.fstatvfs(parent)
            if capacity.f_bavail * capacity.f_frsize < total + minimum_free_bytes:
                _reject()
            os.mkdir(_STAGE, 0o700, dir_fd=parent)
        for selection, document in zip(selections, documents, strict=True):
            _current(now, protected, deadline)
            destination = prepared.location(document["analyzer_id"])
            _copy_snapshot(selection, document, destination, deadline)
            _verify_copy(destination, document, deadline)
            _native_layout(destination, document)
            _verify_selection(prepared, selection, now=now, protected=protected, deadline=deadline)
        current = _current(now, protected, deadline)
        for document, selection in zip(documents, selections, strict=True):
            snapshot._policy(document, _policy(selection), current)
        return prepared
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError, KeyError,
            OverflowError, IndexError, RecursionError):
        raise ScannerExecutionError("offline intelligence preparation rejected") from None


def _mount_roles(plan, analyzers, stage):
    """Derive the fixed mount roles without reading or modifying host paths.

    This pure projection is shared with the independently selected mediator
    plan. It does not establish stable mount sources or authorize launch.
    """
    result = [(plan.source, "/tmp/lint", False),
              (Path(plan.policy.config_path), "/etc/noctis/central.yml", False),
              (plan.reports, "/tmp/noctis-reports", True)]
    if _SEMGREP in analyzers:
        result.append((stage / "semgrep" / "rules", _RULES, False))
    if _TRIVY in analyzers:
        result.append((stage / "trivy", _CACHE, True))
    return result


def _mounts(prepared):
    """Return only exact fixed host source, container destination and write roles."""
    return _mount_roles(prepared.plan, prepared.analyzers, prepared.stage)


def _reverify(prepared, now, protected, deadline, *, after_execution):
    """Recheck original selected bytes, freshness and applicable private copies."""
    if type(prepared) is not OfflineIntelligence:
        _reject()
    _shape(prepared.plan, prepared.selections, prepared.analyzers, prepared.minimum_free_bytes)
    if prepared.stage != prepared.plan.source.parent / _STAGE:
        _reject()
    private_directory(prepared.stage)
    documents = [_verify_selection(prepared, item, now=now, protected=protected,
                                   deadline=deadline) for item in prepared.selections]
    if tuple(doc["analyzer_id"] for doc in documents) != prepared.analyzers:
        _reject()
    for document in documents:
        analyzer = document["analyzer_id"]
        if not after_execution or analyzer == _SEMGREP:
            destination = prepared.location(analyzer)
            _verify_copy(destination, document, deadline)
            _native_layout(destination, document)
    current = _current(now, protected, deadline)
    for document, selection in zip(documents, prepared.selections, strict=True):
        snapshot._policy(document, _policy(selection), current)
    return {doc["analyzer_id"]: item.sha256
            for doc, item in zip(documents, prepared.selections, strict=True)}


def verify_image_volumes(observed: bytes) -> None:
    """Reject image-declared volumes in the bounded actual inspect projection.

    :param observed: Exact projected Docker Config.Volumes JSON.
    :raises ScannerExecutionError: Unexpected or invalid volume metadata.
    """
    try:
        if type(observed) is not bytes or not 1 <= len(observed) <= 65536:
            _reject()
        value = json.loads(observed.decode("ascii"), object_pairs_hook=snapshot._members)
        if value is not None and (type(value) is not dict or value):
            _reject()
    except (ApplicationError, ValueError, TypeError, RecursionError):
        raise ScannerExecutionError("unexpected offline scanner image volumes") from None


def offline_create_arguments(
    prepared: OfflineIntelligence, name: str, *, image_volumes: bytes,
    now: Callable, protected: Callable[[], bool], deadline: float,
) -> tuple[str, ...]:
    """Build the checked fixed candidate vector; never invoke the runtime.

    Retain the base security controls and central YAML identity. Override
    vendor-specific offline selectors with fixed environment values rather
    than arbitrary user arguments. The selected central YAML must also be
    independently reviewed for compatible policy; actual vendor behavior
    and native coverage remain unqualified until #459.

    :param prepared: Exact prepared attempt handle.
    :param name: Deterministic generation-specific container name.
    :param image_volumes: Actual pinned image Config.Volumes projection.
    :param now: Independent current UTC clock collaborator.
    :param protected: Independent current protection observation.
    :param deadline: Absolute monotonic attempt deadline.
    :returns: Candidate direct create vector, not an authorization grant.
    :raises ScannerExecutionError: Inconsistent candidate or input change.
    """
    try:
        verify_image_volumes(image_volumes)
        if type(name) is not str or not name.startswith("noctis-scan-"):
            _reject()
        generation = UUID(name.removeprefix("noctis-scan-"))
        if not generation.int or name != "noctis-scan-" + str(generation):
            _reject()
        _reverify(prepared, now, protected, deadline, after_execution=False)
        plan = prepared.plan
        identity = plan.policy.execution_identity
        verify_local_execution_identity(plan, identity)
        return _fixed_offline_vector(plan, name, prepared.analyzers, prepared.stage)
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError, KeyError):
        raise ScannerExecutionError("offline scanner launch preparation rejected") from None


def _fixed_offline_vector(plan, name, analyzers, stage):
    """Derive the same fixed offline vector for separately validated plans.

    No filesystem reads, authority checks or effects occur here. Callers
    must establish actual identity, current input integrity, stable mounts
    and independent admission before executing the result.
    """
    identity = plan.policy.execution_identity
    if identity is None:
        _reject()
    base = _create_arguments(plan, name, identity)
    extra = []
    for path, destination, writable in _mount_roles(plan, analyzers, stage)[3:]:
        extra.extend(("--mount", _mount(path, destination, readonly=not writable)))
    env = {
        "ENABLE_LINTERS": ",".join(analyzers),
        "REPOSITORY_SEMGREP_RULESETS_TYPE": "",
        "REPOSITORY_SEMGREP_RULESETS": _RULES,
        "REPOSITORY_SEMGREP_CONFIG_FILE": "LINTER_DEFAULT",
        "REPOSITORY_SEMGREP_ARGUMENTS": "--metrics=off --disable-version-check",
        "REPOSITORY_SEMGREP_COMMAND_REMOVE_ARGUMENTS": "",
        "REPOSITORY_TRIVY_CONFIG_FILE": "LINTER_DEFAULT",
        "REPOSITORY_TRIVY_ARGUMENTS": _TRIVY_ARGS,
        "REPOSITORY_TRIVY_COMMAND_REMOVE_ARGUMENTS": "",
        "REPOSITORY_TRIVY_FORWARD_EXCLUDED_DIRECTORIES": "false",
    }
    for key, value in env.items():
        extra.extend(("--env", key + "=" + value))
    return (*base[:-2], *extra, *base[-2:])


def _verify_mount_projection(observed, roles):
    """Compare bounded actual Docker mount metadata to the exact fixed roles.

    This is a pure metadata comparison, not effective mount enforcement.
    """
    if type(observed) is not bytes or not 1 <= len(observed) <= 65536:
        _reject()
    value = json.loads(observed.decode("utf-8"), object_pairs_hook=snapshot._members)
    expected = {destination: (str(path), writable)
                for path, destination, writable in roles}
    if type(value) is not list or len(value) != len(expected):
        _reject()
    actual = {}
    for row in value:
        if (type(row) is not dict or not {"Type", "Source", "Destination", "RW", "Propagation"} <= set(row)
                or not set(row) <= {"Type", "Source", "Destination", "RW", "Propagation",
                                    "Mode", "Name", "Driver"}
                or row["Type"] != "bind" or row["Propagation"] != "rprivate"
                or type(row["RW"]) is not bool or row.get("Name", "") or row.get("Driver", "")
                or row["Destination"] in actual):
            _reject()
        actual[row["Destination"]] = (row["Source"], row["RW"])
    if actual != expected:
        _reject()
    return actual


def observe_offline_mounts(
    prepared: OfflineIntelligence, observed: bytes, *, now: Callable,
    protected: Callable[[], bool], deadline: float,
) -> dict:
    """Corroborate actual exact-created-container mount metadata before start.

    This independently rechecks inputs and compares every observed mount;
    no additional volume, writable original, or alias is accepted. Docker
    metadata alone does not prove effective kernel mounts or authorization.

    :param prepared: Exact prepared attempt handle.
    :param observed: Actual exact container Mounts JSON projection.
    :param now: Independent current UTC clock collaborator.
    :param protected: Independent current protection observation.
    :param deadline: Absolute monotonic attempt deadline.
    :returns: Bounded transient observation, separate from snapshot selection.
    :raises ScannerExecutionError: Missing, unsafe or changed observed inputs.
    """
    try:
        if (type(prepared) is not OfflineIntelligence or type(observed) is not bytes
                or not 1 <= len(observed) <= 65536):
            _reject()
        actual = _verify_mount_projection(observed, _mounts(prepared))
        pins = _reverify(prepared, now, protected, deadline, after_execution=False)
        return {"snapshot_sha256": pins,
                "mounts": [{"destination": dest, "writable": actual[dest][1]}
                           for dest in sorted(actual)]}
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError, KeyError, RecursionError):
        raise ScannerExecutionError("offline scanner mount observation rejected") from None


def observe_offline_after_quiescence(
    prepared: OfflineIntelligence, *, now: Callable, protected: Callable[[], bool],
    quiescent: Callable[[], bool], deadline: float,
) -> dict:
    """Recheck original intelligence and read-only rule copy after the attempt.

    Never inspect or promote the scanner-writable Trivy cache as trusted
    intelligence. Keep it private to this attempt for governed cleanup.
    Actual former-writer quiescence must be independently established;
    neither process exit nor Docker removal alone is sufficient.

    :param prepared: Exact prepared attempt handle.
    :param now: Independent current UTC clock collaborator.
    :param protected: Independent current protection observation.
    :param quiescent: Independent former-writer observation.
    :param deadline: Absolute monotonic observation deadline.
    :returns: Exact corroborated original record digests, not analyzer coverage.
    :raises ScannerExecutionError: Missing protection, quiescence or changed data.
    """
    try:
        if not callable(quiescent) or quiescent() is not True:
            _reject()
        pins = _reverify(prepared, now, protected, deadline, after_execution=True)
        if quiescent() is not True:
            _reject()
        return {"snapshot_sha256": pins, "originals_unchanged": True}
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError, KeyError):
        raise ScannerExecutionError("offline intelligence final observation rejected") from None
