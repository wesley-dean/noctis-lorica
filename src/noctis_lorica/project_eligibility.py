"""Guard consequential project work against current lifecycle and policy.

ADR-074 composes a fresh coordinated registry read with current effective
configuration, independently current source evidence and operation-specific
authorization. No registry changes, remote actions or checkpoint writes
are performed by the guard itself. A successful check is not a durable grant.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar

from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import ProjectRecord, SourceBinding, _identifier, _uuid
from noctis_lorica.registry_mutation import RegistryWriter
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.source_reconciliation import SourceObservation

_T = TypeVar("_T")
_KINDS = {
    "checkout": "forge", "scan": "scanner", "provision": "consumer",
    "import": "consumer", "replay": "consumer",
}


class WorkEligibilityError(ApplicationError):
    """Indicate an invalid explicit project work request."""


class EligibilityStatus(StrEnum):
    """Distinguish admitted work, expected exclusions and failed work."""

    ALLOWED = "allowed"
    EXCLUDED = "excluded"
    DENIED = "denied"


@dataclass(frozen=True, slots=True, repr=False)
class ProjectWork:
    """Identify one planned consequential attempt, not a grant.

    Required means the operation is outstanding required work, not an
    optional candidate being considered for inclusion. The source binding
    comes from the intended run or generation; a migration cannot silently
    substitute the current source. The independent authorizer must bind
    the complete attempt, including any generation and consumer stream.
    """

    deployment_id: str
    project_id: str
    source: SourceBinding
    operation: str
    instance_id: str
    request_id: str
    required: bool

    def __post_init__(self) -> None:
        """Reject invalid identifiers, operation vocabulary and required flag.

        :raises ApplicationError: Invalid request.
        """
        _identifier(self.deployment_id)
        _uuid(self.project_id)
        _identifier(self.instance_id)
        _identifier(self.request_id)
        if (type(self.source) is not SourceBinding or type(self.operation) is not str
                or self.operation not in _KINDS or type(self.required) is not bool):
            raise WorkEligibilityError("invalid project work request")


@dataclass(frozen=True, slots=True)
class EligibilityDecision:
    """Carry a fixed non-reflecting outcome and reason for this one check."""

    status: EligibilityStatus
    reason: str


def _exclusion(work: ProjectWork, reason: str) -> EligibilityDecision:
    """Classify a policy exclusion relative to the required-work contract.

    :param work: Explicit planned work.
    :param reason: Developer-controlled fixed reason code.
    :returns: Denied for outstanding required work, excluded otherwise.
    """
    return EligibilityDecision(
        EligibilityStatus.DENIED if work.required else EligibilityStatus.EXCLUDED, reason,
    )


def _check(
    record: ProjectRecord | None, work: ProjectWork, *,
    current_configuration: Callable[[ProjectRecord], ForgeConfiguration],
    current_observation: Callable[[ProjectRecord], tuple[OperationContext, SourceObservation]],
    authorize: Callable[[ProjectRecord, ProjectWork, OperationContext, SourceObservation], bool],
) -> EligibilityDecision:
    """Check a current record and trusted collaborators while coordinated.

    Do not treat malformed, missing or unverified evidence as an expected
    exclusion. No collaborator runs for an inactive or mismatched target.
    Callbacks must be local, bounded, current and independently trusted.

    :param record: Current complete registry lookup result.
    :param work: Explicit planned attempt.
    :param current_configuration: Obtain current effective project settings.
    :param current_observation: Supply independently verified current source evidence.
    :param authorize: Independently authorize the exact full attempt.
    :returns: Fixed eligibility outcome.
    """
    if (record is None or record.deployment_id != work.deployment_id
            or record.project_id != work.project_id or record.source != work.source):
        return EligibilityDecision(EligibilityStatus.DENIED, "target_mismatch")
    if record.lifecycle != "active":
        return _exclusion(work, "inactive")
    if record.initialization_state == "pending":
        return EligibilityDecision(EligibilityStatus.DENIED, "project_initialization_pending")
    try:
        configuration = current_configuration(record)
        if type(configuration) is not ForgeConfiguration:
            return EligibilityDecision(EligibilityStatus.DENIED, "configuration_unavailable")
        if not configuration.permits_instance(work.instance_id, kind=_KINDS[work.operation]):
            return _exclusion(work, "instance_disabled_or_unapproved")
        context, observed = current_observation(record)
        if (type(context) is not OperationContext or type(observed) is not SourceObservation
                or context.deployment_id != work.deployment_id
                or observed.source != record.source or observed.metadata != record.metadata
                or (work.operation == "checkout" and context.instance_id != work.instance_id)):
            return EligibilityDecision(EligibilityStatus.DENIED, "observation_mismatch")
        policy = evaluate_repository_scope(
            configuration, context, source=observed.source, metadata=observed.metadata,
            fork=observed.fork, private=observed.private,
        )
        if policy is RepositoryPolicyDecision.INVALID_OBSERVATION:
            return EligibilityDecision(EligibilityStatus.DENIED, "invalid_observation")
        if policy is not RepositoryPolicyDecision.ALLOWED:
            return _exclusion(work, policy.value)
        if authorize(record, work, context, observed) is not True:
            return EligibilityDecision(EligibilityStatus.DENIED, "authorization_denied")
    except Exception:
        return EligibilityDecision(EligibilityStatus.DENIED, "authority_unavailable")
    return EligibilityDecision(EligibilityStatus.ALLOWED, "allowed")


def run_guarded_work(
    writer: RegistryWriter, work: ProjectWork, *,
    current_configuration: Callable[[ProjectRecord], ForgeConfiguration],
    current_observation: Callable[[ProjectRecord], tuple[OperationContext, SourceObservation]],
    authorize: Callable[[ProjectRecord, ProjectWork, OperationContext, SourceObservation], bool],
    execute: Callable[[ProjectRecord, ProjectWork], _T],
) -> tuple[EligibilityDecision, _T | None]:
    """Check current authority immediately before attempting one operation.

    Acquire the existing registry coordination scope and re-read the complete
    registry. Never use the planned record's lifecycle or a prior decision.
    The trusted caller must obtain current source evidence independently,
    and its authorizer must check endpoint/account, actual attempt identity,
    credentials, generation, retention, destination and operation-specific
    restrictions as applicable. Callbacks under the registry lock must not
    make remote calls or take nested registry locks.

    Release coordination normally before calling execute exactly once for
    an allowed decision. A denied/excluded decision never invokes execute.
    Registry integrity, coordination or release failures propagate and
    prevent execution; execution failures also propagate. The operation
    callback must use the exact request and perform any additional last-mile
    checks. There is an unavoidable check-to-use window; this guard does not
    fence in-flight operations, revoke remote grants, undo completed work
    or modify history. Reinvoke for every retry, replay and next operation.

    :param writer: Coordinated current registry port.
    :param work: Exact planned work, including its original source binding.
    :param current_configuration: Trusted current effective project configuration loader.
    :param current_observation: Trusted current source evidence collaborator.
    :param authorize: Independent exact attempt authorizer; only True permits.
    :param execute: Consequential callback invoked only after successful check and release.
    :returns: Decision and operation result, or None result when not admitted.
    :raises ApplicationError: Invalid request or registry/coordination failure.
    :raises Exception: Failure from the admitted operation.
    """
    if type(work) is not ProjectWork:
        raise WorkEligibilityError("invalid project work request")
    with writer.transaction() as transaction:
        record = transaction.snapshot.by_id(work.project_id)
        decision = _check(
            record, work, current_configuration=current_configuration,
            current_observation=current_observation, authorize=authorize,
        )
    if decision.status is not EligibilityStatus.ALLOWED:
        return decision, None
    return decision, execute(record, work)
