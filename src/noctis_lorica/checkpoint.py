"""Define versioned operation checkpoints and append-only transition history.

The pure state machine records caller-validated evidence. It cannot establish
remote effects, current authorization, quiescence, or generation integrity.
"""

from dataclasses import asdict, dataclass
import json
from uuid import uuid4

from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.discovery_evidence import validate_discovery_evidence, validate_discovery_step
from noctis_lorica.observation_protocol import _bindings, _digest, _path, _text, _token
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import _timestamp, _uuid
from noctis_lorica.scan_evidence import validate_scan_evidence, validate_scan_step

MAX_CHECKPOINT_BYTES = 16 * 1024 * 1024
MAX_EVENTS = 10_000
_FIELDS = {"schema_version", "key", "header_sha256", "history"}
_EVENT_FIELDS = {"state", "timestamp", "reason", "attempt_id", "generation",
                 "bindings", "remote_operation_id"}


class CheckpointError(ApplicationError):
    """Indicate an invalid checkpoint declaration or state transition."""


@dataclass(frozen=True, slots=True, repr=False)
class CheckpointKey:
    """Identify an operation within one explicit run and deployment.

    Phase aggregates are local bookkeeping. Discovery units select a forge
    instance/account; scan units select a project/scanner; consumer units
    select a destination, project, originating scanner and native analyzer.
    Operation names distinguish independently governed work in the same scope.
    """

    deployment_id: str
    run_id: str
    phase: str
    operation: str
    project_id: str | None = None
    instance_id: str | None = None
    scanner_instance_id: str | None = None
    analyzer_id: str | None = None
    account_id: str | None = None

    def __post_init__(self) -> None:
        """Validate exact phase-specific scope without granting authority."""
        try:
            _token(self.deployment_id)
            _uuid(self.run_id)
            _token(self.operation)
            if self.phase not in ("discovery", "scan", "consume"):
                raise CheckpointError("invalid checkpoint phase")
            if self.operation == "phase":
                if any(item is not None for item in (self.project_id, self.instance_id,
                           self.scanner_instance_id, self.analyzer_id, self.account_id)):
                    raise CheckpointError("invalid phase checkpoint scope")
            elif self.phase == "discovery":
                _token(self.instance_id)
                _token(self.account_id)
                if any(item is not None for item in (self.project_id, self.scanner_instance_id, self.analyzer_id)):
                    raise CheckpointError("invalid discovery checkpoint scope")
            elif self.phase == "scan":
                _uuid(self.project_id)
                _token(self.instance_id)
                if any(item is not None for item in (self.scanner_instance_id, self.analyzer_id, self.account_id)):
                    raise CheckpointError("invalid scan checkpoint scope")
            else:
                _uuid(self.project_id)
                _token(self.instance_id)
                _token(self.scanner_instance_id)
                _text(self.analyzer_id)
                if self.account_id is not None:
                    raise CheckpointError("invalid consumer checkpoint scope")
        except (ApplicationError, TypeError, ValueError):
            raise CheckpointError("invalid checkpoint identity") from None

    @property
    def remote(self) -> bool:
        """Conservatively treat every nonaggregate consumer operation as remote."""
        return self.phase == "consume" and self.operation != "phase"

    @property
    def scan(self) -> bool:
        """Identify a nonaggregate scan attempt with generation provenance."""
        return self.phase == "scan" and self.operation != "phase"

    @property
    def filename(self) -> str:
        """Derive the protected filename from the complete versioned identity."""
        return "checkpoint-" + _hash(_canonical([1, asdict(self)])) + ".json"


def new_attempt_id() -> str:
    """Return a fresh UUIDv4 attempt candidate; history rejects reuse."""
    return str(uuid4())


def _object(value: object, fields: set[str]) -> dict:
    """Require exactly the declared object fields."""
    if type(value) is not dict or value.keys() != fields:
        raise CheckpointError("invalid checkpoint fields")
    return value


def _generation(value: object, key: CheckpointKey, state: str) -> None:
    """Validate exact generation scope and declared digest availability."""
    generation = _object(value, {"run_id", "generation_id", "manifest_sha256", "artifact_path", "artifact_sha256"})
    run_id = _uuid(generation["run_id"])
    generation_id = _uuid(generation["generation_id"])
    if len({run_id, generation_id, key.project_id}) != 3:
        raise CheckpointError("generation identity roles must be distinct")
    if key.scan:
        if (run_id != key.run_id or generation["artifact_path"] is not None
                or generation["artifact_sha256"] is not None):
            raise CheckpointError("invalid scan generation scope")
        if state == "running" and generation["manifest_sha256"] is not None:
            raise CheckpointError("new scan cannot claim published evidence")
        if state == "success" or generation["manifest_sha256"] is not None:
            _digest(generation["manifest_sha256"])
    else:
        _digest(generation["manifest_sha256"])
        _path(generation["artifact_path"], absolute=False)
        _digest(generation["artifact_sha256"])


def _event(key: CheckpointKey, value: object, *, version: int = 1) -> dict:
    """Validate one closed transition event before comparing its history."""
    extra = {2: {"scan_evidence"}, 3: {"discovery_evidence"}}.get(version, set())
    row = _object(value, _EVENT_FIELDS | extra)
    state = row["state"]
    if state not in ("pending", "running", "success", "failed", "skipped", "indeterminate"):
        raise CheckpointError("invalid checkpoint state")
    _timestamp(row["timestamp"])
    if state in ("pending", "skipped"):
        if (row["reason"] != ("created" if state == "pending" else "not_required")
                or any(row[field] is not None for field in
                       ("attempt_id", "generation", "bindings", "remote_operation_id"))):
            raise CheckpointError("invalid unattempted event")
        if version == 2:
            validate_scan_evidence(row)
        elif version == 3:
            validate_discovery_evidence(row)
        return row
    _uuid(row["attempt_id"])
    if key.scan or key.remote:
        _generation(row["generation"], key, state)
    elif row["generation"] is not None:
        raise CheckpointError("unexpected generation evidence")
    if key.remote:
        _bindings(row["bindings"], complete=state == "success" and key.operation in
                  ("consume_sarif", "consume_sarif_with_source"))
        if row["remote_operation_id"] is not None:
            _text(row["remote_operation_id"])
        if state == "running" and row["remote_operation_id"] is not None:
            raise CheckpointError("new attempt cannot claim remote operation result")
    elif row["bindings"] is not None or row["remote_operation_id"] is not None:
        raise CheckpointError("unexpected remote evidence")
    if version == 2:
        if row["attempt_id"] in (key.run_id, key.project_id, row["generation"]["generation_id"]):
            raise CheckpointError("overlapping scan attempt identity")
        validate_scan_evidence(row)
    elif version == 3:
        if row["attempt_id"] == key.run_id:
            raise CheckpointError("overlapping discovery attempt identity")
        validate_discovery_evidence(row)
    return row


def _preserve_bindings(previous: dict, current: dict, *, extend: bool) -> None:
    """Reject substitution or disappearance of previously recorded native IDs."""
    for field, old in previous.items():
        if (old is not None or not extend) and current[field] != old:
            raise CheckpointError("remote binding evidence changed")


def _step(key: CheckpointKey, previous: dict, row: dict,
          attempts: set[str], generations: set[str], *, version: int = 1) -> None:
    """Validate one allowed transition and maintain distinct attempt identities.

    Explicit reconciliation reasons represent caller-established observations,
    never evidence obtained by this pure state machine. Consumer retries
    retain the original generation and exact artifact; scan retries allocate
    a new generation rather than overwrite evidence.
    """
    if version == 3:
        validate_discovery_step(previous, row, attempts)
        return
    before, after, reason = previous["state"], row["state"], row["reason"]
    if before in ("pending", "failed") and after == "running":
        if reason != "started" or row["attempt_id"] in attempts:
            raise CheckpointError("invalid new attempt")
        attempts.add(row["attempt_id"])
        if key.scan:
            generation_id = row["generation"]["generation_id"]
            if generation_id in generations:
                raise CheckpointError("scan generation reused")
            generations.add(generation_id)
        if key.remote and before == "failed":
            if row["generation"] != previous["generation"]:
                raise CheckpointError("consumer retry changed generation")
            _preserve_bindings(previous["bindings"], row["bindings"], extend=True)
        return
    if before == "pending" and after == "skipped":
        return
    if version == 2 and before == "running" and after == "running":
        if reason != "prepared" or row["attempt_id"] != previous["attempt_id"] or row["generation"] != previous["generation"]:
            raise CheckpointError("invalid scan preparation")
        validate_scan_step(previous, row)
        return
    if before == "running":
        allowed = {"success": ("confirmed",), "failed": ("definite_failure",),
                   "indeterminate": ("uncertain_remote_effect", "abandoned_remote")}
        if version == 2:
            allowed["indeterminate"] = ("uncertain_local_publication", "abandoned_local_unknown")
        elif not key.remote:
            allowed["failed"] += ("abandoned_local",)
            del allowed["indeterminate"]
    elif before == "indeterminate" and version == 2:
        allowed = {"success": ("reconciled_success",), "failed": ("reconciled_failure", "reconciled_no_effect")}
    elif before == "indeterminate" and key.remote:
        allowed = {"success": ("reconciled_success",), "failed": ("reconciled_no_effect",)}
    else:
        raise CheckpointError("checkpoint state is terminal or transition invalid")
    if reason not in allowed.get(after, ()) or row["attempt_id"] != previous["attempt_id"]:
        raise CheckpointError("invalid checkpoint transition")
    if version == 2:
        validate_scan_step(previous, row)
        if (reason == "reconciled_no_effect" and row["scan_evidence"]["publication"] != "no_effect"
                or reason == "reconciled_failure" and row["scan_evidence"]["publication"] != "published"):
            raise CheckpointError("invalid scan reconciliation reason")
    if key.scan:
        old, new = previous["generation"], row["generation"]
        if any(new[field] != old[field] for field in old if field != "manifest_sha256"):
            raise CheckpointError("scan attempt generation changed")
        if old["manifest_sha256"] is not None and new["manifest_sha256"] != old["manifest_sha256"]:
            raise CheckpointError("scan attempt digest changed")
    if key.remote:
        if row["generation"] != previous["generation"]:
            raise CheckpointError("remote attempt generation changed")
        _preserve_bindings(previous["bindings"], row["bindings"], extend=after == "success")
        old = previous["remote_operation_id"]
        if old is not None and row["remote_operation_id"] != old:
            raise CheckpointError("remote operation identity changed")


@dataclass(frozen=True, slots=True, repr=False)
class Checkpoint:
    """Retain immutable canonical bytes of the validated checkpoint history."""

    key: CheckpointKey
    header_sha256: str
    record: bytes

    @property
    def sha256(self) -> str:
        """Return the exact record digest used for optimistic concurrency."""
        return _hash(self.record)

    def document(self) -> dict:
        """Return a detached decoded copy for trusted callers."""
        return json.loads(self.record)

    @property
    def schema_version(self) -> int:
        """Return the immutable checkpoint schema version."""
        return self.document()["schema_version"]

    @property
    def current(self) -> dict:
        """Return a detached copy of the final transition event."""
        return self.document()["history"][-1]

    @property
    def state(self) -> str:
        """Derive current state from the final validated transition."""
        return self.current["state"]


def parse_checkpoint(record: bytes, *, known_credentials: tuple[str, ...] = ()) -> Checkpoint:
    """Validate exact canonical JSON and replay every declared transition.

    :param record: Complete bounded canonical version-one, managed scan or managed discovery checkpoint.
    :param known_credentials: Explicit already-known credential values.
    :returns: Validated immutable checkpoint.
    :raises CheckpointError: Invalid identity, history, encoding or disclosure.
    """
    if type(record) is not bytes or not 1 <= len(record) <= MAX_CHECKPOINT_BYTES:
        raise CheckpointError("invalid checkpoint length")
    try:
        value = _object(_decode(record), _FIELDS)
        guard_nonsecret_json(value, known_credentials=known_credentials)
        version = value["schema_version"]
        if _canonical(value) != record or type(version) is not int or version not in (1, 2, 3):
            raise CheckpointError("invalid checkpoint version or representation")
        key = CheckpointKey(**value["key"])
        if version == 2 and (not key.scan or key.operation != "scan"):
            raise CheckpointError("version two is reserved for scan execution")
        if version == 3 and (key.phase, key.operation) != ("discovery", "phase"):
            raise CheckpointError("version three is reserved for managed discovery")
        if asdict(key) != value["key"]:
            raise CheckpointError("incomplete checkpoint key")
        _digest(value["header_sha256"])
        history = value["history"]
        if type(history) is not list or not 1 <= len(history) <= MAX_EVENTS:
            raise CheckpointError("invalid checkpoint history length")
        previous = _event(key, history[0], version=version)
        if previous["state"] != "pending":
            raise CheckpointError("checkpoint must begin pending")
        attempts, generations = set(), set()
        for item in history[1:]:
            row = _event(key, item, version=version)
            _step(key, previous, row, attempts, generations, version=version)
            previous = row
        return Checkpoint(key, value["header_sha256"], record)
    except (ApplicationError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        raise CheckpointError("invalid or inconsistent operation checkpoint") from None


def new_checkpoint(key: CheckpointKey, header_sha256: str, timestamp: str, *,
                   known_credentials: tuple[str, ...] = (), schema_version: int = 1) -> Checkpoint:
    """Create explicit pending state for legacy, managed scan or managed discovery.

    :param key: Independently selected operation key.
    :param header_sha256: Independently retained original run header digest.
    :param timestamp: Canonical UTC observation time.
    :param known_credentials: Explicit already-known credential values.
    :param schema_version: One for legacy, two for managed scan, three for managed discovery.
    :returns: Validated pending checkpoint.
    :raises CheckpointError: Invalid or unsupported checkpoint declaration.
    """
    if type(key) is not CheckpointKey:
        raise CheckpointError("invalid checkpoint key")
    event = {"state": "pending", "timestamp": timestamp, "reason": "created",
             "attempt_id": None, "generation": None, "bindings": None, "remote_operation_id": None}
    if schema_version == 2:
        event["scan_evidence"] = None
    elif schema_version == 3:
        event["discovery_evidence"] = None
    return parse_checkpoint(_canonical({"schema_version": schema_version, "key": asdict(key),
        "header_sha256": header_sha256, "history": [event]}), known_credentials=known_credentials)


def advance_checkpoint(checkpoint: Checkpoint, event: dict, *,
                       known_credentials: tuple[str, ...] = ()) -> Checkpoint:
    """Append exactly one event without modifying any original history.

    :param checkpoint: Previously validated exact checkpoint record.
    :param event: Complete caller-validated proposed transition metadata.
    :param known_credentials: Explicit already-known credential values.
    :returns: New validated record preserving all preceding events.
    :raises CheckpointError: Invalid prior record or prohibited transition.
    """
    if type(checkpoint) is not Checkpoint:
        raise CheckpointError("invalid checkpoint input")
    prior = parse_checkpoint(checkpoint.record, known_credentials=known_credentials)
    if prior != checkpoint:
        raise CheckpointError("inconsistent prior checkpoint")
    document = prior.document()
    document["history"].append(event)
    try:
        guard_nonsecret_json(document, known_credentials=known_credentials)
        record = _canonical(document)
    except (ApplicationError, TypeError, ValueError, RecursionError, OverflowError):
        raise CheckpointError("invalid checkpoint event") from None
    return parse_checkpoint(record, known_credentials=known_credentials)


def abandoned_event(checkpoint: Checkpoint, timestamp: str) -> dict:
    """Classify a running attempt only after the caller establishes quiescence.

    No age, PID, lock release or wall-clock observation establishes abandonment.
    Remote attempts may have mutated their destination; managed local
    scans or discovery may have published immutable evidence. The caller must hold applicable
    external ownership and coordination. Neither is a definite failure.
    """
    if checkpoint.state != "running":
        raise CheckpointError("only running attempts can be classified abandoned")
    if checkpoint.schema_version in (2, 3):
        return dict(checkpoint.current, timestamp=timestamp, state="indeterminate",
                    reason="abandoned_local_unknown")
    return dict(checkpoint.current, timestamp=timestamp,
                state="indeterminate" if checkpoint.key.remote else "failed",
                reason="abandoned_remote" if checkpoint.key.remote else "abandoned_local")
