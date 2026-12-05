"""Preserve incomplete scan evidence without changing the primary outcome.

ADR-119 composes independently classified scanner attempts with ADR-098,
ADR-115 and ADR-117. No scanner invocation, parser qualification, delivery
or durable checkpoint transition occurs here. An observed preservation
success never changes incomplete analysis into successful required work.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_publication import (
    GenerationPublisher, IndeterminateGenerationPublication, _directory_at,
)
from noctis_lorica.observation_protocol import (
    parse_observation_request, parse_observation_response,
)
from noctis_lorica.plugin_diagnostics import diagnose_failure
from noctis_lorica.record_publication import _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.report_inventory import build_staged_manifest
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.scan_manifest import GenerationIdentity, ScanManifest, _uuid
from noctis_lorica.storage_preflight import (
    StorageIdentity, _DIRECTORY_FLAGS, _open_root, _root_path,
)


class DiagnosticPreservationError(ApplicationError):
    """Indicate invalid inputs before a trusted incomplete attempt is established."""


class PreservationState(StrEnum):
    """Separate preservation evidence from primary scanner outcome.

    No-output observations never authorize consumption or imply a clean
    scan. Rejected preservation has unknown integrity/containment until
    independently assessed. Indeterminate publication requires explicit
    reconciliation of exact generation and stage identities.
    """

    PUBLISHED = "published"
    NO_REPORT_ROOT = "no_report_root"
    EMPTY_REPORT_ROOT = "empty_report_root"
    REJECTED = "rejected"
    INDETERMINATE = "indeterminate"


@dataclass(frozen=True, slots=True, repr=False)
class DiagnosticPreservation:
    """Retain a failed observation and separate bounded preservation result.

    The primary code is fixed by trusted classification, never exception
    text. The optional manifest is sensitive and is returned only after
    verified publication. A returned object is not a durable checkpoint.
    """

    generation: GenerationIdentity
    staging_id: str
    scan_outcome: str
    diagnostic_code: str
    preservation: PreservationState
    manifest: ScanManifest | None = field(default=None, repr=False)

    @property
    def complete(self) -> bool:
        """Incomplete scan work remains incomplete regardless of preservation."""
        return False


def _guard(authorized: Callable[[], bool], quiescent: Callable[[], bool]) -> None:
    """Require current authority and independently established quiescence.

    :param authorized: Current operation-specific authorization verifier.
    :param quiescent: Independent protection and former-writer verifier.
    :raises DiagnosticPreservationError: Either prerequisite is unverified.
    """
    if (not callable(authorized) or authorized() is not True
            or not callable(quiescent) or quiescent() is not True):
        raise DiagnosticPreservationError("diagnostic preservation authority unverified")


def _presence(output: Path) -> tuple:
    """Observe only the exact original report-root presence and emptiness.

    The trusted output parent must exist. Absence is established only
    by a missing child beneath that protected parent, not by a failed
    root open or an unsafe object. Do not follow links or read reports.

    :param output: Original validated scanner output-root path.
    :returns: Presence classification and observed parent/child metadata.
    :raises ApplicationError: Unsafe or changed report root.
    :raises OSError: Filesystem observation failed.
    """
    with _open_root(output) as parent:
        info = os.fstat(parent)
        if info.st_mode & 0o002:
            raise DiagnosticPreservationError("unsafe scanner output root")
        parent_stamp = _stamp(info)
        stamp = _directory_at(parent, REPORT_NAME, info.st_dev)
        if stamp is None:
            state = PreservationState.NO_REPORT_ROOT
        else:
            fd = os.open(REPORT_NAME, _DIRECTORY_FLAGS, dir_fd=parent)
            try:
                if _stamp(os.fstat(fd)) != stamp:
                    raise DiagnosticPreservationError("report root changed")
                with os.scandir(fd) as entries:
                    nonempty = next(entries, None) is not None
                if _stamp(os.fstat(fd)) != stamp:
                    raise DiagnosticPreservationError("report root changed")
                state = None if nonempty else PreservationState.EMPTY_REPORT_ROOT
            finally:
                os.close(fd)
        if (_stamp(os.fstat(parent)) != parent_stamp
                or _directory_at(parent, REPORT_NAME, info.st_dev) != stamp):
            raise DiagnosticPreservationError("report root changed")
        return state, parent_stamp, stamp


def preserve_incomplete_scan(
    identity: StorageIdentity, generation: GenerationIdentity, *, staging_id: str,
    provenance: dict, request: bytes, response: bytes | None,
    failure: ApplicationError | None = None,
    authorized: Callable[[], bool], quiescent: Callable[[], bool],
    intelligence: dict | None = None, known_credentials: tuple[str, ...] = (),
    before_publish: Callable[[ScanManifest], bool] | None = None,
) -> DiagnosticPreservation:
    """Preserve available original evidence for a trusted incomplete attempt.

    Trusted composition has already validated process/outcome correlation,
    independently established actual provenance, source correspondence,
    exclusive workspace and stage ownership, and verified that former
    writers (including daemon-owned containers) cannot continue. Supply
    either the original validated partial/failure response or an actual
    application invocation failure without trustworthy response bytes.
    Never silently downgrade malformed response bytes to no response.

    The report path is derived from the original request, not selected
    from plugin artifacts. Under the report-run lock, observe the exact
    output tree; a safely observed absent or empty root produces no
    synthetic generation. Otherwise stage the entire original tree,
    construct the canonical manifest, release the staging-owner lock,
    and let the publisher independently acquire and verify. On rejection
    retain any stage; on uncertain publication never retry or roll back.
    Caller owns durable outcome recording and independent eligibility.

    :param identity: Independently observed storage identity.
    :param generation: Exact original scan generation identity.
    :param staging_id: Fresh explicitly selected staging UUID.
    :param provenance: Independently established manifest provenance.
    :param request: Exact original validated scan request bytes.
    :param response: Process-validated response, or None for actual failure.
    :param failure: Actual application invocation failure if response absent.
    :param authorized: Current exact generation/stage authorization verifier.
    :param quiescent: Independent source and destination writer protection.
    :param intelligence: Optional independently observed analyzer versions.
    :param known_credentials: Explicit known disclosure values.
    :param before_publish: Optional trusted preparation gate, called after
        normal staging lock release and before publication. Managed scans
        must durably anchor the exact manifest digest through this gate.
    :returns: Original incomplete outcome with independent preservation status.
    :raises DiagnosticPreservationError: Invalid attempt identity or inputs.
    """
    try:
        req = parse_observation_request(request)
        params = req["parameters"]
        if (type(identity) is not StorageIdentity or type(generation) is not GenerationIdentity
                or generation.deployment_id != identity.deployment_id
                or req["operation"] != "scan" or req["instance_id"] != generation.scanner_instance_id
                or params["project_id"] != generation.project_id
                or params["generation_id"] != generation.generation_id
                or _uuid(staging_id) in (generation.project_id, generation.run_id, generation.generation_id)):
            raise DiagnosticPreservationError("invalid incomplete scan scope")
        if response is None:
            if not isinstance(failure, ApplicationError):
                raise DiagnosticPreservationError("unestablished invocation failure")
            outcome, code = "failure", diagnose_failure(failure).code
        else:
            if failure is not None:
                raise DiagnosticPreservationError("conflicting scanner attempt evidence")
            outcome = parse_observation_response(response, request=request)["outcome"]
            if outcome not in ("partial", "failure"):
                raise DiagnosticPreservationError("not an incomplete scan")
            code = "partial_result" if outcome == "partial" else "plugin_failure"
    except (ApplicationError, TypeError, ValueError, KeyError):
        raise DiagnosticPreservationError("invalid incomplete scan inputs") from None

    def result(state: PreservationState, manifest: ScanManifest | None = None) -> DiagnosticPreservation:
        """Keep primary failure and exact identities regardless of preservation result."""
        return DiagnosticPreservation(generation, staging_id, outcome, code, state, manifest)

    try:
        _guard(authorized, quiescent)
        output = _root_path(params["output_root"])
        storage = _root_path(identity.root)
        if output.is_relative_to(storage) or storage.is_relative_to(output):
            raise DiagnosticPreservationError("scanner output overlaps storage")
        publisher = GenerationPublisher(identity)
        parts = ("reports", generation.project_id, generation.run_id, generation.generation_id)
        with publisher.lock(generation):
            _guard(authorized, quiescent)
            with _parent(identity, parts) as parent:
                if _directory_at(parent, generation.generation_id, identity.device) is not None:
                    raise DiagnosticPreservationError("generation already exists")
            observed = _presence(output)
            state = observed[0]
            if state is not None:
                if _presence(output) != observed:
                    raise DiagnosticPreservationError("report root changed")
                _guard(authorized, quiescent)
            else:
                staged = stage_report_tree(identity, generation, output / REPORT_NAME,
                                           staging_id=staging_id, quiescent=quiescent)
                manifest = build_staged_manifest(
                    identity, staged, provenance=provenance, request=request, response=response,
                    quiescent=quiescent, intelligence=intelligence, known_credentials=known_credentials)
                if not manifest.document()["inventory"]:
                    raise DiagnosticPreservationError("report tree became empty")
                _guard(authorized, quiescent)
        if state is not None:
            _guard(authorized, quiescent)
            return result(state)
        if before_publish is not None and before_publish(manifest) is not True:
            raise DiagnosticPreservationError("manifest preparation unverified")
        _guard(authorized, quiescent)
        published = publisher.publish(
            staged, document=manifest.record, expected_sha256=manifest.sha256,
            authorized=authorized, quiescent=quiescent, known_credentials=known_credentials)
        return result(PreservationState.PUBLISHED, published)
    except IndeterminateGenerationPublication:
        return result(PreservationState.INDETERMINATE)
    except Exception:
        # Never turn a failed observation into success or reflect raw errors.
        # The caller must assess containment before further dependent work.
        return result(PreservationState.REJECTED)
