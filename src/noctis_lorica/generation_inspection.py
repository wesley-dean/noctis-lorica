"""Read explicitly selected historical report evidence without mutation.

ADR-118 separates namespace presence, declared provenance and actual
integrity. Trusted callers establish protected ancestry and writer
quiescence independently; metadata comparisons do not establish fencing.
"""

import hashlib
import os
from collections.abc import Callable

from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_publication import (
    ABANDONED_PREFIX, MANIFEST_NAME, _directory_at, _manifest_bytes,
)
from noctis_lorica.record_publication import _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.report_inventory import verify_report_inventory
from noctis_lorica.report_staging import REPORT_NAME, STAGING_PREFIX
from noctis_lorica.scan_manifest import ScanManifest, _uuid, parse_manifest
from noctis_lorica.storage_preflight import StorageIdentity, _DIRECTORY_FLAGS

MAX_GENERATION_SIBLINGS = 10_000


class GenerationInspectionError(ApplicationError):
    """Indicate invalid, unavailable, unsafe or inconsistent historical evidence."""


def _scope(project_id: str, run_id: str) -> tuple[str, ...]:
    """Derive a literal report-run path from distinct canonical UUIDs.

    :param project_id: Independently selected project UUID.
    :param run_id: Independently selected run UUID.
    :returns: Exact report-run components.
    :raises ApplicationError: Invalid or overlapping identity.
    """
    if _uuid(project_id) == _uuid(run_id):
        raise GenerationInspectionError("overlapping historical identities")
    return "reports", project_id, run_id


def _guard(quiescent: Callable[[], bool]) -> None:
    """Require caller-established independent protection and quiescence.

    :param quiescent: Independent current protection assertion.
    :raises GenerationInspectionError: Quiescence not established.
    """
    if not callable(quiescent) or quiescent() is not True:
        raise GenerationInspectionError("historical inspection quiescence unverified")


def _namespace(parent: int, identity: StorageIdentity, scope: tuple[str, ...]) -> dict:
    """Bound and observe sibling names and metadata without following links.

    Recognize private stages and quarantine names only to exclude them.
    Unexpected objects fail rather than silently yielding an incomplete list.

    :param parent: Open protected report-run directory.
    :param identity: Independently observed storage identity.
    :param scope: Exact report-run components.
    :returns: Sibling names and observed directory stamps.
    :raises ApplicationError: Invalid, unsafe or changed namespace.
    """
    rows = {}
    with os.scandir(parent) as entries:
        for entry in entries:
            name = entry.name
            if len(rows) >= MAX_GENERATION_SIBLINGS or name in rows:
                raise GenerationInspectionError("excessive or duplicate generation siblings")
            candidate = name
            for prefix in (STAGING_PREFIX, ABANDONED_PREFIX):
                if name.startswith(prefix):
                    candidate = name[len(prefix):]
                    break
            if _uuid(candidate) in scope[1:]:
                raise GenerationInspectionError("overlapping historical identities")
            stamp = _directory_at(parent, name, identity.device)
            if stamp is None:
                raise GenerationInspectionError("generation namespace changed")
            rows[name] = stamp
    return rows


def list_generations(identity: StorageIdentity, project_id: str, run_id: str, *,
                     quiescent: Callable[[], bool]) -> tuple[str, ...]:
    """List exact candidate generation IDs without inspecting their contents.

    Require the selected run directory to exist. Empty existing runs
    succeed with an empty list. Private staging and quarantine are not
    candidates. Reopen the run and reobserve its bounded namespace.
    Presence and lexical ordering prove neither publication nor freshness.

    :param identity: Independently observed protected storage.
    :param project_id: Exact project UUID; caller verifies registry membership.
    :param run_id: Exact run UUID.
    :param quiescent: Independent protection and quiescence guard.
    :returns: Candidate UUIDs in lexical order.
    :raises GenerationInspectionError: Invalid or incomplete observation.
    """
    try:
        scope = _scope(project_id, run_id)
        parts = (*scope, MANIFEST_NAME)
        _guard(quiescent)
        with _parent(identity, parts) as parent:
            stamp = _stamp(os.fstat(parent))
            rows = _namespace(parent, identity, scope)
            with _parent(identity, parts) as current:
                if (_stamp(os.fstat(current)) != stamp
                        or _namespace(current, identity, scope) != rows
                        or _stamp(os.fstat(current)) != stamp):
                    raise GenerationInspectionError("generation namespace changed")
            if _stamp(os.fstat(parent)) != stamp:
                raise GenerationInspectionError("generation namespace changed")
        _guard(quiescent)
        return tuple(sorted(name for name in rows if not name.startswith(".")))
    except (ApplicationError, OSError, ValueError, TypeError):
        raise GenerationInspectionError("generation listing rejected or incomplete") from None


def _snapshot(identity: StorageIdentity, parts: tuple[str, ...]) -> tuple:
    """Read a bounded protected manifest and exact sibling layout.

    Require precisely the original report root and protected manifest.
    Show observes metadata of the report root without reading contents.
    Reopen on every observation.

    :param identity: Independently observed storage identity.
    :param parts: Exact report-generation components.
    :returns: Manifest bytes and observed namespace metadata.
    :raises ApplicationError: Missing, unsafe or changed evidence.
    :raises OSError: Filesystem observation failed.
    """
    with _parent(identity, parts) as parent:
        parent_stamp = _stamp(os.fstat(parent))
        name = parts[-1]
        stamp = _directory_at(parent, name, identity.device)
        if stamp is None:
            raise GenerationInspectionError("generation unavailable")
        fd = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
        try:
            if _stamp(os.fstat(fd)) != stamp:
                raise GenerationInspectionError("generation changed")
            names = set()
            with os.scandir(fd) as entries:
                for entry in entries:
                    if entry.name not in (REPORT_NAME, MANIFEST_NAME) or entry.name in names:
                        raise GenerationInspectionError("unexpected generation layout")
                    names.add(entry.name)
            if names != {REPORT_NAME, MANIFEST_NAME}:
                raise GenerationInspectionError("incomplete generation layout")
            reports = _directory_at(fd, REPORT_NAME, identity.device)
            if reports is None:
                raise GenerationInspectionError("report root unavailable")
            document = _manifest_bytes(fd, identity.device)
            if (_stamp(os.fstat(fd)) != stamp
                    or _directory_at(fd, REPORT_NAME, identity.device) != reports
                    or _directory_at(parent, name, identity.device) != stamp
                    or _stamp(os.fstat(parent)) != parent_stamp):
                raise GenerationInspectionError("generation changed")
            return document, parent_stamp, stamp, reports
        finally:
            os.close(fd)


def inspect_generation(identity: StorageIdentity, project_id: str, run_id: str,
                       generation_id: str, *, quiescent: Callable[[], bool],
                       expected_sha256: str | None = None) -> tuple[ScanManifest, str, bool]:
    """Inspect a manifest or independently verify its complete report tree.

    Select the scope independently of the manifest. Its scanner instance
    is historical metadata, bound by the independently retained digest
    during verification. Noncanonical declarations may be inspected but
    never verified. Reobserve exact sibling bytes and namespace metadata.
    Successful comparison does not establish origin or delivery authority.

    :param identity: Independently observed storage identity.
    :param project_id: Exact project UUID; caller verifies registry membership.
    :param run_id: Exact run UUID.
    :param generation_id: Exact immutable generation UUID.
    :param quiescent: Independent protection and writer-quiescence guard.
    :param expected_sha256: Independent canonical manifest digest, or None
        for declaration inspection only.
    :returns: Validated manifest, raw observed byte SHA-256 and canonical flag.
    :raises GenerationInspectionError: Invalid, unsafe or differing evidence.
    """
    try:
        scope = _scope(project_id, run_id)
        if _uuid(generation_id) in scope[1:]:
            raise GenerationInspectionError("overlapping historical identities")
        parts = (*scope, generation_id)
        _guard(quiescent)
        observed = _snapshot(identity, parts)
        document = observed[0]
        manifest = parse_manifest(document)
        selected = manifest.identity
        if (selected.deployment_id, selected.project_id, selected.run_id,
                selected.generation_id) != (identity.deployment_id, project_id, run_id, generation_id):
            raise GenerationInspectionError("historical generation scope mismatch")
        if expected_sha256 is not None:
            verify_report_inventory(identity, selected, document=document,
                                    expected_sha256=expected_sha256, quiescent=quiescent)
        if _snapshot(identity, parts) != observed:
            raise GenerationInspectionError("generation changed during inspection")
        _guard(quiescent)
        return manifest, hashlib.sha256(document).hexdigest(), document == manifest.record
    except (ApplicationError, OSError, ValueError, TypeError):
        raise GenerationInspectionError("generation inspection rejected or incomplete") from None
