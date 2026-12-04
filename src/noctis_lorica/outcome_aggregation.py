"""Aggregate explicitly expected work and validated current outcome histories.

ADR-101 separates current operational completion from original attempts and
security posture. This module never discovers expected work, validates remote
effects, reconciles attempts, or writes durable state.
"""

from dataclasses import dataclass
from enum import StrEnum

from noctis_lorica.continuation import ProcessingOutcome, WorkScope, decide_continuation
from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _token
from noctis_lorica.scan_manifest import _uuid


class AggregationError(ApplicationError):
    """Indicate invalid or inconsistent aggregation evidence."""


class UnresolvedOutcome(StrEnum):
    """Represent work without a validated terminal operational observation."""

    PENDING = "pending"
    RUNNING = "running"
    INDETERMINATE = "indeterminate"


class OperationalStatus(StrEnum):
    """Represent current operational completion, independent of finding counts."""

    SUCCESS = "success"
    FAILURE = "failure"


@dataclass(frozen=True, slots=True, repr=False)
class WorkKey:
    """Identify one expected unit within an exact deployment, run and phase.

    The trusted composer assigns a stable opaque unit token to the exact
    phase/account/project/analyzer/destination obligation as applicable.
    It retains that mapping and verifies provenance; the token is neither
    a grant nor an inferred identity from untrusted results.
    """

    deployment_id: str
    run_id: str
    phase: str
    unit_id: str

    def __post_init__(self) -> None:
        """Reject invalid scope identifiers without reflecting their values."""
        try:
            _token(self.deployment_id)
            _uuid(self.run_id)
            _token(self.unit_id)
            if type(self.phase) is not str or self.phase not in ("discovery", "scan", "consume"):
                raise AggregationError("invalid aggregation phase")
        except (ApplicationError, TypeError, ValueError):
            raise AggregationError("invalid aggregation work identity") from None


@dataclass(frozen=True, slots=True)
class ExpectedWork:
    """Describe a planned unit and whether a required obligation is outstanding."""

    key: WorkKey
    scope: WorkScope
    required: bool


@dataclass(frozen=True, slots=True)
class WorkHistory:
    """Preserve an ordered projection of trusted outcome events for one unit.

    The caller validates provenance, transition legality, attempt identity and
    reconciliation before supplying this history. Array order, not timestamps,
    identifies the current event. This is not a replacement for checkpoints.
    """

    key: WorkKey
    outcomes: tuple[ProcessingOutcome | UnresolvedOutcome, ...]


@dataclass(frozen=True, slots=True)
class UnitResult:
    """Retain expectation, observed history or explicit absence, and failure."""

    expected: ExpectedWork
    history: WorkHistory | None
    failed: bool


@dataclass(frozen=True, slots=True)
class AggregationResult:
    """Return current status and ordered unit results without erasing history.

    Plan verification is separate from observed completion. A successful
    recovery can satisfy current required work but does not rewrite earlier
    attempts or the original invocation's recorded failure.
    """

    status: OperationalStatus
    plan_verified: bool
    units: tuple[UnitResult, ...]


def aggregate_outcomes(
    *, deployment_id: str, run_id: str, expected: tuple[ExpectedWork, ...],
    histories: tuple[WorkHistory, ...], plan_verified: bool,
) -> AggregationResult:
    """Match the complete expected plan to exact independently validated histories.

    Require literal true for independently established expected coverage,
    including a legitimately empty plan. Unknown coverage fails even when
    every supplied unit completed. Missing required units fail; missing
    optional candidates are retained as absent, not declared successful.
    Recorded incomplete admitted work fails even when originally optional.
    Expected exclusions follow ADR-100 and cannot erase required obligations.

    Keep all projected events in original order. Only independently validated
    recovery may supply a later complete event; this function does not infer
    reconciliation from a new result or accept arbitrary external payloads.
    Duplicate, unexpected, malformed or cross-run evidence raises a fixed
    failure rather than selecting an arbitrary record.

    :param deployment_id: Independently selected deployment identity.
    :param run_id: Independently selected original run UUID.
    :param expected: Complete trusted plan in its original ordering.
    :param histories: Independently validated ordered outcome projections.
    :param plan_verified: Whether expected coverage has been established.
    :returns: Explicit current success or failure and immutable unit history.
    :raises AggregationError: Invalid or inconsistent input evidence.
    """
    try:
        _token(deployment_id)
        _uuid(run_id)
    except (ApplicationError, TypeError, ValueError):
        raise AggregationError("invalid aggregation run identity") from None
    if type(expected) is not tuple or type(histories) is not tuple or type(plan_verified) is not bool:
        raise AggregationError("invalid aggregation input")
    planned = {}
    for item in expected:
        if (type(item) is not ExpectedWork or type(item.key) is not WorkKey
                or type(item.scope) is not WorkScope or type(item.required) is not bool
                or item.key.deployment_id != deployment_id or item.key.run_id != run_id
                or item.key in planned):
            raise AggregationError("invalid or duplicate expected work")
        planned[item.key] = item
    observed = {}
    for history in histories:
        if (type(history) is not WorkHistory or type(history.key) is not WorkKey
                or history.key not in planned or history.key in observed
                or type(history.outcomes) is not tuple or not history.outcomes
                or any(type(event) not in (ProcessingOutcome, UnresolvedOutcome)
                       for event in history.outcomes)):
            raise AggregationError("invalid, duplicate or unexpected outcome history")
        observed[history.key] = history

    results = []
    for item in expected:
        history = observed.get(item.key)
        if history is None:
            failed = item.required
        else:
            current = history.outcomes[-1]
            if type(current) is UnresolvedOutcome:
                failed = True
            else:
                failed = decide_continuation(current, item.scope, required=item.required).failed
        results.append(UnitResult(item, history, failed))
    status = (OperationalStatus.FAILURE if not plan_verified or any(row.failed for row in results)
              else OperationalStatus.SUCCESS)
    return AggregationResult(status, plan_verified, tuple(results))
