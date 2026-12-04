# ADR-093: Establish Durable Remote Operation Intent

Date: 2026-12-04

## Status

Accepted

## Context

Task #181 composes the durable operation checkpoint from ADR-092 with
the consumer mutation boundary. ADR-087 deliberately distinguishes a
transport-level accepted submission, HTTP rejection and indeterminate
mutation from semantic completion. ADR-023 requires reconciliation
before repeating possible remote effects. POC C has not established
installed DefectDojo behavior, and #183 and #182 respectively own
durable freshness and actual remote reconciliation.

## Decision Drivers

- Never invoke a mutation without verified durable original intent.
- Preserve ambiguity after interruption or insufficient evidence.
- Coordinate the entire attempt using the exact destination stream.
- Require independent current authorization and semantic verification.
- Do not claim remote/local atomicity or exactly-once delivery.

## Decision

Provide a consumer-operation wrapper over the concrete coordinated local
checkpoint store. Use the same independently observed storage identity
for both the store and the ADR-066 destination-stream lock. Hold the
exact consumer instance, project UUID, originating scanner instance
and native analyzer lock from initial checkpoint read through outcome
publication and normal release. Acquire run-allocation only inside
short checkpoint transactions while holding the stream lock; never
hold run-allocation across remote work. No registry lock is acquired
here. Provisioning involving shared project/context objects requires
its own separately governed coordination. All participants must
honor the stream lock and keep protected work within its ownership.
The lock is not fencing and POC D remains necessary.

Require an explicitly created remote pending checkpoint or an explicitly
selected failed checkpoint with retry enabled. Require the exact
previously observed checkpoint digest. Reject success, skipped, running
and indeterminate state, stale revision or missing records. Do not
implicitly create, reconcile or retry. Persist a new running attempt
with a distinct UUID, exact generation/manifest/artifact references and
known native project/context/stream IDs using ADR-092 compare-and-swap.
Only after publication and readback return successfully may the wrapper
invoke a remote mutation.

Require two explicit trusted nonmutating guards over the exact persisted
intent: current authorization (including lifecycle, artifact integrity,
configuration and remote association requirements) and current stream
freshness. Each must return literal true. Denial or guard exception
prevents invocation and is a known local no-effect failure. The wrapper
does not establish these conditions itself; the production freshness
implementation is #183 and current authorization composition remains
separate. Guard callbacks must not initiate mutations. A deployment
must not supply permissive substitutes for missing production guards.

Invoke the trusted mutation collaborator at most once for this attempt
and pass its opaque result to an independent trusted semantic verifier.
No transport status alone establishes completion or no effect. In
particular, ADR-087 AcceptedSubmission and HTTP rejection cannot
automatically become success or definite failure. The verifier returns
a closed assessment of confirmed, no_effect or uncertain, with optional
verified native bindings and operation ID. Confirmed requires validated
operation-specific completion and preserved known binding identity.
No_effect requires independently established absence of relevant
effects. Uncertain, unrecognized or invalid assessment, ordinary
invocation exception or verifier exception becomes indeterminate.
Use the existing checkpoint transition and disclosure validators; invalid
assessment metadata is not persisted and instead yields a fixed
indeterminate event. Raw transport responses and exceptions never
enter checkpoint history. The trusted verifier must not invent evidence
or issue mutations, and the invocation must not silently retry.

Return the actual persisted outcome, including failed or indeterminate,
only after normal stream lock release. The caller must inspect state,
not interpret a return as successful remote completion. A failed or
uncertain intent publication prevents invocation. A failed clock,
outcome publication or lock release after possible remote work reports
an incomplete operation and requires inspection of durable state.
Do not retry or compensate on local failure. Process interruption can
leave running intent even if the remote operation was accepted.
Never infer remote rollback from the absence of local success.

Expose explicit abandonment classification, taking the same stream lock
and exact observed running checkpoint digest. Require a trusted
quiescence verifier to establish former owners cannot continue; lock
acquisition, time or process absence alone does not establish this.
Classify running as indeterminate using ADR-092, without any remote
call. Reject unresolved ambiguity and prevent further mutation through
this checkpoint until independently reconciled. Actual remote lookup
and reconciliation remain #182. No operator override or unrestricted
force is introduced.

## Considered Alternatives

- Mark success on HTTP 2xx or no effect on 4xx: rejected because
  transport evidence alone does not establish remote semantics.
- Write intent only after submission: rejected because interruption
  would erase evidence of possible effects.
- Automatically resume running or indeterminate attempts: rejected
  because remote work might already have committed.
- Hold only a checkpoint lock during submission: rejected because
  other runs can target the same destination stream.
- Implement guessed DefectDojo reconciliation now: rejected pending
  authorized installed-version evidence and the separate task scope.

## Consequences

The wrapper provides a fail-closed boundary for independently validated
consumer mutations. Synthetic tests exercise durable intent, denied
guards, definite no-effect, ambiguity, success and interrupted calls.
The wrapper does not authenticate callbacks, enforce their external
deadline, verify actual remote state or prevent unrelated administrators
from acting. A production composition must establish real guards,
remote semantic evidence and shared-storage coordination. No exactly-once
or remote/local transaction guarantee is made.

## Compatibility and Migration

No existing checkpoint schema or transport contract changes. No new
dependencies, storage paths or persistent-state migration. The wrapper
uses the existing stream and run-allocation lock scopes.

## Open Questions and Follow-Ups

- #183 provides the durable freshness guard and stream ordering.
- #182 implements explicit remote reconciliation after POC C.
- POC C must establish installed DefectDojo semantic behavior; POC D
  must establish actual cross-runner coordination and storage durability.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
