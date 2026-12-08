"""Verify selected original resume evidence without admitting or executing work.

ADR-142 composes protected immutable run, inventory, checkpoint and report
observations. Current execution policy, credentials and recovery are separate.
All callbacks are independently trusted bounded local observations; they
must not obtain other locks or contact external services.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.discovery_inventory import DiscoveryInventory
from noctis_lorica.discovery_inventory_store import InventoryAbsent, InventoryStore
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_inspection import inspect_generation, list_generations
from noctis_lorica.generation_order import lookup_scan_reservation
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.run_header import RunHeader
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_evidence import published_evidence
from noctis_lorica.intelligence_provenance import verify_manifest_intelligence
from noctis_lorica.scan_manifest import GenerationIdentity, ScanManifest, _uuid, parse_manifest
from noctis_lorica.storage_preflight import StorageIdentity

MAX_REFERENCES = 10_000
MAX_HISTORY_EVENTS = 100_000
MAX_EVIDENCE_BYTES = 256 * 1024 * 1024


class ResumeEvidenceError(ApplicationError):
    """Indicate unavailable, inconsistent or unauthorized original evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class ResumeEvidence:
    """Retain immutable observed evidence, not a plan or execution authority.

    Selected inventory may be absent for pending, unresolved or recorded
    no-effect discovery. Earlier published attempts remain in inventories.
    A retained manifest can describe failed or partial required work.
    All checkpoint states and histories remain unchanged.
    """

    header: RunHeader
    checkpoints: tuple[Checkpoint, ...]
    inventory: DiscoveryInventory | None
    inventories: tuple[DiscoveryInventory, ...]
    manifests: tuple[ScanManifest, ...]


class _Observation:
    """Keep one bounded, caller-protected verification session and read cache."""

    def __init__(self, identity, selections, *, authorize_run, authorize_inventory,
                 authorize_generation, integrity_verified, quiescent,
                 validate_plugin_settings, known_credentials):
        """Retain the independently selected digests and read-only collaborators."""
        self.identity = identity
        self.selections = selections
        self.authorize_run = authorize_run
        self.authorize_inventory = authorize_inventory
        self.authorize_generation = authorize_generation
        self.integrity_verified = integrity_verified
        self.quiescent = quiescent
        self.known = known_credentials
        self.runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings)
        self.store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
        self.inventory_store = InventoryStore(identity, validate_plugin_settings=validate_plugin_settings)
        self.headers = {}
        self.checkpoints = {}
        self.inventories = {}
        self.manifests = {}
        self.reservations = {}
        self.absent_inventories = set()
        self.absent_generations = set()
        self.bytes = 0
        self.events = 0
        self.references = 0

    def protected(self) -> bool:
        """Check independently established shared integrity and ongoing protection."""
        return self.integrity_verified() is True and self.quiescent() is True

    def run_guard(self, header: RunHeader) -> bool:
        """Bind current whole-run inspection permission to the selected digest."""
        return (self.protected() and self.selections.get(header.run_id) == header.sha256
                and self.authorize_run(header) is True)

    def inventory_guard(self, header: RunHeader, attempt_id: str) -> bool:
        """Check exact original inventory inspection authority under the local lock."""
        return self.run_guard(header) and self.authorize_inventory(header, attempt_id) is True

    def generation_guard(self, header: RunHeader, generation: GenerationIdentity) -> bool:
        """Check exact original generation inspection authority, not delivery."""
        return self.run_guard(header) and self.authorize_generation(header, generation) is True

    def account(self, record: bytes, *, events: int = 0) -> None:
        """Reject excessive aggregate retained metadata and verification work."""
        self.bytes += len(record)
        self.events += events
        self.references += 1
        if (self.bytes > MAX_EVIDENCE_BYTES or self.events > MAX_HISTORY_EVENTS
                or self.references > MAX_REFERENCES):
            raise ResumeEvidenceError("resume evidence capacity exceeded")

    def header(self, run_id: str) -> RunHeader:
        """Read an explicitly independently selected original header, never latest."""
        if run_id not in self.headers:
            expected = self.selections.get(run_id)
            _digest(expected)
            header = self.runs.load(run_id, expected_sha256=expected, known_credentials=self.known)
            self.account(header.record)
            self.headers[run_id] = header
        header = self.headers[run_id]
        if not self.run_guard(header):
            raise ResumeEvidenceError("original run inspection denied")
        return header

    def remember(self, checkpoint: Checkpoint) -> Checkpoint:
        """Retain exact checkpoint history and reject conflicting observations."""
        header = self.header(checkpoint.key.run_id)
        if checkpoint.header_sha256 != header.sha256:
            raise ResumeEvidenceError("checkpoint original header mismatch")
        previous = self.checkpoints.get(checkpoint.key)
        if previous is not None and previous != checkpoint:
            raise ResumeEvidenceError("checkpoint changed during resume observation")
        if previous is None:
            self.account(checkpoint.record, events=len(checkpoint.document()["history"]))
            self.checkpoints[checkpoint.key] = checkpoint
        return checkpoint

    def checkpoint(self, key: CheckpointKey) -> Checkpoint:
        """Load one exact original checkpoint or reuse an already observed record."""
        self.header(key.run_id)
        if key in self.checkpoints:
            return self.checkpoints[key]
        return self.remember(self.store.load(key, known_credentials=self.known))

    def inventory(self, header: RunHeader, event: dict) -> DiscoveryInventory | None:
        """Verify a retained terminal inventory or reobserve recorded absence.

        Absence corroborates recorded no-effect only; it never establishes
        no-effect independently. Unresolved events are not passed here.
        """
        attempt = event["attempt_id"]
        evidence = event["discovery_evidence"]
        key = (header.run_id, attempt)
        if not self.inventory_guard(header, attempt):
            raise ResumeEvidenceError("original inventory inspection denied")
        if evidence["publication"] == "no_effect":
            try:
                self.inventory_store.load(header, attempt, authorize=self.inventory_guard,
                                          known_credentials=self.known)
            except InventoryAbsent:
                self.absent_inventories.add(key)
                return None
            raise ResumeEvidenceError("unexpected inventory for recorded no-effect")
        digest = evidence["inventory_sha256"]
        _digest(digest)
        if key not in self.inventories:
            observed = self.inventory_store.load(
                header, attempt, authorize=self.inventory_guard, expected_sha256=digest,
                known_credentials=self.known)
            self.account(observed.record)
            self.inventories[key] = observed
        observed = self.inventories[key]
        if observed.sha256 != digest or observed.document()["disposition"] != evidence["disposition"]:
            raise ResumeEvidenceError("original inventory outcome mismatch")
        return observed

    def discovery(self, header: RunHeader, *, pinned_attempt: str | None = None,
                  pinned_digest: str | None = None) -> DiscoveryInventory | None:
        """Verify all retained terminal discovery references and exact selection."""
        key = CheckpointKey(header.deployment_id, header.run_id, "discovery", "phase")
        checkpoint = self.checkpoint(key)
        if checkpoint.schema_version != 3:
            raise ResumeEvidenceError("managed discovery evidence required")
        selected = None
        current = checkpoint.current
        for event in checkpoint.document()["history"]:
            if event["state"] not in ("success", "failed"):
                continue
            observed = self.inventory(header, event)
            if pinned_attempt is None:
                if event == current:
                    selected = observed
            elif event["attempt_id"] == pinned_attempt:
                if observed is None or observed.sha256 != pinned_digest:
                    raise ResumeEvidenceError("pinned inventory evidence mismatch")
                selected = observed
        if pinned_attempt is not None and selected is None:
            raise ResumeEvidenceError("pinned published inventory unavailable")
        return selected

    def reservation(self, generation: GenerationIdentity) -> tuple[int, dict]:
        """Read the existing original scan reservation; never admit a stream."""
        if generation not in self.reservations:
            row = lookup_scan_reservation(self.identity, generation)
            self.reservations[generation] = row
        return self.reservations[generation]

    def scan(self, checkpoint: Checkpoint, event: dict) -> ScanManifest | None:
        """Verify a scan attempt's reservation and retained published evidence.

        Unresolved attempts remain unresolved even with a prepared digest.
        No-effect records are corroborated by protected final-name absence,
        not reclassified by it. All exact published bytes are independently
        checked even for failed or partial scanner observations.
        """
        key = checkpoint.key
        if checkpoint.schema_version != 2 or key.operation != "scan":
            raise ResumeEvidenceError("managed scan evidence required")
        header = self.header(key.run_id)
        if event["state"] in ("pending", "skipped"):
            return None
        generation = GenerationIdentity(key.deployment_id, key.run_id, key.project_id,
                                        key.instance_id, event["generation"]["generation_id"])
        if not self.generation_guard(header, generation):
            raise ResumeEvidenceError("original generation inspection denied")
        _, reservation = self.reservation(generation)
        if (reservation["key"] != asdict(key)
                or reservation["attempt_id"] != event["attempt_id"]):
            raise ResumeEvidenceError("original scan reservation mismatch")
        evidence = event["scan_evidence"]
        if evidence["publication"] == "unresolved":
            return None
        if evidence["publication"] == "no_effect":
            with GenerationPublisher(self.identity).lock(generation):
                if generation.generation_id in list_generations(
                        self.identity, key.project_id, key.run_id,
                        quiescent=lambda: self.generation_guard(header, generation)):
                    raise ResumeEvidenceError("unexpected recorded no-effect generation")
            self.absent_generations.add(generation)
            return None
        digest = event["generation"]["manifest_sha256"]
        _digest(digest)
        if generation not in self.manifests:
            with GenerationPublisher(self.identity).lock(generation):
                manifest, observed, canonical = inspect_generation(
                    self.identity, key.project_id, key.run_id, generation.generation_id,
                    expected_sha256=digest, quiescent=lambda: self.generation_guard(header, generation))
                if manifest.identity != generation or observed != digest or not canonical:
                    raise ResumeEvidenceError("original generation identity mismatch")
                manifest = parse_manifest(manifest.record, known_credentials=self.known)
            self.account(manifest.record)
            self.manifests[generation] = manifest
        manifest = self.manifests[generation]
        verify_manifest_intelligence(header, manifest)
        plugin = manifest.document()["plugin"]
        original = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                        if row["instance_id"] == key.instance_id)
        if (manifest.sha256 != digest or any(plugin[field] != original[field] for field in plugin)
                or published_evidence(manifest) != evidence):
            raise ResumeEvidenceError("original scan provenance or coverage mismatch")
        return manifest

    def consumer(self, checkpoint: Checkpoint) -> None:
        """Correlate an attempted consumer's immutable original individual artifact.

        The state machine preserves the same exact generation across remote
        retries. A partial source observation is not a delivery admission;
        recorded consumer success requires the governed successful scan.
        """
        key, event = checkpoint.key, checkpoint.current
        if event["state"] in ("pending", "skipped"):
            return
        evidence = event["generation"]
        generation = GenerationIdentity(key.deployment_id, evidence["run_id"], key.project_id,
                                        key.scanner_instance_id, evidence["generation_id"])
        self.header(generation.run_id)
        _, reservation = self.reservation(generation)
        scan_key = CheckpointKey(**reservation["key"])
        scan = self.checkpoint(scan_key)
        terminal = [row for row in scan.document()["history"]
                    if row["attempt_id"] == reservation["attempt_id"]
                    and row["state"] in ("success", "failed")]
        if len(terminal) != 1:
            raise ResumeEvidenceError("original published scan attempt unavailable")
        source = terminal[0]
        manifest = self.scan(scan, source)
        if manifest is None or manifest.sha256 != evidence["manifest_sha256"]:
            raise ResumeEvidenceError("consumer original manifest mismatch")
        if event["state"] == "success" and source["state"] != "success":
            raise ResumeEvidenceError("consumer success lacks confirmed scan")
        rows = source["scan_evidence"]["analyzers"]
        match = [row for row in rows if row["analyzer_id"] == key.analyzer_id
                 and row["status"] == "complete" and row["artifact"] is not None]
        if len(match) != 1 or match[0]["artifact"] != {
                "path": evidence["artifact_path"], "sha256": evidence["artifact_sha256"]}:
            raise ResumeEvidenceError("consumer original analyzer artifact mismatch")

    def recheck(self) -> None:
        """Reobserve selected record identities, reservations and current read guards.

        Stable external writer/retention exclusion across lock gaps remains
        mandatory. No lock is acquired while holding another scope here.
        """
        for header in self.headers.values():
            if (not self.run_guard(header) or self.runs.load(
                    header.run_id, expected_sha256=header.sha256, known_credentials=self.known) != header):
                raise ResumeEvidenceError("original header changed")
        for key, checkpoint in self.checkpoints.items():
            if self.store.load(key, known_credentials=self.known) != checkpoint:
                raise ResumeEvidenceError("original checkpoint changed")
        for (run_id, attempt), inventory in self.inventories.items():
            if self.inventory_store.load(
                    self.headers[run_id], attempt, authorize=self.inventory_guard,
                    expected_sha256=inventory.sha256, known_credentials=self.known) != inventory:
                raise ResumeEvidenceError("original inventory changed")
        for run_id, attempt in self.absent_inventories:
            try:
                self.inventory_store.load(self.headers[run_id], attempt,
                                          authorize=self.inventory_guard, known_credentials=self.known)
            except InventoryAbsent:
                continue
            raise ResumeEvidenceError("recorded no-effect inventory appeared")
        for generation, reservation in self.reservations.items():
            if (not self.generation_guard(self.headers[generation.run_id], generation)
                    or lookup_scan_reservation(self.identity, generation) != reservation):
                raise ResumeEvidenceError("original generation reservation changed")
        for generation in self.absent_generations:
            header = self.headers[generation.run_id]
            with GenerationPublisher(self.identity).lock(generation):
                if generation.generation_id in list_generations(
                        self.identity, generation.project_id, generation.run_id,
                        quiescent=lambda: self.generation_guard(header, generation)):
                    raise ResumeEvidenceError("recorded no-effect generation appeared")
        if not self.protected():
            raise ResumeEvidenceError("original evidence protection unavailable")


def verify_resume_evidence(
    identity: StorageIdentity, run_id: str, *, header_sha256: str,
    expected_keys: tuple[CheckpointKey, ...], historical_headers: dict[str, str],
    inventory_attempt_id: str | None, authorize_run: Callable[[RunHeader], bool],
    authorize_inventory: Callable[[RunHeader, str], bool],
    authorize_generation: Callable[[RunHeader, GenerationIdentity], bool],
    integrity_verified: Callable[[], bool], quiescent: Callable[[], bool],
    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
    known_credentials: tuple[str, ...] = (),
) -> ResumeEvidence:
    """Verify selected original retained evidence without execution or recovery.

    Historical headers are independently retained exact digests for other
    explicitly referenced runs. For a run without discovery, require the
    exact original discovery attempt and match its pinned inventory digest.
    A run selecting discovery uses its managed current checkpoint, never a
    latest filename or an earlier successful attempt in place of unresolved
    current work. Historical published evidence remains available separately.

    This function does not check current plugin installation, lifecycle,
    scoped credentials, remote effects, freshness, or operation admission.
    The caller supplies independent whole-run and exact evidence read
    authority and protects all selected namespaces and former writers
    throughout the invocation and between lock acquisitions. The observed
    checkpoint set is not a complete independently expected work plan.

    :param identity: Independently observed protected storage.
    :param run_id: Explicit original run UUID.
    :param header_sha256: Independently retained exact original header digest.
    :param expected_keys: Minimum independently expected checkpoint identities.
    :param historical_headers: Explicit other run UUID to original digest mapping.
    :param inventory_attempt_id: Required exact pinned cross-run discovery attempt, otherwise None.
    :param authorize_run: Independent whole-run inspection authority.
    :param authorize_inventory: Independent exact inventory inspection authority.
    :param authorize_generation: Independent exact generation inspection authority.
    :param integrity_verified: Independent current shared integrity check.
    :param quiescent: Independent writer and retention protection check.
    :param validate_plugin_settings: Trusted original settings validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Immutable observed original evidence and complete current checkpoint histories.
    :raises ResumeEvidenceError: Unavailable, contradictory, unsafe or unauthorized evidence.
    """
    try:
        _uuid(run_id)
        _digest(header_sha256)
        if (type(historical_headers) is not dict or len(historical_headers) >= MAX_REFERENCES
                or run_id in historical_headers or type(expected_keys) is not tuple):
            raise ResumeEvidenceError("invalid original evidence selection")
        selections = dict(historical_headers)
        for selected_run, digest in selections.items():
            _uuid(selected_run)
            _digest(digest)
        selections[run_id] = header_sha256
        observation = _Observation(
            identity, selections, authorize_run=authorize_run, authorize_inventory=authorize_inventory,
            authorize_generation=authorize_generation, integrity_verified=integrity_verified,
            quiescent=quiescent, validate_plugin_settings=validate_plugin_settings,
            known_credentials=known_credentials)
        header = observation.header(run_id)
        document = header.document()
        if "discovery" in document["phases"]:
            if inventory_attempt_id is not None:
                raise ResumeEvidenceError("current managed discovery selection required")
            discovery_key = CheckpointKey(header.deployment_id, run_id, "discovery", "phase")
            if discovery_key not in expected_keys:
                expected_keys = (*expected_keys, discovery_key)
        records = observation.store.inventory(
            run_id, header_sha256=header_sha256, expected_keys=expected_keys,
            authorize=observation.run_guard, integrity_verified=integrity_verified,
            quiescent=quiescent, known_credentials=known_credentials)
        for checkpoint in records:
            observation.remember(checkpoint)
        if "discovery" in document["phases"]:
            selected = observation.discovery(header)
        else:
            _uuid(inventory_attempt_id)
            pin = document["inventory"]
            original = observation.header(pin["run_id"])
            selected = observation.discovery(original, pinned_attempt=inventory_attempt_id,
                                             pinned_digest=pin["sha256"])
        for checkpoint in records:
            if checkpoint.key.scan:
                for event in checkpoint.document()["history"]:
                    observation.scan(checkpoint, event)
            elif checkpoint.key.remote:
                observation.consumer(checkpoint)
        observation.recheck()
        if observation.store.inventory(
                run_id, header_sha256=header_sha256, expected_keys=expected_keys,
                authorize=observation.run_guard, integrity_verified=integrity_verified,
                quiescent=quiescent, known_credentials=known_credentials) != records:
            raise ResumeEvidenceError("original checkpoint namespace changed")
        return ResumeEvidence(header, records, selected, tuple(observation.inventories.values()),
                              tuple(observation.manifests.values()))
    except Exception:
        raise ResumeEvidenceError("original resume evidence unavailable or inconsistent") from None
