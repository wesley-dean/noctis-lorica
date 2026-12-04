"""Classify processing outcomes without performing or authorizing work.

ADR-100 implements the decision boundary of ADR-026. Trusted callers
classify evidence and retain the exact affected identity and dependencies.
This module neither interprets vendor responses nor performs scheduling,
retries, cancellation, persistence, authorization or result validation.
"""

from dataclasses import dataclass
from enum import StrEnum


class WorkScope(StrEnum):
    """Identify the level of work affected within the selected deployment.

    A scope is a category, not an identity or proof of independence.
    The caller retains the exact account, project, analyzer or import
    stream and all work that depends on it. Deployment denotes the whole
    currently selected deployment, not other separately governed ones.
    """

    ACCOUNT = "account"
    PROJECT = "project"
    ANALYZER = "analyzer"
    IMPORT = "import"
    DEPLOYMENT = "deployment"


class ProcessingOutcome(StrEnum):
    """Describe independently classified operational evidence.

    Complete means verified required work, regardless of finding counts.
    Exclusion means independently established policy exclusion or
    inapplicability. Local failures and partial results require evidence
    that the failure is contained; unknown containment is an integrity
    failure. Authorization denial never implies a successful exclusion.
    """

    COMPLETE = "complete"
    EXPECTED_EXCLUSION = "expected_exclusion"
    LOCAL_FAILURE = "local_failure"
    LOCAL_PARTIAL = "local_partial"
    AUTHORIZATION_DENIED = "authorization_denied"
    REGISTRY_FAILURE = "registry_failure"
    STORAGE_FAILURE = "storage_failure"
    COORDINATION_FAILURE = "coordination_failure"
    UNKNOWN_INTEGRITY = "unknown_integrity"


@dataclass(frozen=True, slots=True)
class ContinuationDecision:
    """Carry a fixed operational disposition, with no raw evidence.

    Failure is an operational failure contribution, not a final run
    status. Affected scope is the minimum stop boundary; dependencies
    may extend that boundary. Independent continuation is conditional,
    never permission to execute or adopt an observation.
    """

    outcome: ProcessingOutcome
    affected_scope: WorkScope
    failed: bool
    stop_affected: bool
    independent_eligible: bool

    def permits_independent_work(
        self, *, independent: bool, authorized: bool, integrity_verified: bool,
    ) -> bool:
        """Evaluate the necessary conditions for further independent work.

        The trusted caller establishes dependency independence, current
        operation-specific authorization and relevant integrity separately.
        Truthy substitutes and unknown evidence do not satisfy the policy.
        This decision cannot replace last-mile checks or fence in-flight work.

        :param independent: Candidate has no dependency on stopped work.
        :param authorized: Current exact candidate operation is authorized.
        :param integrity_verified: Required shared and local boundaries are sound.
        :returns: True only when continuation is eligible and all conditions hold.
        """
        return (self.independent_eligible and independent is True
                and authorized is True and integrity_verified is True)


def decide_continuation(
    outcome: ProcessingOutcome, scope: WorkScope, *, required: bool,
) -> ContinuationDecision:
    """Determine the stop boundary and operational failure contribution.

    Required identifies already outstanding required work, after legitimate
    applicability and policy selection. An exclusion of such work cannot
    erase that obligation. Unexpected denial or incomplete admitted work
    fails even if the original candidate was optional. Shared integrity
    failures and unknown classifications stop the selected deployment,
    regardless of the supplied narrower scope. A deployment-level failure
    cannot be classified as a contained local failure.

    No exception text, raw plugin payload, finding count or retry hint is
    consulted. Invalid runtime classifications fail closed without echoing
    the input. A decision applies to the supplied event, not earlier
    failures; callers must preserve failure history and aggregate outcomes.

    :param outcome: Independently established operational classification.
    :param scope: Trusted category of affected work.
    :param required: Whether the work is an outstanding required obligation.
    :returns: Fixed scope, failure and conditional continuation disposition.
    """
    if (type(outcome) is not ProcessingOutcome or type(scope) is not WorkScope
            or type(required) is not bool):
        return ContinuationDecision(
            ProcessingOutcome.UNKNOWN_INTEGRITY, WorkScope.DEPLOYMENT, True, True, False,
        )
    if outcome in (
        ProcessingOutcome.REGISTRY_FAILURE, ProcessingOutcome.STORAGE_FAILURE,
        ProcessingOutcome.COORDINATION_FAILURE, ProcessingOutcome.UNKNOWN_INTEGRITY,
    ):
        return ContinuationDecision(outcome, WorkScope.DEPLOYMENT, True, True, False)
    if outcome is ProcessingOutcome.COMPLETE:
        return ContinuationDecision(outcome, scope, False, False, True)
    if outcome is ProcessingOutcome.EXPECTED_EXCLUSION:
        return ContinuationDecision(
            outcome, scope, required, True, scope is not WorkScope.DEPLOYMENT,
        )
    if outcome in (ProcessingOutcome.LOCAL_FAILURE, ProcessingOutcome.LOCAL_PARTIAL):
        if scope is WorkScope.DEPLOYMENT:
            return ContinuationDecision(
                ProcessingOutcome.UNKNOWN_INTEGRITY, WorkScope.DEPLOYMENT, True, True, False,
            )
    return ContinuationDecision(outcome, scope, True, True, scope is not WorkScope.DEPLOYMENT)
