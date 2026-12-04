"""Stage an entire quiescent scanner report tree under ADR-098.

The caller owns the exclusive source workspace, independently verified
quiescence, protected destination ancestry and coordination. No staged
directory is a published generation, even after successful return.
"""

import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _path
from noctis_lorica.record_publication import _directory_identity, _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.scan_manifest import GenerationIdentity, _uuid
from noctis_lorica.storage_preflight import (
    StorageIdentity, _DIRECTORY_FLAGS, _READ_FLAGS, _open_root, _root_path,
)

REPORT_NAME = "megalinter-reports"
STAGING_PREFIX = ".noctis-stage-"
MAX_ENTRIES = 100_000
MAX_DEPTH = 64
CHUNK_BYTES = 1024 * 1024


class ReportStagingError(ApplicationError):
    """Indicate rejected or incomplete report staging; never infer publication."""


@dataclass(frozen=True, slots=True, repr=False)
class StagedReport:
    """Identify one observed private staging directory, not verified publication."""

    generation: GenerationIdentity
    staging_id: str
    directory: Path

    @property
    def reports(self) -> Path:
        """Return the original-name report directory within this staging area."""
        return self.directory / REPORT_NAME


def _source_info(parent: int, name: str, device: int) -> os.stat_result:
    """Inspect one original entry without following links or accepting special files."""
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if info.st_dev != device or not (stat.S_ISDIR(info.st_mode) or
                                    (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
        raise ReportStagingError("unsafe report tree object")
    return info


def _copy_file(source: int, destination: int, name: str, original: os.stat_result) -> None:
    """Copy exactly the observed file length and verify source metadata.

    The file is created exclusively with private permissions, never using
    original ownership, permissions or executable bits. A failure leaves
    incomplete private staging for explicit reconciliation.
    """
    source_fd = os.open(name, _READ_FLAGS, dir_fd=source)
    try:
        if _stamp(os.fstat(source_fd)) != _stamp(original):
            raise ReportStagingError("report source changed")
        target_fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                            0o600, dir_fd=destination)
        with os.fdopen(target_fd, "wb") as target:
            remaining = original.st_size
            while remaining:
                block = os.read(source_fd, min(CHUNK_BYTES, remaining))
                if not block:
                    raise ReportStagingError("report source shortened")
                target.write(block)
                remaining -= len(block)
            if os.read(source_fd, 1) or _stamp(os.fstat(source_fd)) != _stamp(original):
                raise ReportStagingError("report source changed")
            target.flush()
            os.fchmod(target.fileno(), 0o600)
            os.fsync(target.fileno())
            if os.fstat(target.fileno()).st_size != original.st_size:
                raise ReportStagingError("staged report size differs")
        if _stamp(os.stat(name, dir_fd=source, follow_symlinks=False)) != _stamp(original):
            raise ReportStagingError("report source changed")
    finally:
        os.close(source_fd)


def _walk(source: int, destination: int | None, *, device: int, prefix: str,
          depth: int, observed: dict[str, tuple]) -> None:
    """Walk original names using descriptors, optionally copying the entire tree.

    Bound depth, entries and lexical path length. Compare each directory
    before and after traversal; the caller repeats the full metadata
    observation after copy. Do not follow or transform scanner content.
    """
    if depth > MAX_DEPTH:
        raise ReportStagingError("report tree depth exceeded")
    before = os.fstat(source)
    if not stat.S_ISDIR(before.st_mode) or before.st_dev != device:
        raise ReportStagingError("unsafe report directory")
    with os.scandir(source) as entries:
        for entry in entries:
            name = entry.name
            relative = prefix + "/" + name if prefix else name
            _path(relative, absolute=False)
            if relative in observed or len(observed) >= MAX_ENTRIES:
                raise ReportStagingError("duplicate or excessive report entries")
            original = _source_info(source, name, device)
            observed[relative] = _stamp(original)
            if stat.S_ISDIR(original.st_mode):
                child = os.open(name, _DIRECTORY_FLAGS, dir_fd=source)
                try:
                    if _stamp(os.fstat(child)) != _stamp(original):
                        raise ReportStagingError("report directory changed")
                    target = None
                    try:
                        if destination is not None:
                            os.mkdir(name, 0o700, dir_fd=destination)
                            target = os.open(name, _DIRECTORY_FLAGS, dir_fd=destination)
                            os.fchmod(target, 0o700)
                        _walk(child, target, device=device, prefix=relative,
                              depth=depth + 1, observed=observed)
                        if target is not None:
                            os.fsync(target)
                    finally:
                        if target is not None:
                            os.close(target)
                finally:
                    os.close(child)
            elif destination is not None:
                _copy_file(source, destination, name, original)
            if _stamp(_source_info(source, name, device)) != _stamp(original):
                raise ReportStagingError("report tree changed")
    if _stamp(os.fstat(source)) != _stamp(before):
        raise ReportStagingError("report directory changed")


def stage_report_tree(identity: StorageIdentity, generation: GenerationIdentity,
                      source: str | Path, *, staging_id: str,
                      quiescent: Callable[[], bool]) -> StagedReport:
    """Copy original report names and bytes to a unique private sibling stage.

    The caller selects the generation and fresh staging UUID in advance,
    provisions its existing reports/project/run parent, and holds applicable
    ownership/coordination. A trusted nonmutating quiescence verifier must
    establish that the scanner and any former writer cannot continue.
    Missing or incomplete staging is never authoritative. This function
    never deletes a stage or modifies the original report tree.

    :param identity: Independently observed persistent storage identity.
    :param generation: Original application-owned generation identity.
    :param source: Canonical absolute original megalinter-reports directory.
    :param staging_id: Fresh canonical UUID selected by the caller.
    :param quiescent: Independent verifier of source writer quiescence.
    :returns: Observed private staging location after local flush and checks.
    :raises ReportStagingError: Rejected or incomplete staging.
    """
    try:
        if (type(identity) is not StorageIdentity or type(generation) is not GenerationIdentity
                or generation.deployment_id != identity.deployment_id):
            raise ReportStagingError("invalid staging scope")
        staging_id = _uuid(staging_id)
        if staging_id in (generation.project_id, generation.run_id, generation.generation_id):
            raise ReportStagingError("staging identity overlaps generation identity")
        original = _root_path(source)
        root = _root_path(identity.root)
        if (original.name != REPORT_NAME or original.is_relative_to(root)
                or root.is_relative_to(original) or quiescent() is not True):
            raise ReportStagingError("source outside staging policy or not quiescent")
        name = STAGING_PREFIX + staging_id
        parts = ("reports", generation.project_id, generation.run_id, name)
        with _open_root(original) as src, _parent(identity, parts) as parent:
            source_stamp = _stamp(os.fstat(src))
            device = source_stamp[0]
            parent_stamp = _directory_identity(parent, identity.device)
            # Exclusive creation: a collision is never opened, replaced or removed.
            os.mkdir(name, 0o700, dir_fd=parent)
            stage = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
            try:
                stage_stamp = _directory_identity(stage, identity.device)
                os.fchmod(stage, 0o700)
                os.mkdir(REPORT_NAME, 0o700, dir_fd=stage)
                dst = os.open(REPORT_NAME, _DIRECTORY_FLAGS, dir_fd=stage)
                try:
                    _directory_identity(dst, identity.device)
                    os.fchmod(dst, 0o700)
                    first: dict[str, tuple] = {}
                    _walk(src, dst, device=device, prefix="", depth=0, observed=first)
                    os.fsync(dst)
                finally:
                    os.close(dst)
                # Reopen the source by its original name, re-observe all metadata.
                with _open_root(original) as current:
                    second: dict[str, tuple] = {}
                    if _stamp(os.fstat(current)) != source_stamp:
                        raise ReportStagingError("report root changed")
                    _walk(current, None, device=device, prefix="", depth=0, observed=second)
                    if first != second or _stamp(os.fstat(current)) != source_stamp:
                        raise ReportStagingError("report tree changed after copy")
                os.fsync(stage)
                os.fsync(parent)
                with _parent(identity, parts) as current_parent:
                    if _directory_identity(current_parent, identity.device) != parent_stamp:
                        raise ReportStagingError("staging parent changed")
                    current_stage = os.open(name, _DIRECTORY_FLAGS, dir_fd=current_parent)
                    try:
                        if _directory_identity(current_stage, identity.device) != stage_stamp:
                            raise ReportStagingError("staging directory changed")
                    finally:
                        os.close(current_stage)
                if quiescent() is not True:
                    raise ReportStagingError("report writer quiescence no longer established")
            finally:
                os.close(stage)
        return StagedReport(generation, staging_id, root.joinpath(*parts))
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError):
        raise ReportStagingError("report staging rejected or incomplete; reconcile selected staging identity") from None
