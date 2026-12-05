# Checkpoint-based retry selection

[ADR-144](adr/ADR-144-select-exact-checkpoint-based-retry-work.md) defines the pure
plan_retry boundary. Supply one explicit original run, phase and header
digest, independently complete expected RetryUnit declarations, and
verified original checkpoint records. Select a named consumer scope
before calling. Each unit carries independent current eligibility,
independence and freshness observations; consumer units additionally
pin the original successful managed scan and individual immutable
artifact. Supply verified SourceEvidence for consumer selection.

The returned ordered decisions distinguish pending, retry, complete,
excluded and blocked. Only selected contains pending or known-failed
candidates. Missing checkpoint, required skip, revoked authority,
unverified freshness, running or indeterminate history, or missing
original source evidence blocks selection. Confirmed work is never
repeated by the planner. An empty selection is not proof of run success.
No IDs, checkpoints, credentials, remote calls or execution are created.

The caller verifies actual protected report trees, original provenance,
reservations and current ordering independently. Recheck all current
guards and exact checkpoint digests at execution. A new scan attempt
requires a fresh generation; consumer retries retain the original
generation and native binding evidence. Actual import-only retry
execution is a separate task.
