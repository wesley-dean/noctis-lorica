"""Persist operation checkpoints with coordinated compare-and-swap updates.

The run-allocation lock protects local header and checkpoint transactions.
It must not be held during external execution or while acquiring a stream
or registry lock. Callers own operation quiescence and remote authority.
"""

import os
from collections.abc import Callable

from noctis_lorica.checkpoint import (
    MAX_CHECKPOINT_BYTES, Checkpoint, CheckpointKey, advance_checkpoint,
    new_checkpoint, parse_checkpoint,
)
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import reserve_scan_locked
from noctis_lorica.record_publication import (
    IndeterminatePublicationError, RecordPublicationError, _directory_identity,
    _parent, _target, publish_record,
)
from noctis_lorica.registry_reader import _read, _stamp
from noctis_lorica.run_header import RunHeader
from noctis_lorica.run_store import RunStore
from noctis_lorica.storage_preflight import StorageIdentity


class CheckpointStoreError(ApplicationError):
    """Indicate invalid, unavailable or inconsistent durable checkpoint state."""


class CheckpointConflictError(CheckpointStoreError):
    """Indicate existing creation or stale compare-and-swap input."""


class IndeterminateCheckpointPublicationError(CheckpointStoreError):
    """Indicate possibly published state requiring explicit reconciliation."""


class CheckpointStore:
    """Create, read and transition one explicit operation record at a time.

    No implicit pending state, arbitrary overwrite or deletion is exposed.
    No remote calls, inventory validation or execution authorization occur.
    """

    def __init__(self, identity: StorageIdentity, *,
                 validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Retain trusted storage and original-header validation collaborators.

        :param identity: Independently verified storage observation.
        :param validate_plugin_settings: Trusted nonsecret schema validator.
        :param timeout_seconds: Lock contention budget.
        :param mode: Exact checkpoint mode, 0600, 0640 or 0660.
        """
        if type(identity) is not StorageIdentity or type(mode) is not int or mode not in (0o600, 0o640, 0o660):
            raise CheckpointStoreError("invalid checkpoint store inputs")
        self._identity = identity
        self._timeout = timeout_seconds
        self._mode = mode
        self._coordinator = FilesystemCoordinator(identity)
        self._runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings,
                              timeout_seconds=timeout_seconds)

    def _header_locked(self, key: CheckpointKey, *, known_credentials: tuple[str, ...]) -> RunHeader:
        """Validate original run and configured operation scope under the held lock."""
        if type(key) is not CheckpointKey or key.deployment_id != self._identity.deployment_id:
            raise CheckpointStoreError("checkpoint storage scope mismatch")
        header = self._runs._load_locked(key.run_id, known_credentials=known_credentials)
        document = header.document()
        if key.phase not in document["phases"]:
            raise CheckpointStoreError("checkpoint phase outside original intent")
        if key.operation != "phase":
            instances = document["configuration"]["snapshot"]["deployment"]["instances"]
            instance = next((item for item in instances if item["id"] == key.instance_id), None)
            expected_kind = {"discovery": "forge", "scan": "scanner", "consume": "consumer"}[key.phase]
            if instance is None or instance["kind"] != expected_kind:
                raise CheckpointStoreError("checkpoint instance outside original scope")
            if key.phase == "discovery" and not any(item["id"] == key.account_id for item in instance["accounts"]):
                raise CheckpointStoreError("checkpoint account outside original scope")
        return header

    def _read_locked(self, key: CheckpointKey, header: RunHeader, *,
                     known_credentials: tuple[str, ...], allow_absent: bool = False) -> Checkpoint | None:
        """Read one protected file; only explicit creation may observe absence."""
        identity = self._identity
        parts = ("runs", key.run_id, key.filename)
        with _parent(identity, parts) as parent:
            directory = _directory_identity(parent, identity.device)
            if _target(parent, key.filename, identity.device) is None:
                if allow_absent:
                    return None
                raise CheckpointStoreError("checkpoint missing")
            record, stamp = _read(parent, key.filename, identity, MAX_CHECKPOINT_BYTES)
            with _parent(identity, parts) as current:
                if (_directory_identity(current, identity.device) != directory
                        or _stamp(os.stat(key.filename, dir_fd=current, follow_symlinks=False)) != stamp):
                    raise CheckpointStoreError("checkpoint changed during read")
        checkpoint = parse_checkpoint(record, known_credentials=known_credentials)
        if checkpoint.key != key or checkpoint.header_sha256 != header.sha256:
            raise CheckpointStoreError("checkpoint original identity mismatch")
        return checkpoint

    def load(self, key: CheckpointKey, *, known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Load exactly one existing checkpoint under the run-allocation lock.

        :param key: Independently selected operation identity.
        :param known_credentials: Explicit already-known credential values.
        :returns: Validated immutable record after normal lock release.
        :raises CheckpointStoreError: Missing, unsafe or mismatched state.
        """
        try:
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                header = self._header_locked(key, known_credentials=known_credentials)
                checkpoint = self._read_locked(key, header, known_credentials=known_credentials)
            return checkpoint
        except (ApplicationError, OSError, TypeError, ValueError):
            raise CheckpointStoreError("expected checkpoint unavailable or inconsistent") from None

    def _write(self, key: CheckpointKey, *, header_sha256: str | None,
               expected_sha256: str | None, timestamp: str | None, event: dict | None,
               known_credentials: tuple[str, ...], create: bool) -> Checkpoint:
        """Validate, compare, publish and read back under one local lock.

        An uncertain replacement, readback or release requires reconciliation.
        Do not retry a possibly published transition using guessed state.
        """
        attempted = False
        try:
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                header = self._header_locked(key, known_credentials=known_credentials)
                old = self._read_locked(key, header, known_credentials=known_credentials, allow_absent=create)
                if create:
                    if old is not None or header.sha256 != header_sha256:
                        raise CheckpointConflictError("checkpoint exists or original header changed")
                    updated = new_checkpoint(key, header.sha256, timestamp, known_credentials=known_credentials)
                else:
                    if old.sha256 != expected_sha256:
                        raise CheckpointConflictError("checkpoint revision changed")
                    updated = advance_checkpoint(old, event, known_credentials=known_credentials)
                if key.scan and updated.state == "running":
                    # Reserve order before exposing a runnable scan attempt.
                    reserve_scan_locked(self._identity, updated, mode=self._mode)
                attempted = True
                try:
                    publish_record(self._identity, f"runs/{key.run_id}/{key.filename}", updated.record,
                                   allow_missing=create, mode=self._mode)
                except IndeterminatePublicationError:
                    raise
                except RecordPublicationError:
                    attempted = False
                    raise
                observed = self._read_locked(key, header, known_credentials=known_credentials)
                if observed != updated:
                    raise CheckpointStoreError("checkpoint publication differs")
            return observed
        except CheckpointConflictError:
            raise
        except (ApplicationError, OSError, ValueError, TypeError):
            if attempted:
                raise IndeterminateCheckpointPublicationError("checkpoint publication outcome uncertain") from None
            raise CheckpointStoreError("checkpoint update rejected before replacement") from None

    def create(self, key: CheckpointKey, *, header_sha256: str, timestamp: str,
               known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Publish a new pending checkpoint once for the original header.

        :param key: Exact selected operation identity.
        :param header_sha256: Independently retained original run header digest.
        :param timestamp: Explicit canonical UTC observation time.
        :param known_credentials: Explicit already-known credential values.
        :returns: Newly published pending record.
        :raises CheckpointStoreError: Rejected, conflicting or indeterminate creation.
        """
        return self._write(key, header_sha256=header_sha256, expected_sha256=None, timestamp=timestamp,
                           event=None, known_credentials=known_credentials, create=True)

    def update(self, key: CheckpointKey, *, expected_sha256: str, event: dict,
               known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Append one legal transition only against the exact expected record.

        :param key: Exact operation identity.
        :param expected_sha256: Digest from prior validated checkpoint load.
        :param event: Complete proposed transition, with independently validated evidence.
        :param known_credentials: Explicit already-known credential values.
        :returns: New immutable record after verified local publication.
        :raises CheckpointStoreError: Rejected, conflicting or indeterminate update.
        """
        return self._write(key, header_sha256=None, expected_sha256=expected_sha256, timestamp=None,
                           event=event, known_credentials=known_credentials, create=False)
