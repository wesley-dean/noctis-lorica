# Processing continuation policy

[ADR-100](adr/ADR-100-establish-pure-processing-continuation-policy.md)
implements the pure decision boundary of ADR-026. It classifies
trusted operational evidence, without executing or authorizing work.

| Outcome | Affected scope | Failure contribution | Independent eligibility |
| --- | --- | --- | --- |
| Complete | Supplied | No | Yes |
| Expected exclusion | Supplied | Only if outstanding required work | Outside excluded scope |
| Contained failure or partial | Account, project, analyzer or import | Yes | Outside affected dependencies |
| Authorization denied | Supplied | Yes | Outside denied scope |
| Registry, storage or coordination failure | Deployment | Yes | No |
| Unknown integrity or malformed classification | Deployment | Yes | No |

A deployment-wide exclusion or denial stops that deployment. A
supposedly local failure at deployment scope is unknown integrity.
Unexpected denial or incomplete admitted work fails even for an
originally optional candidate. Legitimate applicability and policy
selection precede establishment of an outstanding required obligation.

~~~python
from noctis_lorica.continuation import (
    ProcessingOutcome, WorkScope, decide_continuation,
)

decision = decide_continuation(
    ProcessingOutcome.LOCAL_FAILURE, WorkScope.ANALYZER, required=True,
)
eligible = decision.permits_independent_work(
    independent=True, authorized=True, integrity_verified=True,
)
~~~

The illustrative true inputs must come from independent trusted
checks in actual composition. Retain the exact affected identity and
dependencies in the caller. A different scope category or name alone
does not establish independence. Require current operation-specific
authority and intact required boundaries before any new work.
Unknown containment, including uncertain writer inactivity, must not
be classified as a localized failure.

The policy neither interprets plugin responses nor validates partial
observations. Preserve failure history and aggregate incomplete work
separately. The predicate does not grant authorization, cancel work
already in flight, retry operations, publish evidence, or establish
final run status. Synthetic tests exercise the policy only; integrated
phase orchestration, shared-storage POC D and Jenkins notification
remain separate.
