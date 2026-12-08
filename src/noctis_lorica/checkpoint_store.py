"""Persist operation checkpoints with coordinated compare-and-swap updates.

The run-allocation lock protects local header and checkpoint transactions.
It must not be held during external execution or while acquiring a stream
or registry lock. Callers own operation quiescence and remote authority.
"""

import os
import re
import stat
from collections.abc import Callable

from noctis_lorica.checkpoint import (
    MAX_CHECKPOINT_BYTES, Checkpoint, CheckpointKey, advance_checkpoint,
    new_checkpoint, parse_checkpoint,
)
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.discovery_inventory import MAX_INVENTORY_BYTES
from noctis_lorica.discovery_inventory_store import InventoryAbsent, InventoryStore
from noctis_lorica.generation_order import reserve_scan_locked
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.generation_publication import GenerationPublisher, _directory_at
from noctis_lorica.scan_evidence import no_effect_evidence, published_evidence
from noctis_lorica.intelligence_provenance import verify_manifest_intelligence
from noctis_lorica.scan_manifest import GenerationIdentity, _uuid, parse_manifest
from noctis_lorica.record_publication import (
    IndeterminatePublicationError, RecordPublicationError, _directory_identity,
    _parent, _target, publish_record,
)
from noctis_lorica.registry_reader import _read, _stamp
from noctis_lorica.run_header import MAX_HEADER_BYTES, RunHeader
from noctis_lorica.run_store import RunStore
from noctis_lorica.storage_preflight import StorageIdentity


MAX_RUN_ENTRIES = 10_000
MAX_RUN_CHECKPOINT_BYTES = 128 * 1024 * 1024


class CheckpointStoreError(ApplicationError):
    """Indicate invalid, unavailable or inconsistent durable checkpoint state."""


class CheckpointConflictError(CheckpointStoreError):
    """Indicate existing creation or stale compare-and-swap input."""


class IndeterminateCheckpointPublicationError(CheckpointStoreError):
    """Indicate possibly published state requiring explicit reconciliation."""


def _scope(key: CheckpointKey, header: RunHeader, document: dict) -> None:
    """Validate operation identity against the already validated original header.

    This is historical scope validation, not current execution authorization.
    Disabled declarations retain their existing bookkeeping semantics.
    """
    if (type(key) is not CheckpointKey or key.deployment_id != header.deployment_id
            or key.run_id != header.run_id):
        raise CheckpointStoreError("checkpoint storage scope mismatch")
    if key.phase not in document["phases"]:
        raise CheckpointStoreError("checkpoint phase outside original intent")
    if document["schema_version"] == 2:
        intent = document["derived"]
        if (key.operation != ("consume_sarif" if intent["mode"] == "replay" else "scan")
                or key.project_id != intent["project_id"] or key.instance_id != intent["target_instance_id"]
                or (intent["mode"] == "replay" and
                    (key.scanner_instance_id != intent["scanner_instance_id"] or key.analyzer_id != intent["analyzer_id"]))):
            raise CheckpointStoreError("checkpoint outside derived intent")
    if key.operation != "phase":
        instances = document["configuration"]["snapshot"]["deployment"]["instances"]
        instance = next((item for item in instances if item["id"] == key.instance_id), None)
        expected_kind = {"discovery": "forge", "scan": "scanner", "consume": "consumer"}[key.phase]
        if instance is None or instance["kind"] != expected_kind:
            raise CheckpointStoreError("checkpoint instance outside original scope")
        if key.phase == "discovery" and not any(item["id"] == key.account_id for item in instance["accounts"]):
            raise CheckpointStoreError("checkpoint account outside original scope")


def _run_namespace(parent: int, identity: StorageIdentity) -> dict[str, tuple]:
    """Observe bounded protected filenames and stamps in the selected run.

    The current layout permits only the original header, immutable inventory
    siblings and checkpoint records. A stage or unknown entry is a barrier,
    not an authoritative record. Inventory contents are not verified here.

    :param parent: Open, independently checked run-directory descriptor.
    :param identity: Expected local storage observation.
    :returns: Literal names and local metadata stamps, excluding atime.
    :raises CheckpointStoreError: Unsafe, unknown or excessive entries.
    :raises OSError: Namespace observation failed.
    """
    entries = {}
    with os.scandir(parent) as directory:
        for entry in directory:
            name = entry.name
            if len(entries) >= MAX_RUN_ENTRIES or name in entries:
                raise CheckpointStoreError("excessive or duplicate run entries")
            if name == "header.json":
                limit = MAX_HEADER_BYTES
            elif re.fullmatch(r"checkpoint-[0-9a-f]{64}\.json", name):
                limit = MAX_CHECKPOINT_BYTES
            elif name.startswith("inventory-") and name.endswith(".json"):
                _uuid(name[10:-5])
                limit = MAX_INVENTORY_BYTES
            else:
                raise CheckpointStoreError("unrecognized or unresolved run entry")
            info = entry.stat(follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_dev != identity.device
                    or info.st_nlink != 1 or info.st_mode & 0o7007
                    or not 1 <= info.st_size <= limit):
                raise CheckpointStoreError("unsafe or excessive run record")
            entries[name] = _stamp(info)
    if "header.json" not in entries:
        raise CheckpointStoreError("run header missing")
    return entries


def _inventory_guard(header: RunHeader, authorize: Callable[[RunHeader], bool],
                     integrity_verified: Callable[[], bool], quiescent: Callable[[], bool]) -> None:
    """Require independent literal-true bounded local observation guards."""
    try:
        allowed = (integrity_verified() is True and quiescent() is True
                   and authorize(header) is True)
    except Exception:
        raise CheckpointStoreError("run inventory authority or protection unavailable") from None
    if not allowed:
        raise CheckpointStoreError("run inventory authority or protection unavailable")


class CheckpointStore:
    """Create, read and transition one explicit operation record at a time.

    No implicit pending state, arbitrary overwrite or deletion is exposed.
    Generic transitions perform no remote calls or execution authorization.
    Managed scan completion additionally verifies actual local evidence.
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
        self._inventories = InventoryStore(identity, validate_plugin_settings=validate_plugin_settings,
                                           timeout_seconds=timeout_seconds, mode=mode)

    def _header_locked(self, key: CheckpointKey, *, known_credentials: tuple[str, ...]) -> RunHeader:
        """Validate original run and configured operation scope under the held lock."""
        if type(key) is not CheckpointKey or key.deployment_id != self._identity.deployment_id:
            raise CheckpointStoreError("checkpoint storage scope mismatch")
        header = self._runs._load_locked(key.run_id, known_credentials=known_credentials)
        _scope(key, header, header.document())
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

    def inventory(
        self, run_id: str, *, header_sha256: str, expected_keys: tuple[CheckpointKey, ...],
        authorize: Callable[[RunHeader], bool], integrity_verified: Callable[[], bool],
        quiescent: Callable[[], bool], known_credentials: tuple[str, ...] = (),
    ) -> tuple[Checkpoint, ...]:
        """Observe all exact checkpoints in one independently selected run.

        The expected keys are independently selected minimum required records,
        not a list inferred from directory contents. An empty tuple requests
        observation only and cannot establish completeness. Return all observed
        validated records in lexical filename order, including unresolved and
        terminal histories. No checkpoint, inventory or header is changed.

        Hold run-allocation only for bounded local observation. The caller
        establishes whole-run read authority, shared integrity and independent
        former-writer/retention protection throughout the observation and owns
        continued protection after return. Guards must not acquire other locks
        or perform external I/O. The existing coordinator may create its empty
        rendezvous file. This result does not authenticate original evidence,
        prove absence of remote effects or authorize any execution.

        :param run_id: Independently selected canonical original run UUID.
        :param header_sha256: Independently retained exact original header digest.
        :param expected_keys: Explicit minimum expected checkpoint identities.
        :param authorize: Independent current authority to inspect the whole run.
        :param integrity_verified: Independent current shared integrity check.
        :param quiescent: Independent writer quiescence and retention protection.
        :param known_credentials: Explicit already-known credential values.
        :returns: Exact validated checkpoint histories after normal lock release.
        :raises CheckpointStoreError: Missing, unsafe, unauthorized or unstable state.
        """
        try:
            run_id = _uuid(run_id)
            if (type(header_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", header_sha256) is None
                    or type(expected_keys) is not tuple or len(expected_keys) > MAX_RUN_ENTRIES
                    or any(type(key) is not CheckpointKey for key in expected_keys)
                    or len(set(expected_keys)) != len(expected_keys)):
                raise CheckpointStoreError("invalid checkpoint inventory selection")
            identity = self._identity
            parts = ("runs", run_id, "header.json")
            with self._coordinator.acquire(LockKey("run-allocation"), timeout_seconds=self._timeout):
                header = self._runs._load_locked(run_id, known_credentials=known_credentials)
                if header.sha256 != header_sha256:
                    raise CheckpointStoreError("original run header digest mismatch")
                _inventory_guard(header, authorize, integrity_verified, quiescent)
                document = header.document()
                for key in expected_keys:
                    _scope(key, header, document)
                records = []
                observed_keys = set()
                remaining = MAX_RUN_CHECKPOINT_BYTES
                with _parent(identity, parts) as parent:
                    _directory_identity(parent, identity.device)
                    directory = _stamp(os.fstat(parent))
                    namespace = _run_namespace(parent, identity)
                    original, stamp = _read(parent, "header.json", identity, MAX_HEADER_BYTES)
                    if original != header.record or stamp != namespace["header.json"]:
                        raise CheckpointStoreError("run header changed during inventory")
                    for name in sorted(namespace):
                        if not name.startswith("checkpoint-"):
                            continue
                        record, stamp = _read(parent, name, identity, min(MAX_CHECKPOINT_BYTES, remaining))
                        if stamp != namespace[name]:
                            raise CheckpointStoreError("checkpoint changed during inventory")
                        remaining -= len(record)
                        checkpoint = parse_checkpoint(record, known_credentials=known_credentials)
                        _scope(checkpoint.key, header, document)
                        if (checkpoint.key.filename != name or checkpoint.header_sha256 != header_sha256
                                or checkpoint.key in observed_keys):
                            raise CheckpointStoreError("checkpoint original identity mismatch")
                        observed_keys.add(checkpoint.key)
                        records.append(checkpoint)
                    if not set(expected_keys).issubset(observed_keys):
                        raise CheckpointStoreError("expected checkpoint missing")
                    _inventory_guard(header, authorize, integrity_verified, quiescent)
                    with _parent(identity, parts) as current:
                        _directory_identity(current, identity.device)
                        if (_stamp(os.fstat(current)) != directory
                                or _run_namespace(current, identity) != namespace
                                or _stamp(os.fstat(current)) != directory
                                or _stamp(os.fstat(parent)) != directory):
                            raise CheckpointStoreError("run namespace changed during inventory")
            return tuple(records)
        except (ApplicationError, OSError, TypeError, ValueError, OverflowError):
            raise CheckpointStoreError("expected checkpoint inventory unavailable or inconsistent") from None

    def _write(self, key: CheckpointKey, *, header_sha256: str | None,
               expected_sha256: str | None, timestamp: str | None, event: dict | None,
               known_credentials: tuple[str, ...], create: bool, schema_version: int = 1,
               scan_guard: Callable[[], bool] | None = None,
               discovery_resolver: Callable[[RunHeader, Checkpoint], dict] | None = None) -> Checkpoint:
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
                    updated = new_checkpoint(key, header.sha256, timestamp, known_credentials=known_credentials,
                                             schema_version=schema_version)
                else:
                    if old.sha256 != expected_sha256:
                        raise CheckpointConflictError("checkpoint revision changed")
                    if discovery_resolver is not None:
                        event = discovery_resolver(header, old)
                    updated = advance_checkpoint(old, event, known_credentials=known_credentials)
                if updated.schema_version == 2 and updated.state in ("success", "failed"):
                    if scan_guard is None or scan_guard() is not True:
                        raise CheckpointStoreError("managed scan terminal evidence requires independent verification")
                if updated.schema_version == 3 and updated.state in ("success", "failed"):
                    if discovery_resolver is None:
                        raise CheckpointStoreError("managed discovery terminal evidence requires verification")
                if key.scan and updated.state == "running" and old.state != "running":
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
                if discovery_resolver is not None and discovery_resolver(header, old) != event:
                    raise CheckpointStoreError("discovery evidence changed during checkpoint publication")
            if scan_guard is not None and scan_guard() is not True:
                raise CheckpointStoreError("scan outcome protection changed")
            return observed
        except CheckpointConflictError:
            raise
        except (ApplicationError, OSError, ValueError, TypeError):
            if attempted:
                raise IndeterminateCheckpointPublicationError("checkpoint publication outcome uncertain") from None
            raise CheckpointStoreError("checkpoint update rejected before replacement") from None

    def create(self, key: CheckpointKey, *, header_sha256: str, timestamp: str,
               known_credentials: tuple[str, ...] = (), schema_version: int = 1) -> Checkpoint:
        """Publish a new pending checkpoint once for the original header.

        :param key: Exact selected operation identity.
        :param header_sha256: Independently retained original run header digest.
        :param timestamp: Explicit canonical UTC observation time.
        :param schema_version: One for legacy, two for managed scan, three for managed discovery.
        :param known_credentials: Explicit already-known credential values.
        :returns: Newly published pending record.
        :raises CheckpointStoreError: Rejected, conflicting or indeterminate creation.
        """
        return self._write(key, header_sha256=header_sha256, expected_sha256=None, timestamp=timestamp,
                           event=None, known_credentials=known_credentials, create=True,
                           schema_version=schema_version)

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

    def finish_scan(self, key: CheckpointKey, *, expected_sha256: str, timestamp: str,
                    publication: str, authorized: Callable[[], bool], quiescent: Callable[[], bool],
                    no_effect: Callable[[], bool] | None = None,
                    known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Resolve a version-two attempt from independently verified local evidence.

        Require caller-owned current authority, stable protected storage,
        operation ownership, former-writer quiescence and retention exclusion
        throughout both report observation and checkpoint CAS. Observe under
        report-run coordination; release before acquiring run-allocation.
        No-effect additionally requires caller-established absence of prior
        publication/retirement, not merely a missing destination today.
        An absent or unsafe parent is not evidence of no effect. The caller
        must establish the exact report-run parent before starting work.
        Never infer success from a stage, current manifest digest or filename.

        :param key: Exact original scan checkpoint scope.
        :param expected_sha256: Independently retained checkpoint CAS digest.
        :param timestamp: Canonical UTC outcome observation time.
        :param publication: Published or no_effect; uncertainty stays unresolved.
        :param authorized: Current exact outcome/reconciliation authorizer.
        :param quiescent: Independent protection and former-writer verifier.
        :param no_effect: Required for no_effect; independent evidence that no
            publication occurred or was retired, beyond current path absence.
        :param known_credentials: Explicit known disclosure values.
        :returns: Durable terminal scan checkpoint after normal release.
        :raises CheckpointStoreError: Rejected, conflicting or uncertain outcome.
        """
        def guard() -> bool:
            """Require literal current authority and quiescence."""
            try:
                return (callable(authorized) and authorized() is True
                        and callable(quiescent) and quiescent() is True
                        and (publication != "no_effect"
                             or (callable(no_effect) and no_effect() is True)))
            except Exception:
                return False

        try:
            if publication not in ("published", "no_effect") or not guard():
                raise CheckpointStoreError("scan outcome authority unavailable")
            prior = self.load(key, known_credentials=known_credentials)
            if prior.sha256 != expected_sha256:
                raise CheckpointConflictError("checkpoint revision changed")
            if prior.schema_version != 2 or prior.state not in ("running", "indeterminate"):
                raise CheckpointStoreError("unresolved managed scan required")
            header = self._runs.load(key.run_id, expected_sha256=prior.header_sha256,
                                     known_credentials=known_credentials)
            original_plugin = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                                   if row["instance_id"] == key.instance_id)
            current = prior.current
            intent = current["scan_evidence"]
            generation = GenerationIdentity(key.deployment_id, key.run_id, key.project_id,
                                            key.instance_id, current["generation"]["generation_id"])
            parts = ("reports", key.project_id, key.run_id, generation.generation_id)
            with GenerationPublisher(self._identity, timeout_seconds=self._timeout).lock(generation):
                if not guard():
                    raise CheckpointStoreError("scan outcome authority unavailable")
                if publication == "published":
                    prepared = intent["prepared_manifest_sha256"]
                    if prepared is None:
                        raise CheckpointStoreError("independent manifest digest unavailable")
                    manifest, digest, canonical = inspect_generation(
                        self._identity, key.project_id, key.run_id, generation.generation_id,
                        expected_sha256=prepared, quiescent=guard)
                    if (manifest.identity != generation or digest != prepared or not canonical):
                        raise CheckpointStoreError("published scan identity mismatch")
                    manifest = parse_manifest(manifest.record, known_credentials=known_credentials)
                    document = manifest.document()
                    plugin = document["plugin"]
                    if any(plugin[field] != original_plugin[field] for field in plugin):
                        raise CheckpointStoreError("published scan plugin differs from original header")
                    configured = next(row for row in
                        header.document()["configuration"]["snapshot"]["deployment"]["instances"]
                        if row["id"] == key.instance_id)
                    configured_identity = configured["configuration"].get("execution_identity")
                    if (configured_identity is not None
                            and (document["schema_version"] != 2
                                 or document["execution_identity"] != configured_identity)):
                        raise CheckpointStoreError(
                            "published scanner execution identity differs from original intent"
                        )
                    verify_manifest_intelligence(header, manifest)
                    evidence = published_evidence(manifest)
                    if evidence["expected_analyzers"] != intent["expected_analyzers"]:
                        raise CheckpointStoreError("published scan analyzer scope mismatch")
                else:
                    with _parent(self._identity, parts) as parent:
                        stamp = _stamp(os.fstat(parent))
                        if _directory_at(parent, parts[-1], self._identity.device) is not None:
                            raise CheckpointStoreError("scan publication exists")
                        with _parent(self._identity, parts) as reopened:
                            if (_stamp(os.fstat(reopened)) != stamp
                                    or _directory_at(reopened, parts[-1], self._identity.device) is not None
                                    or _stamp(os.fstat(parent)) != stamp):
                                raise CheckpointStoreError("scan namespace changed")
                    evidence = no_effect_evidence(intent)
                    digest = None
                if not guard():
                    raise CheckpointStoreError("scan outcome authority unavailable")
            state = "success" if evidence["outcome"] == "success" else "failed"
            reason = ("confirmed" if state == "success" else "definite_failure")
            if prior.state == "indeterminate":
                reason = ("reconciled_success" if state == "success" else
                          "reconciled_failure" if publication == "published" else "reconciled_no_effect")
            event = dict(current, state=state, reason=reason, timestamp=timestamp,
                         generation=dict(current["generation"], manifest_sha256=digest),
                         scan_evidence=evidence)
        except CheckpointConflictError:
            raise
        except (ApplicationError, OSError, TypeError, ValueError, KeyError, StopIteration):
            raise CheckpointStoreError("scan outcome verification rejected or incomplete") from None
        return self._write(key, header_sha256=None, expected_sha256=expected_sha256, timestamp=None,
                           event=event, known_credentials=known_credentials, create=False, scan_guard=guard)


    def finish_discovery(self, key: CheckpointKey, *, expected_sha256: str, timestamp: str,
                         publication: str, authorized: Callable[[RunHeader, str], bool],
                         quiescent: Callable[[], bool], no_effect: Callable[[], bool] | None = None,
                         known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Resolve the exact managed discovery attempt under run-allocation coordination.

        A published result must match the digest anchored in running/prepared.
        Verify the actual immutable inventory before and after the checkpoint
        replacement without nesting the run-allocation lock. No-effect
        requires independently verified absence of publication, retirement
        and unreconciled consequential effects, including registration,
        not merely the absence of the inventory target and stage.
        Callers own stable storage, operation ownership, retention exclusion
        and former-writer quiescence throughout; callbacks must be bounded
        local checks without nested locks or external operations.

        :param key: Original discovery phase checkpoint key.
        :param expected_sha256: Independently retained checkpoint CAS digest.
        :param timestamp: Canonical UTC observation time.
        :param publication: Published or no_effect; unresolved stays unresolved.
        :param authorized: Independent current header/attempt reconciliation authority.
        :param quiescent: Independent protection and former-writer verifier.
        :param no_effect: Independent no-effect and prior-history verifier, required
            for no_effect; does not authorize another attempt.
        :param known_credentials: Explicit already-known credential values.
        :returns: Durable terminal checkpoint after normal lock release.
        :raises CheckpointStoreError: Rejected, conflicting or uncertain outcome.
        """
        def resolve(header: RunHeader, prior: Checkpoint) -> dict:
            """Derive terminal evidence from actual protected inventory or absence."""
            if prior.schema_version != 3 or prior.state not in ("running", "indeterminate"):
                raise CheckpointStoreError("unresolved managed discovery required")
            current = prior.current
            attempt_id = current["attempt_id"]
            intent = current["discovery_evidence"]

            def guard(original: RunHeader, attempt: str) -> bool:
                """Check current exact authority and independently established protection."""
                try:
                    return (original == header and attempt == attempt_id
                            and callable(authorized) and authorized(original, attempt) is True
                            and callable(quiescent) and quiescent() is True
                            and (publication != "no_effect"
                                 or (callable(no_effect) and no_effect() is True)))
                except Exception:
                    return False

            if publication not in ("published", "no_effect") or not guard(header, attempt_id):
                raise CheckpointStoreError("discovery outcome authority unavailable")
            self._inventories._header(header, attempt_id, guard, known_credentials)
            prepared = intent["prepared_inventory_sha256"]
            if publication == "published":
                if prepared is None:
                    raise CheckpointStoreError("independent inventory digest unavailable")
                inventory = self._inventories._observe(header, attempt_id, known_credentials)
                if inventory.sha256 != prepared:
                    raise CheckpointStoreError("published inventory digest mismatch")
                disposition = inventory.document()["disposition"]
                digest = inventory.sha256
            else:
                try:
                    self._inventories._observe(header, attempt_id, known_credentials)
                except InventoryAbsent:
                    pass
                else:
                    raise CheckpointStoreError("discovery inventory exists")
                disposition = digest = None
            self._inventories._header(header, attempt_id, guard, known_credentials)
            state = "success" if disposition == "complete" else "failed"
            reason = "confirmed" if state == "success" else "definite_failure"
            if prior.state == "indeterminate":
                reason = ("reconciled_success" if state == "success" else
                          "reconciled_failure" if publication == "published" else "reconciled_no_effect")
            return dict(current, state=state, reason=reason, timestamp=timestamp,
                        discovery_evidence=dict(intent, publication=publication,
                                                inventory_sha256=digest, disposition=disposition))

        return self._write(key, header_sha256=None, expected_sha256=expected_sha256, timestamp=None,
                           event=None, known_credentials=known_credentials, create=False,
                           discovery_resolver=resolve)
