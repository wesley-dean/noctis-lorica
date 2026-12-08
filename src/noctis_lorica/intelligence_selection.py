"""Bind bounded prepared-intelligence references to independent scan intent.

This ADR-172 selection layer validates nonsecret metadata, not native
analysis or upstream authenticity. Exact canonical record bytes remain in
an independently retained protected directory; they are never embedded in
the executable request. Reading a historical configuration is pure and
does not require retained files or current freshness. Operational callers
must independently establish actual protection, clock and disjointness;
this module does not issue authority or dispatch a scanner.
"""

import json
import os
import stat

from noctis_lorica import prepared_intelligence as snapshot
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.storage_preflight import _READ_FLAGS, _root_path

REFERENCE_IMAGE = "ghcr.io/oxsecurity/megalinter-security"
NATIVE_VERSIONS = {"REPOSITORY_SEMGREP": "1.182.1", "REPOSITORY_TRIVY": "0.76.1"}
ROLE_SCHEMAS = {"rules": "semgrep-yaml-v1", "db": "trivy-db-v2",
                "java-db": "trivy-java-db-v1"}
MAX_SELECTION_BYTES = 65536


class IntelligenceSelectionError(ConfigurationError):
    """Indicate a missing, mismatched or unsafe independent intelligence pin."""


def _reject():
    """Raise a fixed diagnostic without reflecting selected metadata."""
    raise IntelligenceSelectionError("prepared intelligence selection rejected")


def _path(value):
    """Accept an exact absolute path, without resolving a symbolic link."""
    if type(value) is not str:
        _reject()
    return _root_path(value)


def _overlap(left, right):
    """Compare lexical containment; actual mount alias protection is external."""
    return left.is_relative_to(right) or right.is_relative_to(left)


def _canonical(value):
    """Encode bounded selection metadata without ambiguous JSON representation."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def parse_intelligence_selection(value: object) -> bytes:
    """Validate the closed version-one independently selected reference profile.

    The returned canonical bytes are immutable and suitable for comparison
    with the original header and separately issued phase selection. Each
    analyzer has exactly one digest-named protected metadata file outside
    its snapshot root. The selected native versions, schemas and limits
    match the existing dormant ADR-171 reference adapter. No file is read.

    :param value: Decoded, nonsecret operator-selected reference profile.
    :returns: Exact canonical selection bytes, not an execution grant.
    :raises IntelligenceSelectionError: Unsupported or ambiguous selection.
    """
    try:
        if (type(value) is not dict or set(value) !=
                {"schema_version", "minimum_free_bytes", "analyzers"}
                or type(value["schema_version"]) is not int or value["schema_version"] != 1
                or type(value["minimum_free_bytes"]) is not int
                or not 1 <= value["minimum_free_bytes"] <= 2**53 - 1):
            _reject()
        rows = value["analyzers"]
        if type(rows) is not dict or not rows or not set(rows) <= NATIVE_VERSIONS.keys():
            _reject()
        roots, records = [], []
        for analyzer, row in rows.items():
            if type(row) is not dict or set(row) != {"root", "record_path", "sha256", "expected"}:
                _reject()
            root, record = _path(row["root"]), _path(row["record_path"])
            snapshot._digest(row["sha256"])
            if record.name != row["sha256"] + ".json":
                _reject()
            roots.append(root)
            records.append(record)
            expected = row["expected"]
            if (type(expected) is not dict or set(expected) !=
                    {"snapshot_id", "analyzer_id", "analyzer_version", "local_image_id", "inputs"}
                    or expected["analyzer_id"] != analyzer
                    or expected["analyzer_version"] != NATIVE_VERSIONS[analyzer]):
                _reject()
            snapshot._text(expected["snapshot_id"])
            image = expected["local_image_id"]
            if type(image) is not str or not image.startswith("sha256:"):
                _reject()
            snapshot._digest(image[7:])
            inputs = expected["inputs"]
            if type(inputs) is not dict:
                _reject()
            roles = set(inputs)
            if not ((analyzer == "REPOSITORY_SEMGREP" and roles == {"rules"})
                    or (analyzer == "REPOSITORY_TRIVY" and roles in ({"db"}, {"db", "java-db"}))):
                _reject()
            for role, policy in inputs.items():
                if (type(policy) is not dict or set(policy) != {"schema", "max_age_seconds"}
                        or policy["schema"] != ROLE_SCHEMAS[role]
                        or type(policy["max_age_seconds"]) is not int
                        or not 1 <= policy["max_age_seconds"] <= snapshot.MAX_AGE_SECONDS):
                    _reject()
        paths = roots + records
        if any(_overlap(left, right) for index, left in enumerate(paths)
               for right in paths[index + 1:]):
            _reject()
        guard_nonsecret_json(value)
        canonical = _canonical(value)
        if len(canonical) > MAX_SELECTION_BYTES:
            _reject()
        return canonical
    except (ApplicationError, ValueError, TypeError, KeyError, RecursionError):
        raise IntelligenceSelectionError("prepared intelligence selection rejected") from None


def check_intelligence_scope(selection: bytes, *, expected_analyzers, local_image_id,
                             excluded_roots=()) -> dict:
    """Corroborate the complete selected reference profile against actual intent.

    Require exact analyzer membership and the same independently pinned local
    image for every input. Neither an extra selected analyzer nor an omitted
    required analyzer is allowed. The configured snapshot roots and metadata
    records must be lexically disjoint from all selected runtime exclusions.

    :param selection: Canonical bytes from the closed selection validator.
    :param expected_analyzers: Ordered independently required analyzer IDs.
    :param local_image_id: Independently pinned exact local image identity.
    :param excluded_roots: Explicit absolute protected runtime paths.
    :returns: Fresh validated decoded reference profile.
    :raises IntelligenceSelectionError: Any scope, image or path mismatch.
    """
    try:
        if type(selection) is not bytes or not 1 <= len(selection) <= MAX_SELECTION_BYTES:
            _reject()
        value = json.loads(selection.decode("ascii"), object_pairs_hook=snapshot._members)
        if parse_intelligence_selection(value) != selection:
            _reject()
        rows = value["analyzers"]
        if (type(expected_analyzers) not in (list, tuple)
                or any(type(item) is not str for item in expected_analyzers)
                or len(expected_analyzers) != len(rows) or set(expected_analyzers) != set(rows)):
            _reject()
        exclusions = tuple(_root_path(path) for path in excluded_roots)
        for row in rows.values():
            if (row["expected"]["local_image_id"] != local_image_id
                    or any(_overlap(_path(row[key]), path)
                           for key in ("root", "record_path") for path in exclusions)):
                _reject()
        return value
    except (ApplicationError, ValueError, TypeError, KeyError, RecursionError):
        raise IntelligenceSelectionError("prepared intelligence scope rejected") from None


def read_pinned_record(row: dict, *, known_credentials=()) -> snapshot.PreparedIntelligence:
    """Read the exact retained canonical record through protected descriptors.

    This reader is independent of scan freshness so historical audit can
    obtain the retained bytes without requiring live rules or databases.
    The caller must supply a row from the validated independent selection.
    No file is copied, created, refreshed or modified. Operator-controlled
    retention and exclusion of competing writers remain prerequisites.

    :param row: Validated reference row including the independent digest.
    :param known_credentials: Explicit known values for disclosure checks.
    :returns: Validated exact canonical snapshot metadata bytes.
    :raises IntelligenceSelectionError: Absent, changed or unsafe record.
    """
    try:
        path = _path(row["record_path"])
        snapshot._digest(row["sha256"])
        if path.name != row["sha256"] + ".json":
            _reject()
        with snapshot._protected_root(path.parent) as parent:
            parent_state = snapshot._state(os.fstat(parent))
            parent_mount = snapshot._mount_id(parent)
            fd = os.open(path.name, _READ_FLAGS, dir_fd=parent)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                snapshot._protected(info)
                before = snapshot._state(info)
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or info.st_mode & 0o7000 or not 1 <= info.st_size <= snapshot.MAX_RECORD_BYTES
                        or snapshot._mount_id(stream.fileno()) != parent_mount):
                    _reject()
                raw = stream.read(snapshot.MAX_RECORD_BYTES + 1)
                if len(raw) != info.st_size or snapshot._state(os.fstat(stream.fileno())) != before:
                    _reject()
                with snapshot._protected_root(path.parent) as reopened:
                    if (snapshot._state(os.fstat(reopened)) != parent_state
                            or snapshot._mount_id(reopened) != parent_mount
                            or snapshot._state(os.stat(path.name, dir_fd=reopened,
                                                       follow_symlinks=False)) != before
                            or snapshot._state(os.fstat(parent)) != parent_state):
                        _reject()
        record = snapshot.parse_prepared_intelligence(raw, known_credentials=known_credentials)
        if record.sha256 != row["sha256"]:
            _reject()
        return record
    except (ApplicationError, OSError, ValueError, TypeError, KeyError, RuntimeError):
        raise IntelligenceSelectionError("prepared intelligence record unavailable") from None


def verify_intelligence_selection(selection: bytes, *, expected_analyzers, local_image_id,
                                  excluded_roots, now, known_credentials=()) -> tuple:
    """Observe the retained metadata against independent current compatibility policy.

    The actual file tree, capacity, native layout, launch and post-quiescence
    observations remain governed by the existing adapter and its independent
    supervisor. This metadata read cannot substitute for those checks.

    :param selection: Exact independent canonical selection.
    :param expected_analyzers: Complete ordered required analyzer inventory.
    :param local_image_id: Independently selected exact local image.
    :param excluded_roots: Explicit protected runtime paths.
    :param now: Independently maintained current aware UTC time.
    :param known_credentials: Explicit known values for disclosure checking.
    :returns: Validated canonical records in required analyzer order.
    :raises IntelligenceSelectionError: Missing, stale or incompatible metadata.
    """
    try:
        value = check_intelligence_scope(selection, expected_analyzers=expected_analyzers,
                                         local_image_id=local_image_id, excluded_roots=excluded_roots)
        records = []
        for analyzer in expected_analyzers:
            row = value["analyzers"][analyzer]
            record = read_pinned_record(row, known_credentials=known_credentials)
            snapshot._policy(record.document(), row["expected"], now)
            records.append(record)
        return tuple(records)
    except (ApplicationError, OSError, ValueError, TypeError, KeyError):
        raise IntelligenceSelectionError("prepared intelligence metadata rejected") from None
