"""Explicit first-use registry creation under ADR-104.

The caller independently establishes new deployment history and quiescence.
Local checks cannot prove historical absence or shared-storage correctness.
"""

import os
from typing import Callable

from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.registry_reader import (
    JsonRegistryReader, _child, _root, registry_marker,
)
from noctis_lorica.storage_preflight import StorageIdentity, StoragePreflightError


class RegistryInitializationError(ApplicationError):
    """Indicate rejected initial creation; never imply permission to repair."""


class IndeterminateInitializationError(RegistryInitializationError):
    """Indicate possible persistent creation; require reconciliation before reuse."""


def _empty_root(root: int, identity: StorageIdentity) -> None:
    """Reject all evidence of prior use, unexpected entries and unsafe layout.

    Only the provisioned marker, registry lock rendezvous and optional empty
    reserved areas are allowed. Enumeration stops at the first unexpected entry.

    :param root: Verified root descriptor.
    :param identity: Independent local storage observation.
    :raises RegistryInitializationError: Nonempty or unexpected layout.
    :raises OSError: Directory access failed.
    """
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.name not in (".noctis-storage-identity", "locks", "config", "reports", "runs"):
                raise RegistryInitializationError("unexpected initial storage entry")
    with _child(root, "locks", identity) as locks:
        with os.scandir(locks) as entries:
            for entry in entries:
                if entry.name != LockKey("registry").filename:
                    raise RegistryInitializationError("unexpected initial coordination history")
    for name in ("config", "reports", "runs"):
        try:
            os.stat(name, dir_fd=root, follow_symlinks=False)
        except FileNotFoundError:
            continue
        with _child(root, name, identity) as directory:
            with os.scandir(directory) as entries:
                if next(entries, None) is not None:
                    raise RegistryInitializationError("initial storage area is not empty")


def initialize_registry(
    identity: StorageIdentity,
    registry_id: str,
    *,
    authorize_empty: Callable[[StorageIdentity, str], bool],
    timeout_seconds: float = 30,
    directory_mode: int = 0o700,
    marker_mode: int = 0o600,
) -> None:
    """Create a new empty registry exactly once, never repair an existing one.

    The trusted caller retains the selected registry UUID independently before
    invoking this function and establishes genuine first use and exclusive
    maintenance authority across all other phases. The registry lock serializes
    cooperating initializers and writers, but does not stop other phase locks.
    Only optional empty reserved areas are admitted; keep initial operator
    configuration outside the root until initialization completes.

    Creation is deliberately fail-closed, not a multi-object transaction.
    Once directory creation is attempted, any failure is indeterminate. Leave
    all artifacts in place for operator reconciliation. Directory permissions
    are subject to umask and inherited group/ACL policy. The marker is created
    exclusively and flushed last. No existing record is replaced.

    :param identity: Independently verified local storage observation.
    :param registry_id: Independently selected, retained canonical registry UUID.
    :param authorize_empty: Trusted first-use and quiescence check for exact identities.
    :param timeout_seconds: Registry lock contention budget.
    :param directory_mode: Requested directory mode, 0700, 0750 or 0770.
    :param marker_mode: Exact marker mode, 0600, 0640 or 0660.
    :raises RegistryInitializationError: Rejected before registry creation.
    :raises IndeterminateInitializationError: Creation attempted; inspect actual state.
    """
    attempted = False
    try:
        if (type(identity) is not StorageIdentity or not callable(authorize_empty)
                or type(directory_mode) is not int or directory_mode not in (0o700, 0o750, 0o770)
                or type(marker_mode) is not int or marker_mode not in (0o600, 0o640, 0o660)):
            raise RegistryInitializationError("invalid registry initialization inputs")
        marker = registry_marker(identity, registry_id)
        with FilesystemCoordinator(identity).acquire(
                LockKey("registry"), timeout_seconds=timeout_seconds):
            with _root(identity) as root:
                _empty_root(root, identity)
            try:
                authorized = authorize_empty(identity, registry_id)
            except Exception:
                raise RegistryInitializationError("registry initialization authority unavailable") from None
            if authorized is not True:
                raise RegistryInitializationError("registry initialization denied")
            with _root(identity) as root:
                _empty_root(root, identity)
                attempted = True
                os.mkdir("registry", directory_mode, dir_fd=root)
                os.fsync(root)
                with _child(root, "registry", identity) as registry:
                    os.mkdir("projects", directory_mode, dir_fd=registry)
                    with _child(registry, "projects", identity) as projects:
                        os.fsync(projects)
                    os.fsync(registry)
                    fd = os.open("identity", os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                 | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=registry)
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(marker)
                        stream.flush()
                        os.fchmod(stream.fileno(), marker_mode)
                        os.fsync(stream.fileno())
                    os.fsync(registry)
                os.fsync(root)
            snapshot = JsonRegistryReader(identity, registry_id=registry_id).read()
            if snapshot.records:
                raise RegistryInitializationError("new registry is not empty")
    except (ApplicationError, StoragePreflightError, OSError, TypeError, ValueError):
        if attempted:
            raise IndeterminateInitializationError("registry initialization outcome uncertain") from None
        raise RegistryInitializationError("registry initialization rejected") from None
