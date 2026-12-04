"""Check an existing operator-provisioned storage root under ADR-055.

The Linux adapter uses directory-relative, no-follow operations and a private
probe directory. It never initializes durable state or provisions storage.
The operator must protect the root and its ancestors against untrusted writers.
"""

import os
import re
import stat
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator
from uuid import UUID, uuid4

from noctis_lorica.errors import ConfigurationError

# Operator-provisioned marker; never created or replaced by preflight.
MARKER_NAME = ".noctis-storage-identity"
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_PROBE_BYTES = b"noctis-storage-probe-v1\n"


class StoragePreflightError(ConfigurationError):
    """Indicate unavailable, mismatched or unsuitable persistent storage."""


@dataclass(frozen=True, slots=True)
class StorageIdentity:
    """Record one successful local root observation, not a durable authority.

    Device and inode are process-local filesystem observations, not portable
    identities. Recheck before later operations; a mount may change at any time.
    """

    root: Path = field(repr=False)
    deployment_id: str = field(repr=False)
    storage_id: str = field(repr=False)
    device: int = field(repr=False)
    inode: int = field(repr=False)


def storage_marker(deployment_id: str, storage_id: str) -> bytes:
    """Return the exact version-one marker bytes for operator provisioning.

    This pure helper does not write a file or generate an identity. The caller
    obtains the expected UUID independently of the selected filesystem.

    :param deployment_id: Configured deployment identifier.
    :param storage_id: Canonical non-nil UUID assigned by the operator.
    :returns: Exact ASCII marker contents with a final newline.
    :raises StoragePreflightError: Invalid identity syntax.
    """
    if (type(deployment_id) is not str or not 1 <= len(deployment_id) <= 128
            or re.fullmatch(r"[a-z0-9]+(?:[-._][a-z0-9]+)*", deployment_id) is None):
        raise StoragePreflightError("invalid storage deployment identity")
    if type(storage_id) is not str or len(storage_id) != 36:
        raise StoragePreflightError("invalid expected storage UUID")
    try:
        parsed = UUID(storage_id)
    except ValueError:
        raise StoragePreflightError("invalid expected storage UUID") from None
    if str(parsed) != storage_id or not parsed.int:
        raise StoragePreflightError("invalid expected storage UUID")
    return f"noctis-storage-v1\n{deployment_id}\n{storage_id}\n".encode("ascii")


def _root_path(root: str | Path) -> Path:
    """Validate the explicit absolute non-root POSIX path without resolving links.

    :param root: Operator-selected storage root.
    :returns: Lexical absolute path.
    :raises StoragePreflightError: Invalid root syntax.
    """
    if not isinstance(root, (str, Path)):
        raise StoragePreflightError("invalid storage root path")
    value = str(root)
    if (not value.startswith("/") or len(value) > 4096 or value != value.strip()
            or "\\" in value or any(part in ("", ".", "..") for part in value[1:].split("/"))
            or any(unicodedata.category(char).startswith("C") for char in value)):
        raise StoragePreflightError("invalid storage root path")
    return Path(value)


@contextmanager
def _open_root(root: Path) -> Iterator[int]:
    """Walk from the filesystem root without following any symlink component.

    :param root: Validated lexical absolute path.
    :yields: Open root directory descriptor valid until context exit.
    :raises OSError: A directory cannot be opened or closed.
    """
    descriptor = os.open("/", _DIRECTORY_FLAGS)
    try:
        for part in root.parts[1:]:
            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        yield descriptor
    finally:
        os.close(descriptor)


def _check_marker(directory: int, expected: bytes, device: int) -> None:
    """Compare an existing bounded regular marker with independent expected bytes.

    :param directory: Open root descriptor.
    :param expected: Exact operator-expected marker bytes.
    :param device: Observed root device number.
    :raises StoragePreflightError: Unsafe or mismatched marker.
    :raises OSError: Marker access or read failed.
    """
    descriptor = os.open(MARKER_NAME, _READ_FLAGS, dir_fd=directory)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_dev != device
                or info.st_mode & 0o022 or info.st_size != len(expected)):
            raise StoragePreflightError("invalid storage identity marker")
        if stream.read(len(expected) + 1) != expected:
            raise StoragePreflightError("storage identity mismatch")


def _probe(directory: int, device: int) -> None:
    """Exercise write, flush, same-parent file and directory rename and cleanup.

    Use exclusive creation inside a fresh private directory; never replace a
    durable record. Cleanup addresses only known names in that directory and
    fails visibly if unsuccessful. A killed process may leave its probe behind.

    :param directory: Already identity-checked root descriptor.
    :param device: Observed root device number.
    :raises OSError: Filesystem operation or cleanup failed.
    :raises StoragePreflightError: Probe data or filesystem identity mismatched.
    """
    name = ".noctis-probe-" + uuid4().hex
    os.mkdir(name, mode=0o700, dir_fd=directory)
    try:
        probe = os.open(name, _DIRECTORY_FLAGS, dir_fd=directory)
        try:
            if os.fstat(probe).st_dev != device:
                raise StoragePreflightError("storage probe filesystem mismatch")
            descriptor = os.open("before", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                                 0o600, dir_fd=probe)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(_PROBE_BYTES)
                stream.flush()
                os.fsync(stream.fileno())
            os.rename("before", "after", src_dir_fd=probe, dst_dir_fd=probe)
            descriptor = os.open("after", _READ_FLAGS, dir_fd=probe)
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_dev != device
                        or stream.read(len(_PROBE_BYTES) + 1) != _PROBE_BYTES):
                    raise StoragePreflightError("storage probe readback mismatch")
            os.mkdir("stage", mode=0o700, dir_fd=probe)
            os.rename("stage", "published", src_dir_fd=probe, dst_dir_fd=probe)
            os.fsync(probe)
        finally:
            try:
                for entry in ("before", "after"):
                    try:
                        os.unlink(entry, dir_fd=probe)
                    except FileNotFoundError:
                        pass
                for entry in ("stage", "published"):
                    try:
                        os.rmdir(entry, dir_fd=probe)
                    except FileNotFoundError:
                        pass
            finally:
                os.close(probe)
    finally:
        os.rmdir(name, dir_fd=directory)
    os.fsync(directory)


def preflight_storage(root: str | Path, *, deployment_id: str, storage_id: str) -> StorageIdentity:
    """Verify an existing root and independent identity before temporary writes.

    Reject symlinks, wrong or missing markers and world-writable roots. Check
    directory identity and marker again after probing. Successful local I/O
    does not prove shared visibility, capacity, locking or crash durability.
    No fallback, registry initialization or storage provisioning occurs.

    :param root: Explicit configured persistent filesystem root.
    :param deployment_id: Independently validated deployment identifier.
    :param storage_id: Independently configured expected storage UUID.
    :returns: Local root observation after successful cleanup and recheck.
    :raises StoragePreflightError: Invalid identity, root, marker or probe failure.
    """
    path = _root_path(root)
    expected = storage_marker(deployment_id, storage_id)
    try:
        with _open_root(path) as directory:
            info = os.fstat(directory)
            if info.st_mode & 0o002:
                raise StoragePreflightError("world-writable storage root")
            _check_marker(directory, expected, info.st_dev)
            _probe(directory, info.st_dev)
            with _open_root(path) as current:
                observed = os.fstat(current)
                if (observed.st_dev, observed.st_ino) != (info.st_dev, info.st_ino):
                    raise StoragePreflightError("storage root changed during preflight")
                _check_marker(current, expected, observed.st_dev)
    except (OSError, ValueError):
        raise StoragePreflightError("persistent storage unavailable or probe failed") from None
    return StorageIdentity(path, deployment_id, storage_id, info.st_dev, info.st_ino)
