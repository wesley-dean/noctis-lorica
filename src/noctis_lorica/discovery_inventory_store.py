"""Publish and read immutable discovery inventory under ADR-128.

Use the existing run-allocation coordination and descriptor-relative
storage checks. A surviving staging file is unresolved evidence, never
an inventory. Local checks do not establish distributed durability.
"""

import os
from collections.abc import Callable

from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.discovery_inventory import DiscoveryInventory, MAX_INVENTORY_BYTES, parse_inventory
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_publication import _rename_noreplace
from noctis_lorica.record_publication import _directory_identity, _parent, _target
from noctis_lorica.registry_reader import _read
from noctis_lorica.run_header import RunHeader
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_manifest import _uuid
from noctis_lorica.storage_preflight import StorageIdentity


class InventoryStoreError(ApplicationError):
    """Indicate invalid, unauthorized or unsafe inventory storage state."""


class InventoryAbsent(InventoryStoreError):
    """Indicate observed absence of both selected target and stage.

    Absence is not proof of no effect, writer quiescence or retry authority.
    """


class InventoryCollision(InventoryStoreError):
    """Indicate an existing immutable inventory, including identical bytes."""


class IndeterminateInventoryPublication(InventoryStoreError):
    """Indicate attempted or unresolved staging or publication requiring reconciliation."""


class InventoryStore:
    """Coordinate protected create-once inventory publication and exact reads.

    The caller supplies independent current scope and retention decisions.
    The original header must already exist; no directory is initialized
    here. All writers must use the same qualified storage and coordination.
    """

    def __init__(self, identity: StorageIdentity, *,
                 validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Retain independent storage identity and bounded local collaborators.

        :param identity: Independently verified expected storage.
        :param validate_plugin_settings: Trusted original integration validator.
        :param timeout_seconds: Lock contention budget.
        :param mode: Exact protected new file permissions.
        :raises InventoryStoreError: Invalid construction inputs.
        """
        if type(identity) is not StorageIdentity or type(mode) is not int or mode not in (0o600, 0o640, 0o660):
            raise InventoryStoreError("invalid inventory store inputs")
        self._identity = identity
        self._validator = validate_plugin_settings
        self._timeout = timeout_seconds
        self._mode = mode
        self._runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings)
        self._coordinator = FilesystemCoordinator(identity)

    def _header(self, header: RunHeader, attempt_id: str, authorize, known_credentials) -> None:
        """Verify exact durable original header and independent scope permission."""
        if type(header) is not RunHeader or not callable(authorize):
            raise InventoryStoreError("invalid inventory scope")
        _uuid(header.run_id)
        _uuid(attempt_id)
        if attempt_id == header.run_id:
            raise InventoryStoreError("invalid inventory attempt")
        original = self._runs._load_locked(header.run_id, known_credentials=known_credentials)
        if original != header or "discovery" not in original.document()["phases"]:
            raise InventoryStoreError("original discovery header mismatch")
        try:
            permitted = authorize(original, attempt_id)
        except Exception:
            permitted = False
        if permitted is not True:
            raise InventoryStoreError("inventory scope not authorized")

    @staticmethod
    def _names(run_id: str, attempt_id: str) -> tuple[tuple[str, ...], str]:
        """Return literal validated attempt target and deterministic stage names."""
        return ("runs", _uuid(run_id), f"inventory-{_uuid(attempt_id)}.json"), f".noctis-inventory-{attempt_id}"

    def _observe(self, header: RunHeader, attempt_id: str, known_credentials) -> DiscoveryInventory:
        """Observe one protected record without treating absence as no effect."""
        identity = self._identity
        parts, stage = self._names(header.run_id, attempt_id)
        with _parent(identity, parts) as parent:
            directory = _directory_identity(parent, identity.device)
            if _target(parent, stage, identity.device) is not None:
                raise IndeterminateInventoryPublication("unresolved inventory stage")
            target = _target(parent, parts[-1], identity.device)
            if target is not None:
                data, _ = _read(parent, parts[-1], identity, MAX_INVENTORY_BYTES)
            with _parent(identity, parts) as fresh:
                if (_directory_identity(fresh, identity.device) != directory
                        or _target(fresh, parts[-1], identity.device) != target
                        or _target(fresh, stage, identity.device) is not None):
                    raise InventoryStoreError("inventory observation changed")
            if target is None:
                raise InventoryAbsent("selected inventory not observed")
        return parse_inventory(data, header=header, attempt_id=attempt_id,
                               validate_plugin_settings=self._validator,
                               known_credentials=known_credentials)

    def create(self, header: RunHeader, inventory: DiscoveryInventory, *,
               authorize: Callable[[RunHeader, str], bool],
               authorize_retention: Callable[[DiscoveryInventory], bool],
               known_credentials: tuple[str, ...] = ()) -> DiscoveryInventory:
        """Publish one new inventory and return independently reread exact bytes.

        Scope and exact-record authority callbacks are bounded local checks
        under the run-allocation lock, without network or nested locks.
        Never replace a target or clean an unresolved stage. Callers must
        establish a fresh attempt or explicit reconciled no-effect authority
        before entering this operation; it does not authorize retries.

        :param header: Independently selected exact original header.
        :param inventory: Canonical candidate associated with this attempt.
        :param authorize: Independent current scope permission.
        :param authorize_retention: Independent exact-record retention permission.
        :param known_credentials: Already-known values for disclosure checks.
        :returns: Exact reread inventory after normal lock release.
        :raises InventoryCollision: Target already exists.
        :raises IndeterminateInventoryPublication: Unresolved or attempted publication.
        :raises InventoryStoreError: Rejection before staging.
        """
        attempted = False
        try:
            if type(inventory) is not DiscoveryInventory or not callable(authorize_retention):
                raise InventoryStoreError("invalid inventory creation input")
            attempt_id = inventory.attempt_id
            checked = parse_inventory(inventory.record, header=header, attempt_id=attempt_id,
                                      validate_plugin_settings=self._validator, known_credentials=known_credentials)
            if checked != inventory:
                raise InventoryStoreError("inconsistent inventory candidate")
            identity = self._identity
            parts, stage = self._names(header.run_id, attempt_id)
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                self._header(header, attempt_id, authorize, known_credentials)
                try:
                    permitted = authorize_retention(checked)
                except Exception:
                    permitted = False
                if permitted is not True:
                    raise InventoryStoreError("inventory retention not authorized")
                with _parent(identity, parts) as parent:
                    directory = _directory_identity(parent, identity.device)
                    if _target(parent, stage, identity.device) is not None:
                        raise IndeterminateInventoryPublication("unresolved inventory stage")
                    if _target(parent, parts[-1], identity.device) is not None:
                        raise InventoryCollision("inventory already exists")
                    attempted = True
                    fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                                 | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=parent)
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(checked.record)
                        stream.flush()
                        os.fchmod(stream.fileno(), self._mode)
                        os.fsync(stream.fileno())
                    # Persist the reservation before attempting publication.
                    os.fsync(parent)
                    staged = _target(parent, stage, identity.device)
                    data, _ = _read(parent, stage, identity, MAX_INVENTORY_BYTES)
                    if staged is None or data != checked.record:
                        raise InventoryStoreError("inventory stage changed")
                    with _parent(identity, parts) as fresh:
                        if (_directory_identity(fresh, identity.device) != directory
                                or _target(fresh, stage, identity.device) != staged
                                or _target(fresh, parts[-1], identity.device) is not None):
                            raise InventoryStoreError("inventory destination changed")
                    _rename_noreplace(parent, stage, parts[-1])
                    os.fsync(parent)
                    with _parent(identity, parts) as fresh:
                        target = _target(fresh, parts[-1], identity.device)
                        if (_directory_identity(fresh, identity.device) != directory
                                or target is None or target[:4] != staged[:4]
                                or _target(fresh, stage, identity.device) is not None):
                            raise InventoryStoreError("inventory publication changed")
                    observed = self._observe(header, attempt_id, known_credentials)
                    if observed != checked:
                        raise InventoryStoreError("inventory readback differs")
                    self._header(header, attempt_id, authorize, known_credentials)
                    with _parent(identity, parts) as fresh:
                        if (_directory_identity(fresh, identity.device) != directory
                                or _target(fresh, parts[-1], identity.device) != target
                                or _target(fresh, stage, identity.device) is not None):
                            raise InventoryStoreError("inventory publication changed after readback")
            return observed
        except (InventoryCollision, IndeterminateInventoryPublication):
            raise
        except (ApplicationError, OSError, ValueError, TypeError, AttributeError):
            if attempted:
                raise IndeterminateInventoryPublication("inventory publication outcome uncertain") from None
            raise InventoryStoreError("inventory creation rejected before staging") from None

    def load(self, header: RunHeader, attempt_id: str, *,
             authorize: Callable[[RunHeader, str], bool],
             expected_sha256: str | None = None,
             known_credentials: tuple[str, ...] = ()) -> DiscoveryInventory:
        """Inspect one explicitly selected original attempt under coordination.

        Without an independently retained digest the result is observed
        evidence only, suitable for reconciliation, not confirmed work.
        Absence does not establish no effect or permission to retry.

        :param header: Independently selected exact original header.
        :param attempt_id: Exact original attempt UUID.
        :param authorize: Independent current protected-read authority.
        :param expected_sha256: Independently retained exact digest, if established.
        :param known_credentials: Already-known values for disclosure checks.
        :returns: Validated historical bytes after normal lock release.
        :raises InventoryAbsent: Target and stage not observed.
        :raises IndeterminateInventoryPublication: Unresolved staging evidence.
        :raises InventoryStoreError: Unauthorized, corrupt or mismatched state.
        """
        try:
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                self._header(header, attempt_id, authorize, known_credentials)
                observed = self._observe(header, attempt_id, known_credentials)
                if expected_sha256 is not None and observed.sha256 != expected_sha256:
                    raise InventoryStoreError("inventory digest mismatch")
                self._header(header, attempt_id, authorize, known_credentials)
            return observed
        except (InventoryAbsent, IndeterminateInventoryPublication):
            raise
        except (ApplicationError, OSError, ValueError, TypeError, AttributeError):
            raise InventoryStoreError("expected inventory unavailable or inconsistent") from None
