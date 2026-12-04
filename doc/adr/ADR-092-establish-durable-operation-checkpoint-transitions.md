# ADR-092: Establish Durable Operation Checkpoint Transitions

Date: 2026-12-04

## Status

Accepted

## Context

Task #185 establishes durable attempt history before remote intent,
stream ordering and recovery orchestration. ADR-022 requires explicit
operation states and preserved attempts. ADR-023 and ADR-024 prohibit
blind retries of possible remote effects and repeating confirmed work.
ADR-091 provides immutable run headers and ADR-056 and ADR-066 provide
local publication and coordination.

## Decision Drivers

- Make execution and reconciliation states explicit and inspectable.
- Persist exact generation and destination intent before remote mutation.
- Preserve attempts and prevent stale concurrent writers or silent rollback.
- Distinguish local interruption from possibly accepted remote work.
- Avoid claiming remote effects, authorization or distributed durability.

## Decision

Define a version-one canonical checkpoint bound to the original run header
digest. The closed key contains deployment_id, run_id, phase, operation,
project_id, instance_id, scanner_instance_id, analyzer_id and account_id.
Use existing canonical UUID, identifier and opaque native analyzer syntax.
A reserved operation named phase has no instance/project/account/analyzer
scope and records local aggregate bookkeeping. A discovery operation
selects a configured forge instance and account. A scan operation selects
a project and configured scanner instance. A consume operation selects
a destination instance, project, originating scanner instance and exact
native analyzer ID. Operation names use the identifier grammar; later
use cases define their semantics. All nonaggregate consumer operations
are conservatively remote. Aggregate records must not substitute for
individual remote intent. Disabled or historical bindings may be recorded
for bookkeeping; execution requires current independent authorization.

Store one ordered history array of complete events, not mutable current
state plus independently written history. Each event has state, timestamp,
reason, attempt_id, generation, bindings and remote_operation_id. State
is derived from the final event; array order is authoritative. UTC
timestamps have six fractional digits and are evidence only; clock
regression does not determine transition order. Initial pending has reason
created and null attempt/evidence. Skipped is terminal, only from pending,
with not_required and null attempt/evidence.

Use the following transition rules:

| Previous | Next | Reason |
| --- | --- | --- |
| pending or failed | running | started |
| pending | skipped | not_required |
| running | success | confirmed |
| running | failed | definite_failure |
| local running | failed | abandoned_local |
| remote running | indeterminate | uncertain_remote_effect or abandoned_remote |
| indeterminate | success | reconciled_success |
| indeterminate | failed | reconciled_no_effect |

No other transition is permitted. Confirmed success and expected skip are
terminal. A failed operation may receive a distinct fresh attempt UUID.
Indeterminate cannot retry until independently established reconciliation
records success or no effect. For remote definite_failure, the caller
must establish no relevant remote effect; an HTTP error or missing local
confirmation alone is insufficient. Reconciliation reasons are declarations
of caller-established evidence, not observations made by the state machine.
No direct pending-to-success or administrative force transition exists.

Every running event begins a fresh unique attempt UUID; all subsequent
events for that attempt retain it. New scan attempts carry a distinct
generation UUID in the current run, with no published manifest digest yet.
A successful scan requires its actual published manifest digest; a failed
scan may retain an available digest. Consumer attempts require exact
generation run UUID, generation UUID, manifest digest, original relative
artifact path and artifact digest before entering running. Retries of the
same consumer checkpoint retain all those fields, even across attempts.
A new generation or deliberate replay requires separately governed work,
not rewriting a prior attempt. Local aggregate and discovery events have
no generation metadata.

Remote attempt bindings use the existing project/context/stream hierarchy,
with nullable native IDs. Preserve known IDs across outcomes and retries.
Only confirmed success may extend bindings within an attempt; an explicit
new attempt may incorporate independently verified new IDs without
replacing existing IDs. For full consume_sarif or consume_sarif_with_source
success all three bindings must be present. Other operation-specific
completion requirements remain the caller's responsibility. Optional
remote_operation_id may be recorded on an outcome and cannot change
within the same attempt once recorded. A new attempt does not inherit
that operation identifier. Neither the local attempt UUID nor a native
identifier establishes vendor idempotency.

Classify abandoned running work only after independent confirmation of
owner quiescence under applicable operation coordination. Local work
becomes failed; possibly mutating remote work becomes indeterminate.
No inference from elapsed time, PID, lock release or mere absence of a
runner is allowed. The helper proposes an event; publication still requires
the original record digest. Actual remote reconciliation and current
authorization/lifecycle verification remain later use cases.

Use bounded strict UTF-8 JSON and exact canonical sorted-key compact
ASCII-escaped bytes without trailing newline. Require the complete
closed shape, validate all events by replay and apply the ADR-058
disclosure guard with optional already-known credentials. No provider
or environment is consulted. Limit one record to 16 MiB and 10,000
events, subject also to the existing guard traversal limit. Reject
over-limit history rather than truncate. No raw diagnostics, credentials
or external responses belong in records. The record hash is an optimistic
concurrency token, not authenticated provenance.

Store checkpoint-<sha256>.json directly in the existing
runs/<run-uuid>/ directory. The filename hash covers canonical JSON
of the version and complete key; always validate the embedded key and
original header digest rather than trusting the filename. Never construct
a path from opaque native identities. Use the existing run-allocation
lock for short read, compare, publish and readback transactions; validate
the original header under the same lock without reacquiring it. Verify
phase intent and configured instance kind and discovery account identity.
A missing checkpoint is an error unless the explicit create operation
requires absence and a matching independently retained header digest.
Do not infer pending on load or overwrite an existing creation.

Updates compare the exact previously observed record SHA-256 under the
lock, append one legal event, and use ADR-056 atomic publication. Return
only after validated readback and normal lock release. A stale comparison
or duplicate creation is a conflict. Known pre-replacement failure is
rejected; a possibly performed replacement, failed readback or failed
lock release after publication is indeterminate. Reconcile actual durable
state before repeating; never automatically restore, retry or truncate
history. The same protected descriptor, file and parent identity checks
as existing run storage apply. No new directory or lock scope is required.

Do not hold run-allocation across external work or acquire registry or
stream locks while holding it. A later workflow that holds its applicable
operation/stream lock may acquire run-allocation for a short checkpoint
transaction; other cross-scope ordering remains separately governed.
A successful local update is not fencing, a remote transaction, or proof
of cross-host durability. The caller retains external ownership through
actual remote mutation and confirmation. POC D is required before
consequential use on shared storage.

## Considered Alternatives

- Replace state without history: rejected because retries and recovery
  would erase audit evidence.
- Permit blind retries of running or indeterminate remote work: rejected
  because remote effects may already exist.
- Key records by names, timestamps or latest generation: rejected because
  those values cannot reliably identify original intent.
- Store events and current state separately: rejected because multi-record
  interruption would expose inconsistent state.
- Hold a global lock for remote work: rejected because independent
  operations require their own scope and concurrency policy.

## Consequences

The pure transition contract and coordinated local store support later
intent wrappers without calling any external service. Global short
transactions serialize local checkpoint access; contention and capacity
are not measured. A caller must still validate evidence and current
authority, and remote operations need their own coordination. Confirmed
success cannot be silently reversed. Interrupted publication may require
operator reconciliation; a hash cannot detect a coordinated replacement
of both data and trusted references.

## Compatibility and Migration

The run header and generation manifest remain unchanged. The existing
run directory gains version-one checkpoint records. No new runtime
dependency, lock scope or persistent-state migration is introduced.

## Open Questions and Follow-Ups

- #181 establishes durable intent and remote operation wrapper.
- #183 establishes coordinated stream ordering.
- #186 establishes current authorization, resume and reconciliation.
- #190 establishes retry selection; POC C and POC D remain required.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
