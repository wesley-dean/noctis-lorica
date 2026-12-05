"""Maintain durable scan attempt order under the run-allocation lock.

Sequence is the append position of an explicitly reserved scan attempt.
All participants must use this boundary before scan execution. The
operator must protect order history and never recreate lost state.
"""

import os
from dataclasses import asdict

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _token
from noctis_lorica.record_publication import _directory_identity, _parent, _target, publish_record
from noctis_lorica.registry_reader import _read, _stamp
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity, _uuid
from noctis_lorica.storage_preflight import StorageIdentity

MAX_ORDER_BYTES = 16 * 1024 * 1024
MAX_GENERATIONS = 100_000


class OrderingError(ApplicationError):
    """Indicate missing, invalid, conflicting or uncertain order metadata."""


def _read_record(identity: StorageIdentity, name: str) -> dict | None:
    """Read one protected order record using the caller's applicable lock."""
    parts = ("runs", name)
    with _parent(identity, parts) as parent:
        directory = _directory_identity(parent, identity.device)
        if _target(parent, name, identity.device) is None:
            return None
        record, stamp = _read(parent, name, identity, MAX_ORDER_BYTES)
        with _parent(identity, parts) as current:
            if (_directory_identity(current, identity.device) != directory
                    or _stamp(os.stat(name, dir_fd=current, follow_symlinks=False)) != stamp):
                raise OrderingError("order record changed during read")
    value = _decode(record)
    guard_nonsecret_json(value)
    if type(value) is not dict or _canonical(value) != record:
        raise OrderingError("invalid order record representation")
    return value


def _write_record(identity: StorageIdentity, name: str, value: dict, *,
                  create: bool, mode: int) -> None:
    """Publish one protected order record and verify its readback under lock."""
    guard_nonsecret_json(value)
    record = _canonical(value)
    if not 1 <= len(record) <= MAX_ORDER_BYTES:
        raise OrderingError("order record capacity exceeded")
    publish_record(identity, f"runs/{name}", record, allow_missing=create, mode=mode)
    if _read_record(identity, name) != value:
        raise OrderingError("order publication differs")


def _scope(identity: StorageIdentity, project_id: str, scanner_id: str) -> list:
    """Build the exact deployment/storage/project/scanner ordering namespace."""
    return [identity.deployment_id, identity.storage_id, _uuid(project_id), _token(scanner_id)]


def _name(scope: list) -> str:
    """Hash the versioned generation scope into a literal filename."""
    return "generation-order-" + _hash(_canonical([1, *scope])) + ".json"


def _ledger(identity: StorageIdentity, project_id: str, scanner_id: str) -> tuple[str, dict]:
    """Validate the entire append-only reservation ledger for one source stream."""
    scope = _scope(identity, project_id, scanner_id)
    name = _name(scope)
    value = _read_record(identity, name)
    if (value is None or set(value) != {"schema_version", "scope", "reservations"}
            or type(value["schema_version"]) is not int or value["schema_version"] != 1
            or value["scope"] != scope or type(value["reservations"]) is not list
            or len(value["reservations"]) > MAX_GENERATIONS):
        raise OrderingError("generation order unavailable or invalid")
    generations, attempts = set(), set()
    for row in value["reservations"]:
        if type(row) is not dict or set(row) != {"key", "generation_id", "attempt_id"}:
            raise OrderingError("invalid generation reservation")
        key = CheckpointKey(**row["key"])
        if (asdict(key) != row["key"] or not key.scan or key.deployment_id != scope[0]
                or key.project_id != project_id or key.instance_id != scanner_id):
            raise OrderingError("generation reservation scope mismatch")
        generation_id, attempt_id = _uuid(row["generation_id"]), _uuid(row["attempt_id"])
        if (generation_id in generations or attempt_id in attempts
                or len({key.run_id, key.project_id, generation_id}) != 3):
            raise OrderingError("duplicate or inconsistent generation reservation")
        generations.add(generation_id)
        attempts.add(attempt_id)
    return name, value


def initialize_generation_order(identity: StorageIdentity, project_id: str, scanner_id: str, *,
                                authorize_empty, timeout_seconds: float = 30,
                                mode: int = 0o600) -> None:
    """Explicitly initialize a genuinely new source scope, never recover lost history.

    The trusted operator must establish that no earlier generation order
    exists or is needed. The callback is not proof of that condition by
    itself. Missing history on an existing scope requires reconciliation.

    :param identity: Independently verified storage.
    :param project_id: Application-owned project UUID.
    :param scanner_id: Configured scanner instance.
    :param authorize_empty: Trusted empty-history authorization callback.
    :param timeout_seconds: Lock contention budget.
    :param mode: Protected record mode.
    :raises OrderingError: Initialization rejected or outcome uncertain.
    """
    try:
        scope = _scope(identity, project_id, scanner_id)
        with FilesystemCoordinator(identity).acquire(LockKey("run-allocation"), timeout_seconds=timeout_seconds):
            name = _name(scope)
            if _read_record(identity, name) is not None or authorize_empty(tuple(scope)) is not True:
                raise OrderingError("generation order initialization denied")
            _write_record(identity, name, {"schema_version": 1, "scope": scope, "reservations": []},
                          create=True, mode=mode)
    except (ApplicationError, OSError, TypeError, ValueError, KeyError):
        raise OrderingError("generation order initialization rejected or uncertain") from None


def reserve_scan_locked(identity: StorageIdentity, running: Checkpoint, *, mode: int) -> None:
    """Append an order reservation before publishing a new running scan.

    Caller holds run-allocation and has validated the original checkpoint
    transition. A crash may leave a gap, never a reusable sequence.
    No successful scan may be registered retroactively.
    """
    key = running.key
    if not key.scan or running.state != "running":
        raise OrderingError("new running scan required")
    name, ledger = _ledger(identity, key.project_id, key.instance_id)
    event = running.current
    row = {"key": asdict(key), "generation_id": event["generation"]["generation_id"],
           "attempt_id": event["attempt_id"]}
    if (len(ledger["reservations"]) >= MAX_GENERATIONS
            or any(item["generation_id"] == row["generation_id"] or item["attempt_id"] == row["attempt_id"]
                   for item in ledger["reservations"])):
        raise OrderingError("generation reservation already exists or capacity exceeded")
    ledger["reservations"].append(row)
    _write_record(identity, name, ledger, create=False, mode=mode)


def lookup_scan_reservation(identity: StorageIdentity, generation: GenerationIdentity, *,
                            timeout_seconds: float = 30) -> tuple[int, dict]:
    """Observe the original reservation without allocating or admitting delivery.

    :param identity: Independently verified storage identity.
    :param generation: Exact independently selected generation scope.
    :param timeout_seconds: Existing run-allocation contention budget.
    :returns: Original sequence and detached reservation declaration.
    :raises OrderingError: Missing or mismatched reservation.
    """
    if type(generation) is not GenerationIdentity or generation.deployment_id != identity.deployment_id:
        raise OrderingError("generation reservation deployment mismatch")
    with FilesystemCoordinator(identity).acquire(LockKey("run-allocation"), timeout_seconds=timeout_seconds):
        _, ledger = _ledger(identity, generation.project_id, generation.scanner_instance_id)
        for index, row in enumerate(ledger["reservations"], 1):
            if row["generation_id"] == generation.generation_id:
                if row["key"]["run_id"] != generation.run_id:
                    raise OrderingError("generation reservation run mismatch")
                return index, row
    raise OrderingError("generation has no original order reservation")


def lookup_generation(identity: StorageIdentity, consumer: Checkpoint, *,
                      timeout_seconds: float) -> tuple[int, dict]:
    """Find the original pre-scan reservation, never allocate on delivery."""
    key, evidence = consumer.key, consumer.current["generation"]
    generation = GenerationIdentity(key.deployment_id, evidence["run_id"], key.project_id,
                                    key.scanner_instance_id, evidence["generation_id"])
    return lookup_scan_reservation(identity, generation, timeout_seconds=timeout_seconds)
