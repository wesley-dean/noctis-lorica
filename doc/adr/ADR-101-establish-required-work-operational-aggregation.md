# ADR-101: Establish Required-Work Operational Aggregation

Date: 2026-12-04

## Status

Accepted

## Context

Task #195 implements the aggregation boundary of ADR-026, ADR-032 and
ADR-033 after the pure continuation policy in ADR-100. Required work
can remain incomplete even when independent observations are delivered.
ADR-092 preserves durable attempt history, including indeterminate
remote effects. A successful recovery does not alter the original
invocation's recorded outcome.

## Decision Drivers

- Require explicit expected coverage, rather than counting returned results.
- Keep current operational status separate from security posture and history.
- Distinguish legitimate exclusion from missing or incomplete required work.
- Keep the aggregation pure and independent of persistence and orchestration.

## Decision

Supply an independently established expected plan for one explicit
deployment and original run UUID. Each unit has a phase and stable
opaque unit token identifying the exact obligation under a trusted
caller-owned mapping, including project, account, analyzer and
destination when applicable. The caller must independently establish
that mapping and complete expected coverage; no name-based inference
or implicit cross-run correlation is permitted. The scope category and
required flag follow ADR-100.

Supply at most one validated ordered outcome history per expected
unit. The history is a projection of trusted evidence and preserves
original event status; its final element is the current classification.
Use ADR-100 ProcessingOutcome plus pending, running and indeterminate
for unresolved work. Actual event identity, provenance, valid transitions,
reconciliation and durable history remain the responsibility of the
caller and existing checkpoint contracts. The aggregator must never be
used to accept a later success based solely on an unvalidated report
after an indeterminate mutation.

Match by exact key, reject duplicate, unexpected, cross-run or malformed
evidence with a fixed application failure. Do not select by timestamps,
counts or arbitrary record order. Preserve expected order and the entire
provided history. Absent required work is failure. An absent optional
candidate is reported as absent, not fabricated as completed or excluded.
Any recorded pending, running or indeterminate work fails. Apply ADR-100
to terminal outcomes: expected exclusion contributes failure if it would
erase outstanding required work, and unexpected failures and denials
remain failures even for originally optional candidates.

Return success only when expected coverage is independently verified and
no expected unit contributes failure. Unknown coverage fails even when
every supplied unit is complete. A legitimately empty verified plan is
permitted; an empty unverified plan is failure. The plan verification
flag is a trusted caller assertion and is not proof derived by this
function. Include all relevant shared and phase-level failures in the
plan/evidence; a partial plan must never be represented as verified.

A recovered unit may satisfy the current evaluation after independent
validation and reconciliation, while its previous event statuses remain
in the returned history. The original invocation's failure remains a
historical fact, and current aggregation must not overwrite it. No
finding count, severity, triage status, or UNSTABLE vocabulary is used.
CLI exit translation, run summaries, durable publication, notification
and operational composition remain separate.

## Considered Alternatives

- Aggregate only returned successes and failures: rejected because missing
  required work would be invisible.
- Fail every future evaluation after an earlier failure: rejected because
  independently verified recovery can satisfy current obligations.
  Historical failure evidence is still required.
- Infer completion from finding counts or successful delivery elsewhere:
  rejected because operational coverage and posture are distinct.
- Duplicate the durable checkpoint state machine in the aggregator:
  rejected because actual transition and remote reconciliation evidence
  already have independently governed boundaries.

## Consequences

The pure result distinguishes current success/failure, individual
missing units and retained attempt status. The caller bears the cost
of assembling an exact complete expected plan and validated histories.
No aggregate can prove that an omitted unit was absent from actual
required coverage. Conservative malformed-input rejection prevents
ambiguous evidence from becoming success. Synthetic tests cover the
policy and matching contract, not actual phase or vendor behavior.

## Compatibility and Migration

No changes to existing checkpoint, plugin, deployment or CLI schemas.
No dependency or durable migration. Opaque unit tokens are a source-level
composition contract, not a new on-disk identity format.

## Open Questions and Follow-Ups

- #196 composes structured run and analyzer summaries from trusted evidence.
- #200 verifies executable phase failure semantics; Jenkins must report
  FAILURE for incomplete required work, not UNSTABLE.
- Empirical POCs and integration acceptance remain separate.

## Related Decisions

- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
