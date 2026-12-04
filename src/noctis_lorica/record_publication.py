"""Publish bounded mutable filesystem records under ADR-056.

Use ADR-055 root identity and descriptor-relative operations. The caller must
hold the applicable coordination authority; this is not a lock, transaction,
registry initializer, immutable evidence publisher or authorization boundary.
"""

import os
import re
import stat
from contextlib import contextmanager
from typing import Iterator
from uuid import uuid4

from noctis_lorica.errors import ApplicationError
from noctis_lorica.storage_preflight import (
    StorageIdentity, StoragePreflightError, _DIRECTORY_FLAGS, _check_marker,
    _open_root, _root_path, storage_marker,
)

MAX_RECORD_BYTES = 16 * 1024 * 1024
STAGING_PREFIX = ".noctis-record-"


class RecordPublicationError(ApplicationError):
    """Indicate invalid input or failure before replacement was attempted.

    The destination was not replaced by this invocation. Cleanup may still
    have failed; inspect any leftover staging only under coordination.
    """


class IndeterminatePublicationError(RecordPublicationError):
    """Indicate attempted replacement whose final durable outcome is uncertain.

    Do not assume the old record survived or blindly retry. Reconcile the
    destination and any staging under the applicable coordination policy.
    """


def _parts(relative_path: str) -> tuple[str, ...]:
    """Require bounded literal record names inside mutable storage areas.

    :param relative_path: Root-relative POSIX string, not a normalized Path.
    :returns: Validated path components.
    :raises RecordPublicationError: Unsafe or out-of-scope path.
    """
    if type(relative_path) is not str or not 1 <= len(relative_path) <= 4096:
        raise RecordPublicationError("invalid mutable record path")
    parts = tuple(relative_path.split("/"))
    if (len(parts) < 2 or len(parts) > 32 or parts[0] not in ("registry", "runs")
            or any(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}", part) is None for part in parts)):
        raise RecordPublicationError("invalid mutable record path")
    return parts


def _directory_identity(descriptor: int, device: int) -> tuple[int, int]:
    """Check directory type, local device and basic write protection.

    :param descriptor: Open directory descriptor.
    :param device: Expected local root device number.
    :returns: Local device and inode pair.
    :raises RecordPublicationError: Unsafe directory or different device.
    :raises OSError: Descriptor inspection failed.
    """
    info = os.fstat(descriptor)
    if not stat.S_ISDIR(info.st_mode) or info.st_dev != device or info.st_mode & 0o002:
        raise RecordPublicationError("unsafe record directory")
    return info.st_dev, info.st_ino


@contextmanager
def _parent(identity: StorageIdentity, parts: tuple[str, ...]) -> Iterator[int]:
    """Reopen the observed root and walk existing parent directories safely.

    :param identity: Trusted prior local preflight observation.
    :param parts: Validated relative path components.
    :yields: Open destination parent descriptor, valid only within the context.
    :raises RecordPublicationError: Changed root or unsafe directory.
    :raises StoragePreflightError: Invalid root or marker.
    :raises OSError: Directory or marker access failed.
    """
    root = _root_path(identity.root)
    expected = storage_marker(identity.deployment_id, identity.storage_id)
    with _open_root(root) as directory:
        if _directory_identity(directory, identity.device) != (identity.device, identity.inode):
            raise RecordPublicationError("storage root identity changed")
        _check_marker(directory, expected, identity.device)
        parent = os.dup(directory)
        try:
            for part in parts[:-1]:
                child = os.open(part, _DIRECTORY_FLAGS, dir_fd=parent)
                os.close(parent)
                parent = child
                _directory_identity(parent, identity.device)
            yield parent
        finally:
            os.close(parent)


def _target(parent: int, name: str, device: int) -> tuple | None:
    """Inspect a destination without following links or accepting unsafe types.

    :param parent: Verified destination parent descriptor.
    :param name: Validated single-component filename.
    :param device: Expected local root device.
    :returns: Local change-detection stamp, or None if absent.
    :raises RecordPublicationError: Unsafe destination.
    :raises OSError: Destination inspection failed.
    """
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_dev != device or info.st_nlink != 1
            or info.st_mode & 0o007 or info.st_mode & 0o7000):
        raise RecordPublicationError("unsafe mutable record destination")
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def publish_record(identity: StorageIdentity, relative_path: str, data: bytes, *,
                   allow_missing: bool = False, mode: int = 0o600) -> None:
    """Stage, flush and atomically replace one explicitly selected mutable record.

    The caller provides validated nonsecret bytes and holds external writer
    coordination across the operation. Missing targets require explicit
    permission; parent directories must already exist. This is not exclusive
    creation or compare-and-swap. Never use it for immutable observations or
    operator configuration. The destination takes the staged file's mode and
    ownership. Group ownership/ACLs and root protection are operator concerns.
    Successful return means observed replacement and parent fsync, not proven
    cross-runner visibility or crash durability on an arbitrary filesystem.

    :param identity: Trusted prior ADR-055 local root observation.
    :param relative_path: Bounded literal path under registry or runs.
    :param data: Nonempty caller-validated record bytes, at most 16 MiB.
    :param allow_missing: Explicitly permit publication to an absent filename.
    :param mode: Exact new file mode; 0600, 0640 or 0660 only.
    :raises RecordPublicationError: Failure before replacement was attempted.
    :raises IndeterminatePublicationError: Replacement attempted; reconcile outcome.
    """
    parts = _parts(relative_path)
    if (type(identity) is not StorageIdentity or type(data) is not bytes
            or not 1 <= len(data) <= MAX_RECORD_BYTES or type(allow_missing) is not bool
            or type(mode) is not int or mode not in (0o600, 0o640, 0o660)):
        raise RecordPublicationError("invalid mutable record publication input")
    name = parts[-1]
    attempted = False
    try:
        with _parent(identity, parts) as parent:
            original = _target(parent, name, identity.device)
            if original is None and not allow_missing:
                raise RecordPublicationError("mutable record is missing")
            parent_stamp = _directory_identity(parent, identity.device)
            stage = STAGING_PREFIX + uuid4().hex
            descriptor = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                                 0o600, dir_fd=parent)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fchmod(stream.fileno(), mode)
                    os.fsync(stream.fileno())
                staged = _target(parent, stage, identity.device)
                if staged is None or staged[3] != len(data):
                    raise RecordPublicationError("mutable record staging changed")
                with _parent(identity, parts) as current:
                    if (_directory_identity(current, identity.device) != parent_stamp
                            or _target(current, name, identity.device) != original):
                        raise RecordPublicationError("mutable record destination changed")
                attempted = True
                os.replace(stage, name, src_dir_fd=parent, dst_dir_fd=parent)
                os.fsync(parent)
                with _parent(identity, parts) as current:
                    published = _target(current, name, identity.device)
                    if (_directory_identity(current, identity.device) != parent_stamp
                            or published is None or published[:4] != staged[:4]):
                        raise RecordPublicationError("mutable record publication changed")
            finally:
                try:
                    os.unlink(stage, dir_fd=parent)
                except FileNotFoundError:
                    pass
    except (OSError, ValueError, StoragePreflightError, RecordPublicationError):
        if attempted:
            raise IndeterminatePublicationError("mutable record publication outcome uncertain") from None
        raise RecordPublicationError("mutable record publication rejected before replacement") from None
