# ADR-100: Establish Pure Processing Continuation Policy

Date: 2026-12-04

## Status

Accepted

## Context

Task #194 implements the outcome decision required by ADR-026 before
integrated phase orchestration. ADR-043 and ADR-049 distinguish validated
plugin results from failed execution, ADR-074 distinguishes current
eligibility outcomes, and ADR-099 stops admission when worker quiescence
cannot be established. These boundaries do not independently determine
whether other work remains safe. ADR-031 requires current authority and
deployment isolation, and ADR-032 and ADR-033 separate observation
coverage, operational completion and security posture.

## Decision Drivers

- Preserve independently safe and authorized work after contained failures.
- Report incomplete required work truthfully and distinguish exclusions.
- Stop work when shared integrity or failure containment is uncertain.
- Avoid vendor-specific interpretation, retries and premature orchestration.

## Decision

Add a pure application-owned continuation policy. Trusted composition
supplies a closed operational outcome and the affected scope category:
account, project, analyzer, import or deployment. The scope describes
the minimum stop boundary in the explicitly selected deployment.
The caller retains the exact affected identity and dependency graph;
the category alone is not a dependency identifier. Never infer
independence from differing project or account names.

Distinguish complete, expected exclusion, localized failure, localized
partial completion, current authorization denial, registry failure,
storage failure, coordination failure and unknown integrity. Complete
requires validated completion of the applicable operation; findings
severity and quantity do not enter the decision. An expected exclusion
requires independently established policy or inapplicability. Required
identifies an outstanding obligation after such selection; an exclusion
of outstanding required work fails rather than erasing that obligation.
Unexpected denial or incomplete admitted work fails even if the original
candidate was optional. An authorization denial is not an exclusion.

Return the normalized outcome, affected scope, operational failure
contribution, affected-work stop flag and conditional independent-work
eligibility. Contained account, project, analyzer and import failures
stop affected work, including dependent operations, but permit
consideration of independent work. Partial results are not automatically
accepted; the caller independently validates each usable observation.
Authorization denial stops the affected scope, including the whole
deployment when authority is deployment-wide. An expected exclusion
stops excluded work but need not fail processing when no required
obligation was outstanding.

Escalate shared registry corruption, wrong or unavailable shared
storage, failed required coordination and unknown integrity or
containment to a deployment-wide stop. A nominally localized failure
with deployment scope and malformed runtime classification likewise
fail closed. This conservative initial policy does not attempt
subdeployment recovery of shared infrastructure or imply a stop
across independently isolated deployments. Do not admit new work in
the affected deployment until separately authorized recovery establishes
integrity. In-flight work is not cancelled or fenced by this policy.

Independent eligibility is conditional: the caller must independently
establish that the candidate has no dependency on stopped work, has
current exact authorization, and has verified required integrity.
All three must be literally true. This remains a policy predicate,
not an authorization grant or proof of isolation. Subsequent decisions
do not erase previous failures; aggregation, notifications, checkpoints
and retry orchestration remain separately governed.

No exception message, plugin payload, raw evidence, finding count or
vendor-specific error vocabulary enters the policy. A broad exception,
timeout, retryable flag or returned worker result does not by itself
establish containment, quiescence or observation completeness.

## Considered Alternatives

- Stop the entire portfolio on every error: rejected because safe
  independent observations and delivery would be unnecessarily lost.
- Continue after every recoverable or retryable diagnostic: rejected
  because retryability does not prove authorization or shared integrity.
- Treat expected exclusions and revocations identically: rejected because
  current required-work denial must remain visible.
- Model every concrete dependency here: rejected because the pure
  classification cannot establish actual operation identity, dependency
  or storage isolation, and integrated orchestration is separate.

## Consequences

The same fixed policy can be applied across discovery, scanning,
preservation and consumption. Conservative shared-failure escalation
can stop work that a future qualified narrower recovery policy could
safely isolate. Composition must preserve exact scope identity and
dependencies, establish containment, validate usable observations,
and retain failure history before allowing further work. Synthetic
matrix tests cover the decision contract, not live integration,
cross-host coordination, or Jenkins notification.

## Compatibility and Migration

No plugin, registry, checkpoint or CLI schema changes. Existing
diagnostics and guard results remain unchanged. No new dependency,
migration, external action or operational exit-code vocabulary is
introduced.

## Open Questions and Follow-Ups

- Compose the policy with actual phase dispatch and durable summaries
  when their approved tasks become eligible.
- Validate containment, current authority and shared-storage behavior
  through the separately authorized POCs.
- Verify final Jenkins FAILURE and notification for incomplete required
  runs without discarding trustworthy independently delivered results.

## Related Decisions

- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-049](ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-099](ADR-099-establish-bounded-local-scan-worker-admission.md)
