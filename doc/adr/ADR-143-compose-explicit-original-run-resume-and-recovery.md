# ADR-143: Compose Explicit Original Run Resume and Recovery

Date: 2026-12-05

## Status

Accepted

## Context

Task #186 completes the application resume prerequisite and recovery
boundary after ADR-141 and ADR-142 established protected checkpoint
inventory and original evidence verification. Resume must preserve
original inputs, recheck current authority and resolve only explicitly
selected interrupted operations. A valid historical record is not
current authority or a retry decision.

## Decision Drivers

- Preserve exact original run, configuration, evidence and attempt history.
- Refuse changed material inputs, revoked authority and stale selections.
- Resolve current secrets by original reference only for authorized use.
- Compose existing managed and remote recovery rather than reimplement
  semantic completion, native association or freshness.
- Never repeat confirmed work or automatically retry uncertain effects.

## Decision

Provide ResumeRun with an immutable explicit ResumeSelection, trusted
storage observation and independent current read, integrity, ownership,
quiescence and retention collaborators. Load through ADR-142, verify
the current configured plugin registry against the original exact
ADR-050 identity bytes, and compare a fresh validated current resolved
configuration and base directory against original material inputs.
Ignore only deployment enabled and policy in the material comparison:
they remain current authorization bounds, never substituted into the
original snapshot. All other fields, including instance configuration,
enabled declarations, credential reference IDs and execution limits,
must match conservatively. Changed material configuration blocks the
run pending explicit reconciliation or a newly resolved run. Do not
recapture original configuration or plugin identity. Load is read-only
and resolves no credentials.

Recovery selects one explicit checkpoint key, independently retained
current digest and action. Reload and verify original evidence and
matching current installation. Reject missing, stale, successful,
skipped or otherwise ineligible selections before performing recovery.
For project operations require exact original source from verified
generation or independently authorized selected original inventory
candidate, and explicit required ProjectWork matching deployment,
project, instance, operation and original attempt UUID. No current
source substitution is allowed. The existing schema does not bind
every scan to a particular discovery attempt; the caller must
independently establish that association. Use ADR-074 coordinated
current registry and project authorization before action. Recheck
original and current deployment policy, current effective project
policy, lifecycle/source and independent exact operation authority.
Require original and current deployment enabled. Adapter-local
guards reobserve protected registry state without taking a nested
registry lock. All callbacks used under coordination must be bounded
local observations, not external requests or locks. The caller owns
stable protected registry/installation and operation ownership across
check-to-use windows.

Abandon explicitly selected running attempts only after independent
former-owner quiescence. Preserve existing ADR-092 semantics:
managed local and remote interruption becomes indeterminate; legacy
local phase bookkeeping becomes failed. Use project-before-stream
coordination and RemoteOperation.mark_abandoned for remote work.
Use exact local CAS and the existing abandoned event for local work.
No implicit abandonment or inferred no-effect. Reconcile managed
local indeterminate attempts only through finish_scan or
finish_discovery, with explicit published or independently established
no-effect selection. Never derive no-effect from absence alone.
Unresolved staging that prevents ADR-141 observation remains a blocker
requiring separately governed inspection, not automatic cleanup.

For remote indeterminate delivery use a trusted operation-specific
RemoteRecoveryPort that wraps the governed semantic recovery boundary
(e.g. ADR-134 ImportRecovery). Require an independent current exact
grant for the original configured consumer credential reference and
original attempt context. Resolve current value through the existing
credential environment builder after authority checks; recheck
authority and exact durable state after resolution, before invoking
the port once. No secret is stored in resume state, history or
diagnostics. The environment is sensitive and scoped to the call;
the adapter must not retain it. Local recovery and abandonment do not
need external credentials. Pending/failed work is not executed here;
ordinary later execution must resolve current scoped credentials anew.

The remote port owns its existing project-before-stream coordination,
ordering pointer, native identity and independent completion/no-effect
proof. It may return unchanged indeterminate or publish only the
existing reconciled success/no-effect event; no remote mutation, retry
or new admission is permitted. It must invoke independent supplied
guards under the applicable coordination and before publication.
The application re-reads the exact durable checkpoint and checks
unchanged history or one allowed append preserving the attempt.
No generic assessment-to-success transition is provided. Failure
or uncertainty requires explicit inspection, not automatic reentry.
Read-only semantic reconciliation may publish the already-governed
exact native binding locally. No run-allocation lock spans external
I/O, and no distributed transaction, fencing, or provider
qualification is asserted.

## Considered Alternatives

- Resolve new configuration and run the pipeline again: rejected
  because that replaces historical intent and repeats confirmed work.
- Accept current policy as replacement original inputs: rejected
  because it can broaden historical scope or change original evidence.
- Cache credentials in resume state: rejected because current values
  and exact authorization can change.
- Automatically classify and reconcile every running record: rejected
  because ownership, publication and remote effects are independent.
- Directly publish generic remote success: rejected because it would
  bypass native association, semantic confirmation and stream ordering.
- Permit arbitrary changed material configuration: deferred pending
  reviewed reconciliation semantics; conservative rejection is explicit.

## Consequences

The loader and one-operation recovery use case retain original
configuration, plugin identity and exact evidence while enforcing
current scope. Recovery never selects retries or launches scanners.
A blocked operation can remain unresolved; later orchestration owns
independent work selection and failure aggregation. Material drift
in even an unrelated declaration blocks this conservative resume
boundary; a narrower compatibility policy needs review. Trusted
collaborators, shared storage protection, provider evidence and
operation-specific authorization remain independent obligations.
Local synthetic tests do not qualify distributed storage or live
DefectDojo behavior.

## Compatibility and Migration

No persisted schema, CLI, freshness, retry or remote mutation change.
Existing recovery and credential ports remain authoritative. Later
application composition supplies the concrete current policy,
credential and provider recovery collaborators.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-050](ADR-050-establish-run-scoped-plugin-content-identity.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-129](ADR-129-establish-version-three-discovery-checkpoint-evidence.md)
- [ADR-134](ADR-134-establish-explicit-durable-defectdojo-import-recovery.md)
- [ADR-141](ADR-141-establish-bounded-run-checkpoint-inventory.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
