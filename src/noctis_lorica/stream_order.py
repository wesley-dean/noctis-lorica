"""Guard destination delivery against stale or uncertain generation order.

The stream lock covers admission, mutation and checkpoint outcome.
Persist a pointer before mutation, then resolve it from exact durable
attempt history on the next admission. No remote service is called here.
"""

from dataclasses import asdict

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import OrderingError, _read_record, _write_record, lookup_generation
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import _uuid
from noctis_lorica.storage_preflight import StorageIdentity

DELIVERY_OPERATIONS = ("consume_sarif", "consume_sarif_with_source")


def stream_lock(key: CheckpointKey) -> LockKey:
    """Return the same exact destination-stream key used by remote intent."""
    if type(key) is not CheckpointKey or not key.remote:
        raise OrderingError("remote stream key required")
    return LockKey("destination-stream", (key.instance_id, key.project_id,
                                           key.scanner_instance_id, key.analyzer_id))


class StreamOrdering:
    """Persist a cross-run high-water mark and unresolved attempt pointer.

    Admission is called only within the exact held stream lock. This is
    trusted composition, not a fencing or external authorization token.
    """

    def __init__(self, identity: StorageIdentity, *, validate_plugin_settings=None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Use the same storage, schema and contention policy as checkpoints."""
        self._identity = identity
        self._timeout = timeout_seconds
        self._mode = mode
        self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings,
                                      timeout_seconds=timeout_seconds)
        self._coordinator = FilesystemCoordinator(identity)

    def _scope(self, key: CheckpointKey) -> list:
        """Bind destination scope to independently observed deployment and storage."""
        if key.deployment_id != self._identity.deployment_id:
            raise OrderingError("stream deployment mismatch")
        return [key.deployment_id, self._identity.storage_id, *stream_lock(key).components]

    def _record(self, key: CheckpointKey) -> tuple[str, dict | None]:
        """Load and validate exact stream state, without treating absence as empty."""
        scope = self._scope(key)
        name = "stream-order-" + _hash(_canonical([1, *scope])) + ".json"
        value = _read_record(self._identity, name)
        if value is not None:
            if (set(value) != {"schema_version", "scope", "confirmed", "intent"}
                    or type(value["schema_version"]) is not int or value["schema_version"] != 1
                    or value["scope"] != scope or type(value["confirmed"]) is not int
                    or not 0 <= value["confirmed"] <= 100_000):
                raise OrderingError("invalid stream ordering record")
            intent = value["intent"]
            if intent is not None:
                if (type(intent) is not dict or set(intent) != {"key", "attempt_id", "sequence"}
                        or type(intent["sequence"]) is not int
                        or not 1 <= intent["sequence"] <= 100_000):
                    raise OrderingError("invalid stream intent pointer")
                pointer = CheckpointKey(**intent["key"])
                if asdict(pointer) != intent["key"] or self._scope(pointer) != scope:
                    raise OrderingError("stream intent scope mismatch")
                _uuid(intent["attempt_id"])
        return name, value

    def initialize(self, key: CheckpointKey, *, authorize_empty) -> None:
        """Explicitly initialize only a verified new destination stream.

        The operator must establish that no prior relevant remote delivery
        or unresolved intent exists. Never use initialization to repair
        missing state or reset a high-water mark.
        """
        try:
            with self._coordinator.acquire(stream_lock(key), timeout_seconds=self._timeout):
                name, value = self._record(key)
                if value is not None or authorize_empty(tuple(self._scope(key))) is not True:
                    raise OrderingError("stream initialization denied")
                _write_record(self._identity, name, {"schema_version": 1, "scope": self._scope(key),
                              "confirmed": 0, "intent": None}, create=True, mode=self._mode)
        except (ApplicationError, OSError, TypeError, ValueError, KeyError):
            raise OrderingError("stream initialization rejected or uncertain") from None

    def _sequence(self, consumer: Checkpoint, *, known_credentials: tuple[str, ...]) -> int:
        """Require a reserved scan attempt and matching successful manifest evidence."""
        sequence, reservation = lookup_generation(self._identity, consumer, timeout_seconds=self._timeout)
        scan = self._store.load(CheckpointKey(**reservation["key"]), known_credentials=known_credentials)
        event, evidence = scan.current, consumer.current["generation"]
        if (scan.state != "success" or event["attempt_id"] != reservation["attempt_id"]
                or event["generation"]["generation_id"] != evidence["generation_id"]
                or event["generation"]["manifest_sha256"] != evidence["manifest_sha256"]):
            raise OrderingError("generation does not match confirmed scan evidence")
        return sequence

    def _resolve(self, value: dict, *, known_credentials: tuple[str, ...]) -> None:
        """Resolve the previous exact attempt from durable history; ambiguity blocks."""
        intent = value["intent"]
        if intent is None:
            return
        key = CheckpointKey(**intent["key"])
        checkpoint = self._store.load(key, known_credentials=known_credentials)
        history = [event for event in checkpoint.document()["history"]
                   if event["attempt_id"] == intent["attempt_id"]]
        if not history or history[0]["state"] != "running":
            raise OrderingError("stream intent attempt unavailable")
        # Reconstruct the exact running checkpoint for generation verification.
        document = checkpoint.document()
        index = next(i for i, event in enumerate(document["history"])
                     if event["attempt_id"] == intent["attempt_id"])
        from noctis_lorica.checkpoint import parse_checkpoint
        document["history"] = document["history"][:index + 1]
        running = parse_checkpoint(_canonical(document), known_credentials=known_credentials)
        if self._sequence(running, known_credentials=known_credentials) != intent["sequence"]:
            raise OrderingError("stream intent generation order mismatch")
        final = history[-1]["state"]
        if final not in ("success", "failed"):
            raise OrderingError("previous stream outcome unresolved")
        if final == "success" and key.operation in DELIVERY_OPERATIONS:
            value["confirmed"] = max(value["confirmed"], intent["sequence"])
        value["intent"] = None

    def admit_locked(self, running: Checkpoint, *, known_credentials: tuple[str, ...] = ()) -> None:
        """Reserve exact stream intent before an independently authorized mutation.

        Caller holds the stream lock through outcome publication. Missing,
        equal completed, stale or ambiguous state fails closed. Non-delivery
        operations also reserve ambiguity but do not advance delivery order.
        No historical override is supported, even with current authorization.
        """
        try:
            if type(running) is not Checkpoint or not running.key.remote or running.state != "running":
                raise OrderingError("durable running remote intent required")
            key = running.key
            if self._store.load(key, known_credentials=known_credentials) != running:
                raise OrderingError("remote intent changed")
            name, value = self._record(key)
            if value is None:
                raise OrderingError("stream ordering not initialized")
            self._resolve(value, known_credentials=known_credentials)
            sequence = self._sequence(running, known_credentials=known_credentials)
            if sequence < value["confirmed"] or (sequence == value["confirmed"]
                                                  and key.operation in DELIVERY_OPERATIONS):
                raise OrderingError("stale or already delivered generation")
            value["intent"] = {"key": asdict(key), "attempt_id": running.current["attempt_id"],
                               "sequence": sequence}
            _write_record(self._identity, name, value, create=False, mode=self._mode)
        except (ApplicationError, OSError, TypeError, ValueError, KeyError):
            raise OrderingError("stream admission rejected or uncertain") from None
