"""Select exact checkpoint-based retry work without I/O or execution.

ADR-144 requires independently established original expected coverage,
verified records and current eligibility/freshness observations. A
selection is not a grant, reservation, or permission to execute.
"""

from dataclasses import dataclass
from enum import StrEnum

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey, parse_checkpoint
from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _digest, _path
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.scan_evidence import published_evidence
from noctis_lorica.scan_manifest import GenerationIdentity, ScanManifest, parse_manifest

MAX_UNITS = 10_000
MAX_RECORD_BYTES = 256 * 1024 * 1024


class RetryPlanError(ApplicationError):
    """Indicate malformed, contradictory or excessive retry-plan input."""


class RetryDisposition(StrEnum):
    """Distinguish selected work, terminal exclusions and blocked obligations."""

    PENDING = "pending"
    RETRY = "retry"
    COMPLETE = "complete"
    EXCLUDED = "excluded"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True, repr=False)
class ArtifactReference:
    """Pin the original successful scan and individual immutable artifact."""

    generation: GenerationIdentity
    source_header_sha256: str
    source_checkpoint_sha256: str
    manifest_sha256: str
    artifact_path: str
    artifact_sha256: str

    def event(self) -> dict:
        """Return detached generation metadata for exact consumer correlation."""
        return {"run_id": self.generation.run_id, "generation_id": self.generation.generation_id,
                "manifest_sha256": self.manifest_sha256, "artifact_path": self.artifact_path,
                "artifact_sha256": self.artifact_sha256}


@dataclass(frozen=True, slots=True, repr=False)
class SourceEvidence:
    """Carry independently verified original source checkpoint and manifest.

    Caller verifies actual protected storage, reservation and original
    report tree before supplying these records. Pure parsing cannot
    establish those conditions.
    """

    checkpoint: Checkpoint
    manifest: ScanManifest


@dataclass(frozen=True, slots=True, repr=False)
class RetryUnit:
    """Declare one independently planned obligation and current observations.

    Eligibility is independently established for this exact original unit.
    Independent and fresh apply to the candidate, not just its project.
    Freshness includes destination ordering for consumer work.
    """

    key: CheckpointKey
    required: bool
    eligibility: EligibilityStatus
    independent: bool
    fresh: bool
    artifact: ArtifactReference | None = None


@dataclass(frozen=True, slots=True, repr=False)
class RetryDecision:
    """Retain one original obligation, observed checkpoint and fixed reason."""

    unit: RetryUnit
    checkpoint: Checkpoint | None
    disposition: RetryDisposition
    reason: str


@dataclass(frozen=True, slots=True, repr=False)
class RetryPlan:
    """Retain every expected unit in original order; selection is not success."""

    decisions: tuple[RetryDecision, ...]
    verified: bool

    @property
    def selected(self) -> tuple[RetryDecision, ...]:
        """Return only pending or explicitly retryable units."""
        return tuple(row for row in self.decisions if row.disposition in (
            RetryDisposition.PENDING, RetryDisposition.RETRY))

    @property
    def blocked(self) -> tuple[RetryDecision, ...]:
        """Return blocked units, including missing and unresolved obligations."""
        return tuple(row for row in self.decisions if row.disposition is RetryDisposition.BLOCKED)


def _artifact_scope(unit: RetryUnit) -> None:
    """Validate exact independently selected source scope and reference shape."""
    ref, key = unit.artifact, unit.key
    if not key.remote:
        if ref is not None:
            raise RetryPlanError("unexpected consumer artifact reference")
        return
    if ref is None:
        return
    if (type(ref) is not ArtifactReference or type(ref.generation) is not GenerationIdentity
            or (ref.generation.deployment_id, ref.generation.project_id, ref.generation.scanner_instance_id)
            != (key.deployment_id, key.project_id, key.scanner_instance_id)):
        raise RetryPlanError("original consumer artifact scope mismatch")
    for digest in (ref.source_header_sha256, ref.source_checkpoint_sha256,
                   ref.manifest_sha256, ref.artifact_sha256):
        _digest(digest)
    _path(ref.artifact_path, absolute=False)


def _source_matches(unit: RetryUnit, sources: dict) -> bool:
    """Require exact confirmed original source and complete individual artifact.

    This mirrors the successful-source prerequisite of ordinary stream
    admission without invoking or bypassing admission. Partial/failed
    source evidence remains observable but cannot authorize delivery.
    """
    ref = unit.artifact
    if ref is None or ref.generation not in sources:
        return False
    source = sources[ref.generation]
    checkpoint, manifest = source.checkpoint, source.manifest
    key = checkpoint.key
    event = checkpoint.current
    if (not key.scan or checkpoint.schema_version != 2 or checkpoint.state != "success"
            or (key.deployment_id, key.run_id, key.project_id, key.instance_id)
            != (ref.generation.deployment_id, ref.generation.run_id,
                ref.generation.project_id, ref.generation.scanner_instance_id)
            or checkpoint.header_sha256 != ref.source_header_sha256
            or checkpoint.sha256 != ref.source_checkpoint_sha256
            or manifest.sha256 != ref.manifest_sha256
            or event["generation"]["generation_id"] != ref.generation.generation_id
            or event["generation"]["manifest_sha256"] != ref.manifest_sha256
            or event["scan_evidence"] != published_evidence(manifest)):
        return False
    return any(row["analyzer_id"] == unit.key.analyzer_id and row["status"] == "complete"
               and row["artifact"] == {"path": ref.artifact_path, "sha256": ref.artifact_sha256}
               for row in event["scan_evidence"]["analyzers"])


def _decide(unit: RetryUnit, checkpoint: Checkpoint | None, sources: dict,
            *, verified: bool, integrity_verified: bool) -> RetryDecision:
    """Classify one expected unit without mutating history or creating intent."""
    def result(disposition, reason):
        return RetryDecision(unit, checkpoint, disposition, reason)

    if not verified or not integrity_verified:
        return result(RetryDisposition.BLOCKED, "plan_or_integrity_unverified")
    if checkpoint is None:
        return result(RetryDisposition.BLOCKED, "checkpoint_missing")
    state, event = checkpoint.state, checkpoint.current
    if unit.key.remote and state not in ("pending", "skipped"):
        if unit.artifact is None or event["generation"] != unit.artifact.event():
            return result(RetryDisposition.BLOCKED, "original_artifact_mismatch")
    if state == "success":
        return result(RetryDisposition.COMPLETE, "confirmed_success")
    if state == "skipped":
        if not unit.required and unit.eligibility is EligibilityStatus.EXCLUDED:
            return result(RetryDisposition.EXCLUDED, "expected_exclusion")
        return result(RetryDisposition.BLOCKED, "skip_not_currently_expected")
    if state in ("running", "indeterminate"):
        return result(RetryDisposition.BLOCKED, "reconciliation_required")
    if unit.eligibility is not EligibilityStatus.ALLOWED:
        return result(RetryDisposition.BLOCKED, "current_eligibility_denied")
    if not unit.independent or not unit.fresh:
        return result(RetryDisposition.BLOCKED, "independence_or_freshness_unverified")
    if unit.key.remote and not _source_matches(unit, sources):
        return result(RetryDisposition.BLOCKED, "confirmed_original_source_unavailable")
    if state == "pending":
        return result(RetryDisposition.PENDING, "pending")
    if state == "failed" and event["reason"] in (
            "definite_failure", "reconciled_no_effect", "reconciled_failure", "abandoned_local"):
        return result(RetryDisposition.RETRY, "known_failed")
    return result(RetryDisposition.BLOCKED, "unsupported_retry_state")


def plan_retry(
    *, deployment_id: str, run_id: str, phase: str, header_sha256: str,
    expected: tuple[RetryUnit, ...], checkpoints: tuple[Checkpoint, ...],
    sources: tuple[SourceEvidence, ...] = (), plan_verified: bool,
    integrity_verified: bool, known_credentials: tuple[str, ...] = (),
) -> RetryPlan:
    """Select pending and known-failed exact units for one explicit phase.

    Expected work is an independent complete selected plan, never inferred
    from observed files. Caller selects applicable phase and named consumer
    scope before calling; supplied checkpoints must correspond to expected
    units. Missing checkpoints are blocked, not fabricated pending state.
    No records, IDs, grants or attempts are created. For scan retries the
    executor must allocate a fresh generation; consumer retries preserve
    exact original artifact and native binding evidence from the checkpoint.

    :param deployment_id: Independently selected original deployment.
    :param run_id: Explicit original run UUID.
    :param phase: Selected discovery, scan or consume phase.
    :param header_sha256: Independently retained original header digest.
    :param expected: Complete ordered expected obligations with current observations.
    :param checkpoints: Independently verified observed selected-phase records.
    :param sources: Independently verified exact original scan and manifest records.
    :param plan_verified: Independent verification of complete expected coverage.
    :param integrity_verified: Independent current protection/integrity observation.
    :param known_credentials: Already-known disclosure guard values.
    :returns: Ordered dispositions with exact record references.
    :raises RetryPlanError: Invalid, unexpected, contradictory or excessive input.
    """
    try:
        CheckpointKey(deployment_id, run_id, phase, "phase")
        _digest(header_sha256)
        if (type(expected) is not tuple or type(checkpoints) is not tuple or type(sources) is not tuple
                or max(len(expected), len(checkpoints), len(sources)) > MAX_UNITS
                or type(plan_verified) is not bool or type(integrity_verified) is not bool):
            raise RetryPlanError("invalid retry selection")
        planned = {}
        for unit in expected:
            if (type(unit) is not RetryUnit or type(unit.key) is not CheckpointKey
                    or (unit.key.deployment_id, unit.key.run_id, unit.key.phase)
                    != (deployment_id, run_id, phase) or unit.key in planned
                    or type(unit.required) is not bool or type(unit.eligibility) is not EligibilityStatus
                    or type(unit.independent) is not bool or type(unit.fresh) is not bool):
                raise RetryPlanError("invalid or duplicate expected unit")
            _artifact_scope(unit)
            planned[unit.key] = unit
        observed, original_sources = {}, {}
        size = 0
        for checkpoint in checkpoints:
            if (type(checkpoint) is not Checkpoint or checkpoint.key not in planned
                    or checkpoint.key in observed or checkpoint.header_sha256 != header_sha256):
                raise RetryPlanError("unexpected or duplicate checkpoint")
            size += len(checkpoint.record)
            if size > MAX_RECORD_BYTES or parse_checkpoint(
                    checkpoint.record, known_credentials=known_credentials) != checkpoint:
                raise RetryPlanError("invalid or excessive checkpoint evidence")
            observed[checkpoint.key] = checkpoint
        for source in sources:
            if (type(source) is not SourceEvidence or type(source.checkpoint) is not Checkpoint
                    or type(source.manifest) is not ScanManifest
                    or source.manifest.identity.deployment_id != deployment_id
                    or source.manifest.identity in original_sources):
                raise RetryPlanError("invalid or duplicate original source")
            size += len(source.checkpoint.record) + len(source.manifest.record)
            if (size > MAX_RECORD_BYTES
                    or parse_checkpoint(source.checkpoint.record, known_credentials=known_credentials)
                    != source.checkpoint
                    or parse_manifest(source.manifest.record, known_credentials=known_credentials)
                    != source.manifest):
                raise RetryPlanError("invalid or excessive original source evidence")
            original_sources[source.manifest.identity] = source
        return RetryPlan(tuple(_decide(unit, observed.get(unit.key), original_sources,
                                      verified=plan_verified, integrity_verified=integrity_verified)
                               for unit in expected), plan_verified and integrity_verified)
    except (ApplicationError, TypeError, ValueError, AttributeError, KeyError, OverflowError):
        raise RetryPlanError("retry plan invalid or inconsistent") from None
