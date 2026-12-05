"""Recover UUID-keyed project onboarding under ADR-126.

A durable pending registry record owns the name and UUID before any
settings publication. Never replace operator configuration or infer that
missing established state authorizes creation. All collaborators are trusted
local policy or independently scoped remote occupancy ports.
"""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from noctis_lorica.coordinated_names import AllocationAuthorizer, AllocationRequest, NameClaim, _reserve_one
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.deployment_loader import MAX_CONFIGURATION_BYTES, _decode
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_publication import _rename_noreplace
from noctis_lorica.project_configuration import validate_project_settings
from noctis_lorica.project_registry import ProjectRecord
from noctis_lorica.record_publication import _directory_identity, _parent, _target
from noctis_lorica.registry_mutation import JsonRegistryWriter, RegistryMutation
from noctis_lorica.registry_reader import MAX_PROJECTS, RegistrySnapshot, _read
from noctis_lorica.storage_preflight import StorageIdentity


class ProjectRegistrationError(ApplicationError):
    """Indicate a blocked or incomplete registration without reflecting inputs."""


class UncertainProjectSettings(ProjectRegistrationError):
    """Indicate a settings publication whose effect requires reconciliation."""


@dataclass(frozen=True, slots=True, repr=False)
class RegistrationResult:
    """Return a complete settings observation or an unchanged inactive owner."""

    record: ProjectRecord
    status: Literal["initialized", "existing", "inactive"]


# Trusted local authorization receives exact current inventory and request,
# the owner (or proposed new record), phase, and validated settings or None.
# Recovery phases require independent former-writer quiescence and history.
RegistrationAuthorizer = Callable[[RegistrySnapshot, AllocationRequest, ProjectRecord, str, dict | None], bool]


def _parts(record: ProjectRecord) -> tuple[str, ...]:
    """Derive the operator settings path from an immutable registry UUID."""
    return "config", "projects", record.project_id + ".json"


def _stage(record: ProjectRecord) -> str:
    """Derive the exact private staging name for this pending project."""
    return ".noctis-project-init-" + record.project_id


def _observe(identity: StorageIdentity, record: ProjectRecord, deployment: dict) -> dict | None:
    """Read protected settings, or distinguish absence from unsafe state.

    Require existing operator-provisioned parents. A surviving stage is
    unresolved evidence, including when an operator file also exists.
    The caller must independently reconcile it before a later invocation.

    :param identity: Independently verified storage.
    :param record: Exact current or proposed registry identity.
    :param deployment: Independently validated current deployment document.
    :returns: Validated settings, or None for observed absence.
    :raises ApplicationError: Unsafe, invalid or ambiguous configuration.
    """
    parts = _parts(record)
    try:
        with _parent(identity, parts) as parent:
            directory = _directory_identity(parent, identity.device)
            if _target(parent, _stage(record), identity.device) is not None:
                raise ProjectRegistrationError("unresolved project settings stage")
            target = _target(parent, parts[-1], identity.device)
            if target is None:
                with _parent(identity, parts) as fresh:
                    if (_directory_identity(fresh, identity.device) != directory
                            or _target(fresh, parts[-1], identity.device) is not None
                            or _target(fresh, _stage(record), identity.device) is not None):
                        raise ProjectRegistrationError("project settings observation changed")
                return None
            data, _ = _read(parent, parts[-1], identity, MAX_CONFIGURATION_BYTES)
            with _parent(identity, parts) as fresh:
                if (_directory_identity(fresh, identity.device) != directory
                        or _target(fresh, parts[-1], identity.device) != target
                        or _target(fresh, _stage(record), identity.device) is not None):
                    raise ProjectRegistrationError("project settings observation changed")
        document = _decode(data)
        validate_project_settings(document, deployment=deployment, expected_project_id=record.project_id)
        return document
    except (OSError, ValueError, ApplicationError):
        raise ProjectRegistrationError("project settings missing parents, invalid or unresolved") from None


def _create(identity: StorageIdentity, record: ProjectRecord, document: dict, *, mode: int) -> None:
    """Publish the minimal settings exclusively, with no replacement fallback.

    Stage in the exact protected parent, flush bytes and mode, then use
    Linux RENAME_NOREPLACE and flush the parent. Keep failed stage evidence
    for explicit reconciliation; never sweep or overwrite an operator file.

    :param identity: Independently verified storage.
    :param record: Durable exact pending registration.
    :param document: Validated minimal inherited settings.
    :param mode: Explicit protected mode.
    :raises UncertainProjectSettings: Staging/publication attempted but incomplete.
    """
    parts, stage = _parts(record), _stage(record)
    data = json.dumps(document, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    attempted = False
    try:
        with _parent(identity, parts) as parent:
            directory = _directory_identity(parent, identity.device)
            if (_target(parent, parts[-1], identity.device) is not None
                    or _target(parent, stage, identity.device) is not None):
                raise ProjectRegistrationError("project settings creation conflict")
            attempted = True
            descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                 | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=parent)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())
            staged = _target(parent, stage, identity.device)
            if staged is None or staged[3] != len(data):
                raise ProjectRegistrationError("project settings stage changed")
            with _parent(identity, parts) as fresh:
                if (_directory_identity(fresh, identity.device) != directory
                        or _target(fresh, stage, identity.device) != staged
                        or _target(fresh, parts[-1], identity.device) is not None):
                    raise ProjectRegistrationError("project settings destination changed")
            _rename_noreplace(parent, stage, parts[-1])
            os.fsync(parent)
            with _parent(identity, parts) as fresh:
                target = _target(fresh, parts[-1], identity.device)
                if (_directory_identity(fresh, identity.device) != directory
                        or target is None or target[:4] != staged[:4]
                        or _target(fresh, stage, identity.device) is not None):
                    raise ProjectRegistrationError("project settings publication changed")
    except (OSError, ValueError, AttributeError, ApplicationError):
        if attempted:
            raise UncertainProjectSettings("project settings publication incomplete; reconcile durable state") from None
        raise ProjectRegistrationError("project settings creation rejected") from None


def _permit(authorize: RegistrationAuthorizer, snapshot: RegistrySnapshot, request: AllocationRequest,
            record: ProjectRecord, phase: str, settings: dict | None) -> None:
    """Require current independent exact phase authority, not a caller flag."""
    try:
        allowed = authorize(snapshot, request, record, phase, settings)
    except Exception:
        raise ProjectRegistrationError("project initialization authority unavailable") from None
    if allowed is not True:
        raise ProjectRegistrationError("project initialization denied")


def _deployment(current_deployment: Callable[[], dict], identity: StorageIdentity) -> dict:
    """Get independently validated current deployment settings locally."""
    try:
        value = current_deployment()
        if not isinstance(value, dict) or value["deployment_id"] != identity.deployment_id:
            raise ProjectRegistrationError("project deployment mismatch")
        return value
    except Exception:
        raise ProjectRegistrationError("project deployment unavailable") from None


def register_project(
    identity: StorageIdentity, *, registry_id: str, request: AllocationRequest,
    claims: tuple[NameClaim, ...], current_deployment: Callable[[], dict],
    authorize_allocation: AllocationAuthorizer, authorize_initialization: RegistrationAuthorizer,
    timeout_seconds: float = 30, mode: int = 0o600,
) -> RegistrationResult:
    """Register one admitted source and create minimal editable settings once.

    Hold name-allocation coordination through allocation and completion. The
    existing allocator performs read-only occupancy outside registry locking.
    The pending v5 registration atomically retains UUID and name. Under a
    fresh registry scope, inspect existing settings and publish an absent
    minimal document exclusively. A prior pending record requires explicit
    current recovery authority, including quiescence and independent proof
    of prior initialization provenance/absence; presence alone is not proof.
    Legacy or complete records with missing settings fail closed. Inactive
    owners return unchanged and are never reactivated. After settings
    readback and current authority, publish complete in the same UUID record.

    Authorizers must use bounded local inputs, never nested registry locking
    or external I/O. Independently qualify storage and source/destination
    authority, complete current claims, stable settings layout and current
    deployment; no credential lookup or remote mutation occurs. No automatic
    cleanup, retry, rollback, lost-registry repair or missing-file reset.

    :param identity: Independently verified storage identity.
    :param registry_id: Independent expected initialized registry UUID.
    :param request: Single exact admitted source and destination selection.
    :param claims: Complete current validated bootstrap claims.
    :param current_deployment: Trusted current validated deployment loader.
    :param authorize_allocation: Existing exact-candidate local authorization.
    :param authorize_initialization: Separate trusted phase-specific authority.
    :param timeout_seconds: Lock contention budget, not an operation deadline.
    :param mode: Protected exact publication mode for new records/settings.
    :returns: Initialized, existing or inactive record after normal release.
    :raises ApplicationError: Denied, unsafe, corrupt or uncertain operation.
    """
    if (type(identity) is not StorageIdentity or type(request) is not AllocationRequest
            or type(claims) is not tuple or len(claims) > MAX_PROJECTS
            or any(type(item) is not NameClaim for item in claims)
            or len({item.source for item in claims}) != len(claims)
            or not callable(current_deployment) or not callable(authorize_allocation)
            or not callable(authorize_initialization)
            or type(mode) is not int or mode not in (0o600, 0o640, 0o660)):
        raise ProjectRegistrationError("invalid registration input")
    writer = JsonRegistryWriter(identity, registry_id=registry_id, timeout_seconds=timeout_seconds, mode=mode)
    coordinator = FilesystemCoordinator(identity)
    created = False

    def reserve(mutation: RegistryMutation, selected: AllocationRequest, name: str) -> ProjectRecord:
        """Publish pending identity only after independent first-use and absence checks."""
        nonlocal created

        def prepare(snapshot: RegistrySnapshot, candidate: ProjectRecord) -> bool:
            """Check exact proposed UUID settings absence before any publication."""
            deployment = _deployment(current_deployment, identity)
            if snapshot.by_id(candidate.project_id) is not None or _observe(identity, candidate, deployment) is not None:
                raise ProjectRegistrationError("proposed UUID settings already occupied")
            _permit(authorize_initialization, snapshot, selected, candidate, "reserve", None)
            return True

        record = mutation.register_pending(selected.source, selected.metadata, name, authorize=prepare)
        created = True
        return record

    with coordinator.acquire(LockKey("name-allocation"), timeout_seconds=timeout_seconds):
        expected = _reserve_one(writer, request, claims, authorize_allocation, reserve=reserve)
        with writer.transaction() as mutation:
            snapshot = mutation.snapshot
            record = snapshot.by_source(request.source)
            if record != expected:
                raise ProjectRegistrationError("registry changed during registration")
            if record.lifecycle != "active":
                return RegistrationResult(record, "inactive")
            deployment = _deployment(current_deployment, identity)
            observed = _observe(identity, record, deployment)
            if record.initialization_state != "pending":
                if observed is None:
                    raise ProjectRegistrationError("established project settings missing")
                _permit(authorize_initialization, snapshot, request, record, "existing", observed)
                return RegistrationResult(record, "existing")
            phase = "create" if created else ("recover_missing" if observed is None else "recover_existing")
            if created and observed is not None:
                raise ProjectRegistrationError("unexpected settings for new pending project")
            _permit(authorize_initialization, snapshot, request, record, phase, observed)
            if observed is None:
                document = {"schema_version": 1, "deployment_id": record.deployment_id,
                            "project_id": record.project_id, "overrides": {}}
                validate_project_settings(document, deployment=deployment, expected_project_id=record.project_id)
                _create(identity, record, document, mode=mode)
                observed = _observe(identity, record, _deployment(current_deployment, identity))
                if observed != document:
                    raise UncertainProjectSettings("new project settings readback differs")
            # Completion can also reconcile a previously published, edited file.
            # Never write existing settings; a current second read protects the
            # verified identity/contents against observable concurrent edits.
            def complete(current: RegistrySnapshot, owner: ProjectRecord) -> bool:
                """Revalidate local settings and exact current completion authority."""
                fresh = _observe(identity, owner, _deployment(current_deployment, identity))
                if fresh is None or fresh != observed:
                    return False
                _permit(authorize_initialization, current, request, owner, "complete", fresh)
                return True

            result = mutation.complete_initialization(record, authorize=complete)
        return RegistrationResult(result, "initialized")
