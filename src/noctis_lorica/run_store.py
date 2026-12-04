"""Reserve and persist immutable run headers under ADR-091.

All participating runners must honor the existing run-allocation lock and
protected stable storage layout. Local directory reservation and publication
are not a distributed transaction or proof of shared filesystem durability.
"""

import os
from collections.abc import Callable

from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.record_publication import _directory_identity, _parent, _target, publish_record
from noctis_lorica.registry_reader import _read, _stamp
from noctis_lorica.run_header import MAX_HEADER_BYTES, RunHeader, parse_run_header
from noctis_lorica.scan_manifest import _uuid
from noctis_lorica.storage_preflight import StorageIdentity


class RunStoreError(ApplicationError):
    """Indicate unavailable, mismatched or invalid durable run state."""


class RunAlreadyReservedError(RunStoreError):
    """Indicate an existing run directory, including interrupted creation."""


class IndeterminateRunPublicationError(RunStoreError):
    """Indicate attempted reservation whose final durable state needs reconciliation."""


class RunStore:
    """Create once and load exact immutable headers within verified storage.

    This store does not initialize the storage root, runs or locks
    directories. It never repairs, removes or reuses reserved run IDs.
    No inventory, checkpoint or report is written here. Group access and
    shared-storage qualification remain operator responsibilities.
    """

    def __init__(self, identity: StorageIdentity, *,
                 validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Retain independent storage and trusted validation collaborators.

        :param identity: Independently observed expected storage.
        :param validate_plugin_settings: Trusted nonsecret integration validator.
        :param timeout_seconds: Existing lock contention budget.
        :param mode: Exact new header permissions (0600, 0640 or 0660).
        :raises RunStoreError: Invalid construction inputs.
        """
        if type(identity) is not StorageIdentity or type(mode) is not int or mode not in (0o600, 0o640, 0o660):
            raise RunStoreError("invalid run store inputs")
        self._identity = identity
        self._validator = validate_plugin_settings
        self._timeout = timeout_seconds
        self._mode = mode
        self._coordinator = FilesystemCoordinator(identity)

    def _validate(self, record: bytes, run_id: str, *,
                  known_credentials: tuple[str, ...]) -> RunHeader:
        """Check stored header bytes against independent storage and run scope."""
        header = parse_run_header(record, validate_plugin_settings=self._validator,
                                  known_credentials=known_credentials)
        if (header.deployment_id != self._identity.deployment_id
                or header.storage_id != self._identity.storage_id or header.run_id != run_id
                or header.document()["configuration"]["snapshot"]["deployment"]["storage"]["root"]
                != str(self._identity.root)):
            raise RunStoreError("run header does not match expected storage or identity")
        return header

    def _load_locked(self, run_id: str, *, known_credentials: tuple[str, ...]) -> RunHeader:
        """Read protected header bytes while holding the run-allocation lock.

        Reopen the named parent and compare local identity and file stamp
        before returning. Missing headers never imply a new or empty run.
        """
        identity = self._identity
        parts = ("runs", run_id, "header.json")
        with _parent(identity, parts) as parent:
            directory = _directory_identity(parent, identity.device)
            record, stamp = _read(parent, "header.json", identity, MAX_HEADER_BYTES)
            with _parent(identity, parts) as current:
                if (_directory_identity(current, identity.device) != directory
                        or _stamp(os.stat("header.json", dir_fd=current, follow_symlinks=False)) != stamp):
                    raise RunStoreError("run header changed during read")
        return self._validate(record, run_id, known_credentials=known_credentials)

    def create(self, header: RunHeader, *, known_credentials: tuple[str, ...] = ()) -> RunHeader:
        """Reserve one new run directory and publish its original header once.

        An existing entry is a collision even if its contents match. Reserve
        by exclusive mkdir under coordination, flush the parent, then use
        ADR-056 only for an absent header in the newly reserved directory.
        Failures after reservation may leave incomplete state; never delete
        or retry automatically. Reconcile by explicit run ID under the lock.

        :param header: Independently composed original run provenance.
        :param known_credentials: Already-known values for disclosure checks.
        :returns: Header observed after publication and lock release.
        :raises RunAlreadyReservedError: Requested UUID already occupied.
        :raises IndeterminateRunPublicationError: Reservation attempted and outcome uncertain.
        :raises RunStoreError: Invalid input or pre-reservation failure.
        """
        attempted = False
        try:
            if type(header) is not RunHeader:
                raise RunStoreError("invalid run header input")
            run_id = _uuid(header.run_id)
            checked = self._validate(header.record, run_id, known_credentials=known_credentials)
            if checked != header:
                raise RunStoreError("inconsistent supplied run header")
            identity = self._identity
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                with _parent(identity, ("runs", run_id)) as runs:
                    runs_stamp = _directory_identity(runs, identity.device)
                    try:
                        os.stat(run_id, dir_fd=runs, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        raise RunAlreadyReservedError("run identity already reserved")
                    attempted = True
                    os.mkdir(run_id, 0o770, dir_fd=runs)
                    os.fsync(runs)
                    with _parent(identity, ("runs", run_id)) as current:
                        if _directory_identity(current, identity.device) != runs_stamp:
                            raise RunStoreError("run allocation directory changed")
                    allocated = os.stat(run_id, dir_fd=runs, follow_symlinks=False)
                    with _parent(identity, ("runs", run_id, "header.json")) as parent:
                        if (_directory_identity(parent, identity.device) != (allocated.st_dev, allocated.st_ino)
                                or _target(parent, "header.json", identity.device) is not None):
                            raise RunStoreError("reserved run directory changed")
                    publish_record(identity, f"runs/{run_id}/header.json", checked.record,
                                   allow_missing=True, mode=self._mode)
                    published = self._load_locked(run_id, known_credentials=known_credentials)
                    if published != checked:
                        raise RunStoreError("published run header differs")
                    with _parent(identity, ("runs", run_id, "header.json")) as parent:
                        if _directory_identity(parent, identity.device) != (allocated.st_dev, allocated.st_ino):
                            raise RunStoreError("published run directory changed")
            return published
        except RunAlreadyReservedError:
            raise
        except (ApplicationError, OSError, ValueError, TypeError):
            if attempted:
                raise IndeterminateRunPublicationError("run reservation or publication outcome uncertain") from None
            raise RunStoreError("run header creation rejected before reservation") from None

    def load(self, run_id: str, *, expected_sha256: str | None = None,
             known_credentials: tuple[str, ...] = ()) -> RunHeader:
        """Load one explicitly selected original run, never a latest alias.

        An optional independently retained header digest rejects a changed
        original record. The internal snapshot hashes alone cannot detect
        replacement of both contents and their digests.

        :param run_id: Independently selected canonical run UUID.
        :param expected_sha256: Optional independently trusted header digest.
        :param known_credentials: Already-known values for disclosure checks.
        :returns: Validated exact original record after normal lock release.
        :raises RunStoreError: Invalid, absent, changed or incomplete run state.
        """
        try:
            run_id = _uuid(run_id)
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                header = self._load_locked(run_id, known_credentials=known_credentials)
                if expected_sha256 is not None and expected_sha256 != header.sha256:
                    raise RunStoreError("original run header digest mismatch")
            return header
        except (ApplicationError, OSError, ValueError, TypeError):
            raise RunStoreError("expected run header unavailable or inconsistent") from None
