"""Provide descriptor-owned filesystem coordination under ADR-066.

All participants must use the same protected, stable lock directory and
verified locking filesystem. This is advisory coordination, not fencing.
"""

import errno
import fcntl
import hashlib
import json
import math
import os
import stat
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import ContextManager, Iterator, Protocol

from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import RegistryValidationError, _identifier, _text, _uuid
from noctis_lorica.storage_preflight import (
    StorageIdentity, StoragePreflightError, _DIRECTORY_FLAGS, _check_marker,
    _open_root, _root_path, storage_marker,
)

LOCK_DIRECTORY = "locks"
MAX_TIMEOUT_SECONDS = 86400
_POLL_SECONDS = 0.05


class CoordinationError(ApplicationError):
    """Indicate invalid or unavailable coordination with fixed diagnostics."""


class CoordinationTimeout(CoordinationError):
    """Indicate contention exceeded the requested acquisition budget."""


@dataclass(frozen=True, slots=True, repr=False)
class LockKey:
    """Identify an allocation, registry, report-run or destination lock.

    Name-allocation, registry and run-allocation have no components.
    Report-run components are project UUID and run UUID.
    Destination-project components are consumer instance and project UUID.
    Destination-stream components are consumer instance, project UUID,
    scanner instance and opaque analyzer ID, in that order. Names are
    never filesystem components. All locks are scoped by the storage root.
    """

    scope: str
    components: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject unknown scopes and malformed structured identities."""
        if type(self.components) is not tuple or type(self.scope) is not str:
            raise CoordinationError("invalid coordination key")
        if self.scope in ("registry", "run-allocation", "name-allocation") and not self.components:
            return
        if self.scope == "report-run" and len(self.components) == 2:
            try:
                _uuid(self.components[0])
                _uuid(self.components[1])
            except RegistryValidationError:
                raise CoordinationError("invalid coordination key") from None
            return
        if self.scope == "destination-project" and len(self.components) == 2:
            try:
                _identifier(self.components[0])
                _uuid(self.components[1])
            except RegistryValidationError:
                raise CoordinationError("invalid coordination key") from None
            return
        if self.scope != "destination-stream" or len(self.components) != 4:
            raise CoordinationError("invalid coordination key")
        consumer, project, scanner, analyzer = self.components
        try:
            _identifier(consumer)
            _uuid(project)
            _identifier(scanner)
            _text(analyzer)
        except RegistryValidationError:
            raise CoordinationError("invalid coordination key") from None

    @property
    def filename(self) -> str:
        """Return the versioned stable lock filename, not an ownership token."""
        encoded = json.dumps([1, self.scope, *self.components], ensure_ascii=True,
                             separators=(",", ":")).encode("ascii")
        return hashlib.sha256(encoded).hexdigest() + ".lock"


class Coordinator(Protocol):
    """Application-owned exclusive coordination port."""

    def acquire(self, key: LockKey, *, timeout_seconds: float) -> ContextManager[None]:
        """Return a context that holds the selected lock for its body."""
        ...


def _directory_info(fd: int, identity: StorageIdentity) -> tuple[int, int]:
    """Validate a directory and return its local device and inode."""
    info = os.fstat(fd)
    if (not stat.S_ISDIR(info.st_mode) or info.st_dev != identity.device
            or info.st_mode & 0o002):
        raise CoordinationError("unsafe coordination directory")
    return info.st_dev, info.st_ino


def _lock_info(info: os.stat_result, identity: StorageIdentity) -> tuple[int, int]:
    """Require an empty, single-link protected regular coordination file."""
    if (not stat.S_ISREG(info.st_mode) or info.st_dev != identity.device
            or info.st_nlink != 1 or info.st_mode & 0o7007 or info.st_size != 0):
        raise CoordinationError("unsafe coordination file")
    return info.st_dev, info.st_ino


@contextmanager
def _directory(identity: StorageIdentity) -> Iterator[int]:
    """Open the existing protected lock directory under the expected root.

    :param identity: Independent expected root observation.
    :yields: Descriptor valid for the context lifetime.
    :raises CoordinationError: Changed, missing or unsuitable storage.
    """
    with ExitStack() as stack:
        try:
            root = stack.enter_context(_open_root(_root_path(identity.root)))
            if _directory_info(root, identity) != (identity.device, identity.inode):
                raise CoordinationError("coordination storage root changed")
            _check_marker(root, storage_marker(identity.deployment_id, identity.storage_id), identity.device)
            fd = os.open(LOCK_DIRECTORY, _DIRECTORY_FLAGS, dir_fd=root)
            stack.callback(os.close, fd)
            _directory_info(fd, identity)
        except (OSError, ValueError, StoragePreflightError):
            raise CoordinationError("coordination storage unavailable") from None
        yield fd


def _recheck(identity: StorageIdentity, directory: int, fd: int, name: str) -> None:
    """Detect changed root, lock directory or lock file before use/release."""
    with _directory(identity) as current:
        if _directory_info(current, identity) != _directory_info(directory, identity):
            raise CoordinationError("coordination directory changed")
        if (_lock_info(os.fstat(fd), identity)
                != _lock_info(os.stat(name, dir_fd=current, follow_symlinks=False), identity)):
            raise CoordinationError("coordination file changed")


def _wait(fd: int, timeout: float) -> None:
    """Attempt nonblocking exclusive flock until the monotonic deadline.

    The budget bounds observed contention, not blocked filesystem syscalls.
    Zero performs one attempt. Other errors fail without retries.
    """
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError as error:
            if error.errno not in (errno.EAGAIN, errno.EWOULDBLOCK):
                raise CoordinationError("coordination acquisition failed") from None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise CoordinationTimeout("coordination acquisition timed out")
        time.sleep(min(_POLL_SECONDS, remaining))
        if time.monotonic() >= deadline:
            raise CoordinationTimeout("coordination acquisition timed out")


class FilesystemCoordinator:
    """Implement Linux advisory exclusive locks on stable file descriptions.

    Never remove or replace lock files, even after a crash. Callers must not
    fork or transfer descriptors while holding locks; close-on-exec is set.
    A remote lock loss or server restart requires stopping and reconciliation.
    """

    def __init__(self, identity: StorageIdentity):
        """Retain the trusted local storage observation without I/O."""
        if type(identity) is not StorageIdentity:
            raise CoordinationError("invalid coordination storage observation")
        self._identity = identity

    @contextmanager
    def acquire(self, key: LockKey, *, timeout_seconds: float) -> Iterator[None]:
        """Hold one exclusive lock until the context exits.

        Use independently opened descriptors, including for nested calls.
        After acquiring, recheck file and storage identity before yielding.
        Release failures supersede body failures: consequential work must
        reconcile rather than assume a clean outcome. No age-based breaking.

        :param key: Validated scope and structured identity.
        :param timeout_seconds: Finite contention budget, 0 through 86400.
        :yields: None while the lock is held by the current process.
        :raises CoordinationTimeout: Contended lock exceeded its budget.
        :raises CoordinationError: Invalid input or lock/storage failure.
        """
        if (type(key) is not LockKey or type(timeout_seconds) not in (int, float)
                or not 0 <= timeout_seconds <= MAX_TIMEOUT_SECONDS
                or not math.isfinite(timeout_seconds)):
            raise CoordinationError("invalid coordination acquisition arguments")
        identity, name = self._identity, key.filename
        with _directory(identity) as directory:
            try:
                fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
                             | os.O_NONBLOCK | os.O_CLOEXEC, 0o660, dir_fd=directory)
            except OSError:
                raise CoordinationError("cannot open coordination file") from None
            owner = os.getpid()
            acquired = False
            try:
                try:
                    _lock_info(os.fstat(fd), identity)
                    _wait(fd, timeout_seconds)
                    acquired = True
                    _recheck(identity, directory, fd, name)
                except OSError:
                    raise CoordinationError("coordination acquisition failed") from None
                yield
            finally:
                try:
                    if acquired:
                        if os.getpid() != owner:
                            raise CoordinationError("coordination descriptor inherited by child")
                        try:
                            _recheck(identity, directory, fd, name)
                        finally:
                            fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    raise CoordinationError("coordination release failed") from None
                finally:
                    os.close(fd)
