# ADR-144: Select Exact Checkpoint-Based Retry Work

Date: 2026-12-05

## Status

Accepted

## Context

Task #190 establishes the pure selection prerequisite to independent
consumer execution and import-only retry. ADR-141 through ADR-143
verify original records and explicit recovery, but observed files alone
cannot identify all required work or authorize a retry.

## Decision

Provide plan_retry for one explicit deployment, original run, header
digest and phase. Require independently established complete expected
ordered units with exact checkpoint identities, required flags, current
eligibility, independence and freshness observations. Caller selects
named consumer scope before planning. Match only independently verified
observed checkpoint records to these units. Reject duplicate, unexpected,
cross-scope or invalid records; reparse canonical bytes and compare
exact identities. Bound each input collection at 10,000 entries and
aggregate checkpoint/manifest record bytes at 256 MiB.

Return every expected unit in original order with its exact observed
checkpoint (or explicit absence), fixed disposition and reason. Missing
checkpoint is blocked, not fabricated pending work. Unverified expected
coverage or shared integrity blocks selection. Confirmed success is
excluded from execution, as is a recorded optional skip with a currently
verified expected exclusion. A required skip cannot erase an obligation.
Running and indeterminate work require explicit recovery. Select pending
and known failed/reconciled units only with current exact eligibility,
independence and freshness. Failed managed scans retain earlier evidence;
the executor must allocate a fresh generation for a new attempt.
No new ID, intent, checkpoint, grant, or execution occurs in the planner.

For consumers, pin original generation scope, independently retained
source header and checkpoint digests, manifest digest and exact individual
artifact path/digest. Attempted consumer history must match that reference.
Select only when an independently verified original source checkpoint
and manifest corroborate the exact current successful managed scan,
normalized coverage and complete individual analyzer artifact. This
preserves existing ADR-094 ordinary admission prerequisites. A failed
or partial source is not made eligible by this planner. Current stream
freshness, reservation, original native association, semantic recovery
and actual protected report verification remain independently governed
and must be rechecked at execution. Consumer retry uses unchanged
generation and retains original native binding evidence. No finding
counts, latest pointers, or inferred remediation determine selection.

The planner is pure and does not read storage, consult credentials,
invoke callbacks, scanners, consumers or remote systems. Supplied
observations are not unforgeable authorization grants. Result is a
selection, not run success, execution authority, or an atomic
multi-record snapshot. The executor must recheck exact record digests
and all applicable current guards; missing work requires separate
governed initialization or investigation, not silent creation.

## Considered Alternatives

- Infer expected work from existing checkpoints: rejected because missing
  records would disappear from required coverage.
- Retry all failed projects or scans: rejected because analyzer streams
  and confirmed imports are independently scoped.
- Treat running or indeterminate as retryable: rejected because original
  effects might already have occurred.
- Use ordinary delivery admission in the planner: rejected because it
  mutates ordering state and conflates selection and execution.
- Allocate new generation references during planning: rejected because
  consumption must retain the original immutable artifact and scan
  allocation is separately governed.

## Consequences

The 73-of-100 and independent analyzer selection scenarios can be
demonstrated without scanner or consumer invocation. Actual import-only
execution verification remains #191, with consumer composition in #188.
Strictly missing or stale original source evidence blocks delivery;
operator investigation may be required. The planner does not guarantee
current authority, provider compatibility or actual remote effects.

## Compatibility and Migration

No persisted schema or existing transition/ordering change. No CLI
or remote operation is introduced.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-141](ADR-141-establish-bounded-run-checkpoint-inventory.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
