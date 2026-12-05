"""Publish verified immutable report generations and reconcile abandoned stages.

ADR-117 requires trusted protected storage, independent current authority,
writer quiescence and cooperative report-run coordination. Publication
never replaces an existing object. Quarantine is explicit and non-destructive.
"""

import ctypes
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.record_publication import _directory_identity, _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.report_inventory import _parts, verify_report_inventory
from noctis_lorica.report_staging import REPORT_NAME, STAGING_PREFIX, StagedReport
from noctis_lorica.scan_manifest import MAX_MANIFEST_BYTES, GenerationIdentity, ScanManifest, _uuid
from noctis_lorica.storage_preflight import StorageIdentity, _DIRECTORY_FLAGS, _READ_FLAGS, _root_path

MANIFEST_NAME = "manifest.json"
ABANDONED_PREFIX = ".noctis-abandoned-"


class GenerationPublicationError(ApplicationError):
    """Indicate rejection before rename, or an unavailable observation."""


class IndeterminateGenerationPublication(GenerationPublicationError):
    """Indicate an attempted rename whose durable outcome must be reconciled."""


@dataclass(frozen=True, slots=True, repr=False)
class StageObservation:
    """Describe observed namespace occupancy, not verified publication."""

    stage_present: bool
    generation_present: bool
    quarantine_present: bool


def _rename_noreplace(parent: int, source: str, destination: str) -> None:
    """Perform Linux renameat2 with RENAME_NOREPLACE, with no weaker fallback."""
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(source), parent, os.fsencode(destination), 1) != 0:
        raise OSError(ctypes.get_errno(), "exclusive directory rename failed")


def _guard(authorized, quiescent):
    """Require independently established current operation authority and quiescence."""
    if (not callable(authorized) or authorized() is not True
            or not callable(quiescent) or quiescent() is not True):
        raise GenerationPublicationError("publication authority or quiescence unverified")


def _directory_at(parent, name, device):
    """Observe a protected directory or its absence, never follow a link."""
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode) or info.st_dev != device or info.st_mode & 0o002:
        raise GenerationPublicationError("unsafe generation namespace object")
    return _stamp(info)


def _stage_parts(identity, generation, staging_id):
    """Derive the exact private stage sibling path and reject missing staging ID."""
    return _parts(identity, generation, _uuid(staging_id))[:-1]


def _manifest_bytes(directory, device):
    """Read one bounded protected sibling manifest and compare descriptor/path stamps."""
    original = os.stat(MANIFEST_NAME, dir_fd=directory, follow_symlinks=False)
    if (not stat.S_ISREG(original.st_mode) or original.st_dev != device
            or original.st_nlink != 1 or original.st_mode & 0o7007
            or not 1 <= original.st_size <= MAX_MANIFEST_BYTES):
        raise GenerationPublicationError("unsafe sibling manifest")
    fd = os.open(MANIFEST_NAME, _READ_FLAGS, dir_fd=directory)
    try:
        expected = _stamp(original)
        if _stamp(os.fstat(fd)) != expected:
            raise GenerationPublicationError("manifest changed")
        data = bytearray()
        while len(data) < original.st_size:
            block = os.read(fd, min(1024 * 1024, original.st_size - len(data)))
            if not block:
                raise GenerationPublicationError("manifest shortened")
            data.extend(block)
        if (os.read(fd, 1) or _stamp(os.fstat(fd)) != expected
                or _stamp(os.stat(MANIFEST_NAME, dir_fd=directory, follow_symlinks=False)) != expected):
            raise GenerationPublicationError("manifest changed")
        return bytes(data)
    finally:
        os.close(fd)


def _write_manifest(stage, manifest):
    """Place exact canonical bytes exclusively, flush and retain failures in stage."""
    fd = os.open(MANIFEST_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                 | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=stage)
    with os.fdopen(fd, "wb") as stream:
        stream.write(manifest.record)
        stream.flush()
        os.fchmod(stream.fileno(), 0o600)
        os.fsync(stream.fileno())
    os.fsync(stage)


def _check_layout(directory, device, document):
    """Require exactly the original report root and verified sibling manifest."""
    if set(os.listdir(directory)) != {REPORT_NAME, MANIFEST_NAME}:
        raise GenerationPublicationError("unexpected generation layout")
    if _manifest_bytes(directory, device) != document:
        raise GenerationPublicationError("sibling manifest differs")


class GenerationPublisher:
    """Coordinate publication and explicit non-destructive stage reconciliation.

    All participants must honor the report-run lock for staging ownership,
    publication, quarantine and maintenance. Callers must independently
    establish current authority, stable ancestry and writer quiescence.
    Never acquire this lock while holding registry, run-allocation or
    destination locks; release before updating any checkpoint.
    """

    def __init__(self, identity: StorageIdentity, *, timeout_seconds: float = 30):
        """Retain independently observed storage and a lock contention budget."""
        if type(identity) is not StorageIdentity:
            raise GenerationPublicationError("invalid storage identity")
        self._identity = identity
        self._coordinator = FilesystemCoordinator(identity)
        self._timeout = timeout_seconds

    def lock(self, generation: GenerationIdentity):
        """Acquire the exact report-run coordination scope for a staging owner."""
        _parts(self._identity, generation, None)
        return self._coordinator.acquire(
            LockKey("report-run", (generation.project_id, generation.run_id)),
            timeout_seconds=self._timeout)

    def publish(self, staged: StagedReport, *, document: bytes, expected_sha256: str,
                authorized: Callable[[], bool], quiescent: Callable[[], bool],
                known_credentials: tuple[str, ...] = ()) -> ScanManifest:
        """Verify the entire stage, exclusively place manifest and rename once.

        Caller has relinquished its staging-owner lock before this method
        acquires the same scope. Authority independently establishes exact
        stage ownership and provenance. No automatic reuse of a partially
        finalized stage, overwrite, or checkpoint success is permitted.

        :param staged: Exact independently owned private staging handle.
        :param document: Independently constructed canonical manifest bytes.
        :param expected_sha256: Independently selected manifest digest.
        :param authorized: Current exact generation and stage authority.
        :param quiescent: Independent protection and writer-quiescence guard.
        :param known_credentials: Explicit known disclosure values.
        :returns: Independently verified published manifest after normal release.
        :raises GenerationPublicationError: Rejection before rename.
        :raises IndeterminateGenerationPublication: Rename attempted; reconcile.
        """
        identity = self._identity
        attempted = False
        try:
            if type(staged) is not StagedReport:
                raise GenerationPublicationError("invalid staging handle")
            generation = staged.generation
            parts = _stage_parts(identity, generation, staged.staging_id)
            if staged.directory != _root_path(identity.root).joinpath(*parts):
                raise GenerationPublicationError("staging path mismatch")
            source, destination = parts[-1], generation.generation_id
            with self.lock(generation):
                _guard(authorized, quiescent)
                with _parent(identity, parts) as parent:
                    parent_id = _directory_identity(parent, identity.device)
                    if _directory_at(parent, destination, identity.device) is not None:
                        raise GenerationPublicationError("generation already exists")
                    original = _directory_at(parent, source, identity.device)
                    if original is None:
                        raise GenerationPublicationError("stage unavailable")
                    stage = os.open(source, _DIRECTORY_FLAGS, dir_fd=parent)
                    try:
                        if (_stamp(os.fstat(stage)) != original
                                or set(os.listdir(stage)) != {REPORT_NAME}):
                            raise GenerationPublicationError("stage changed or already finalized")
                        manifest = verify_report_inventory(
                            identity, generation, document=document, expected_sha256=expected_sha256,
                            staging_id=staged.staging_id, quiescent=quiescent,
                            known_credentials=known_credentials)
                        _write_manifest(stage, manifest)
                        _check_layout(stage, identity.device, document)
                        verify_report_inventory(
                            identity, generation, document=document, expected_sha256=expected_sha256,
                            staging_id=staged.staging_id, quiescent=quiescent,
                            known_credentials=known_credentials)
                        _guard(authorized, quiescent)
                        stage_stamp = _stamp(os.fstat(stage))
                        with _parent(identity, parts) as current:
                            if (_directory_identity(current, identity.device) != parent_id
                                    or _directory_at(current, source, identity.device) != stage_stamp
                                    or _directory_at(current, destination, identity.device) is not None):
                                raise GenerationPublicationError("publication namespace changed")
                        attempted = True
                        _rename_noreplace(parent, source, destination)
                        os.fsync(parent)
                        with _parent(identity, parts) as current:
                            observed = _directory_at(current, destination, identity.device)
                            if (_directory_identity(current, identity.device) != parent_id
                                    or observed is None or observed[:2] != stage_stamp[:2]
                                    or _directory_at(current, source, identity.device) is not None):
                                raise GenerationPublicationError("publication outcome changed")
                            published = os.open(destination, _DIRECTORY_FLAGS, dir_fd=current)
                            try:
                                if _stamp(os.fstat(published)) != observed:
                                    raise GenerationPublicationError("published generation changed")
                                _check_layout(published, identity.device, document)
                                result = verify_report_inventory(
                                    identity, generation, document=document,
                                    expected_sha256=expected_sha256, quiescent=quiescent,
                                    known_credentials=known_credentials)
                                if (_stamp(os.fstat(published)) != observed
                                        or _directory_at(current, destination, identity.device) != observed):
                                    raise GenerationPublicationError("published generation changed")
                            finally:
                                os.close(published)
                        _guard(authorized, quiescent)
                    finally:
                        os.close(stage)
            return result
        except Exception:
            if attempted:
                raise IndeterminateGenerationPublication(
                    "generation publication outcome uncertain; reconcile exact identities") from None
            raise GenerationPublicationError(
                "generation publication rejected before rename; retain stage") from None

    def reconcile(self, generation: GenerationIdentity, *, staging_id: str,
                  authorized: Callable[[], bool], quiescent: Callable[[], bool],
                  quarantine: bool = False) -> StageObservation:
        """Observe exact stage, generation and quarantine names under coordination.

        Explicit quarantine moves only an independently authorized abandoned
        stage, never deletes it or touches a published generation. The caller
        establishes ownership, retention authority and absence of live writers.
        An occupied quarantine target blocks the move. Presence does not prove
        publication, integrity or durability; verify independently before use.

        :param generation: Independently selected generation identity.
        :param staging_id: Exact private staging UUID to reconcile.
        :param authorized: Current exact reconciliation/retention authority.
        :param quiescent: Independent protection and former-writer quiescence.
        :param quarantine: Explicitly authorize a non-destructive stage move.
        :returns: Observed namespace occupancy after normal lock release.
        :raises GenerationPublicationError: Invalid or unavailable observation.
        :raises IndeterminateGenerationPublication: Quarantine rename attempted.
        """
        identity = self._identity
        attempted = False
        try:
            if type(quarantine) is not bool:
                raise GenerationPublicationError("invalid quarantine request")
            parts = _stage_parts(identity, generation, staging_id)
            source, destination = parts[-1], generation.generation_id
            retained = ABANDONED_PREFIX + staging_id
            with self.lock(generation):
                _guard(authorized, quiescent)
                with _parent(identity, parts) as parent:
                    parent_id = _directory_identity(parent, identity.device)
                    stage = _directory_at(parent, source, identity.device)
                    published = _directory_at(parent, destination, identity.device)
                    abandoned = _directory_at(parent, retained, identity.device)
                    if quarantine:
                        if stage is None or abandoned is not None:
                            raise GenerationPublicationError("quarantine source or target unavailable")
                        _guard(authorized, quiescent)
                        with _parent(identity, parts) as current:
                            if (_directory_identity(current, identity.device) != parent_id
                                    or _directory_at(current, source, identity.device) != stage
                                    or _directory_at(current, retained, identity.device) is not None
                                    or _directory_at(current, destination, identity.device) != published):
                                raise GenerationPublicationError("reconciliation namespace changed")
                        attempted = True
                        _rename_noreplace(parent, source, retained)
                        os.fsync(parent)
                        with _parent(identity, parts) as current:
                            abandoned = _directory_at(current, retained, identity.device)
                            if (_directory_identity(current, identity.device) != parent_id
                                    or abandoned is None or abandoned[:2] != stage[:2]
                                    or _directory_at(current, source, identity.device) is not None
                                    or _directory_at(current, destination, identity.device) != published):
                                raise GenerationPublicationError("quarantine outcome changed")
                        stage = None
                    _guard(authorized, quiescent)
                    result = StageObservation(stage is not None, published is not None, abandoned is not None)
            return result
        except Exception:
            if attempted:
                raise IndeterminateGenerationPublication(
                    "stage quarantine outcome uncertain; reconcile exact identities") from None
            raise GenerationPublicationError("generation reconciliation rejected or unavailable") from None
