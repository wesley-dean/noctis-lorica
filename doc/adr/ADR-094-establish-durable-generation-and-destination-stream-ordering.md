# ADR-094: Establish Durable Generation and Destination Stream Ordering

Date: 2026-12-04

## Status

Accepted

## Context

Task #183 establishes ordering before delivery across independent runs.
ADR-090 deliberately excludes UUID and timestamp ordering. ADR-092
provides attempt history, and ADR-093 holds the destination-stream lock
through mutation and outcome. A stream must not forget a potentially
accepted operation merely because another run has a different checkpoint.
POC C and POC D remain unverified.

## Decision Drivers

- Allocate ordering before scan execution, not when delivery is attempted.
- Reject stale and equal completed delivery, including authorized replay.
- Preserve uncertainty across runs and crashes without a remote transaction.
- Reuse existing protected storage and lock ordering.
- Never reconstruct lost history from timestamps or silently reset state.

## Decision

Define generation order per deployment, storage UUID, project UUID and
configured scanner instance. Store a version-one canonical JSON ledger
in runs/generation-order-<scope-digest>.json. The hash covers the version
and exact scope. Explicitly initialize only a genuinely new source
scope under run-allocation and trusted independent empty-history
authorization. Missing or corrupt established history blocks work.
Do not recreate lost state, truncate history or register old evidence.

The existing checkpoint store reserves each new nonaggregate scan
attempt before publishing its running checkpoint, while holding
run-allocation. Append exact scan checkpoint key, attempt UUID and
generation UUID to the ledger. The one-based append position is its
sequence. Reject duplicate generation or attempt IDs within the scope.
Reservation failure prevents the running checkpoint from being published.
A crash between reservation and checkpoint publication can leave a gap;
never recycle or backfill it. A new attempt requires a new generation
and attempt UUID. The scan executor must use this governed checkpoint
start before actual scanning; it must not assign order to already
produced evidence. Ordering represents attempt start order, not finish
time, publication time, source ancestry or a claim of wall-clock order.
The ledger is bounded to 100,000 entries and 16 MiB, subject also to the
disclosure traversal bound. Exhaustion fails closed pending reviewed
retention and compaction semantics.

For each destination stream, store version-one canonical
runs/stream-order-<scope-digest>.json scoped by deployment, storage,
consumer instance, project UUID, originating scanner and native analyzer.
Initialize only by explicit trusted empty-stream authorization under
the exact stream lock. The operator must establish no relevant earlier
delivery or unresolved intent; a missing record is not evidence of an
empty remote stream. Never reinitialize a previously used stream.

The record contains a confirmed sequence high-water mark (initially
zero) and an optional pointer to one exact remote checkpoint key,
attempt UUID and generation sequence. Before admitting a remote operation,
resolve the previous pointer using its original durable checkpoint
history, including the exact attempt and matching source reservation.
Running, indeterminate, missing, corrupt or mismatched evidence blocks
all new operations on this stream. A definite failure or reconciled
no-effect permits clearing the pointer. Confirmed delivery advances
the high-water mark to the maximum sequence. Non-delivery operations
reserve the same ambiguity but do not advance delivery order; trusted
composition must not disguise an import as another operation. Shared
project/context provisioning still needs separate coordination.

Require the proposed generation to have its original reservation and
a successful scan checkpoint matching the reserved attempt and manifest
digest. Current authorization independently verifies actual immutable
published evidence, artifact checksums and associations. No order is
assigned on delivery. Reject a sequence below the confirmed mark for
all operations and reject equal confirmed delivery for consume_sarif
and consume_sarif_with_source. A newer sequence is eligible only when
all current guards pass and previous ambiguity is resolved. Explicit
historical replay is not a freshness bypass: even current authorization
cannot override stale or equal delivery. A separate destination or
reviewed future override policy is required for historical replacement.

Refine ADR-093: after durable running checkpoint publication and
independent nonmutating authorization and freshness guards pass, invoke
the concrete stream admission boundary. Persist the updated high-water
mark and exact new pointer in one atomic local record before invoking
any mutation. Retain the pointer after the attempt; next admission
derives its actual outcome from exact checkpoint history. This avoids
a second independent outcome write being necessary for safety.
A crash before the pointer cannot have invoked a mutation through
this wrapper; a crash after it blocks other runs until checkpoint
resolution. If pointer publication fails or is uncertain, do not invoke;
the wrapper may record known no-effect because no call occurred.
No local or remote atomicity is asserted. Failed or indeterminate
checkpoint outcome publication leaves the pointer blocking.

Use ADR-056 protected descriptor-relative reads/publication and
ADR-066 locks. Generation reservations use run-allocation; stream
records use destination-stream. While holding stream, acquire
run-allocation only for short ledger and checkpoint observations.
Never acquire stream under run-allocation. All participants must
honor these boundaries, and the operator must preserve the ledger,
stream records and referenced checkpoint history across retention.
A missing referenced checkpoint blocks instead of clearing a pointer.
No new lock scope, remote calls or automatic history repair are added.

## Considered Alternatives

- Sort UUIDs, timestamps or Git hashes: rejected because none establishes
  original attempt order.
- Allocate sequence at import: rejected because delayed historical
  delivery could be assigned a newer number.
- Keep only per-run checkpoints: rejected because another run can target
  the same destination and bypass unresolved intent.
- Advance state solely after remote completion: rejected because a crash
  can lose the local ordering update.
- Permit an unrestricted force flag: rejected because it can regress
  newer observations and analyst decisions.

## Consequences

Order is conservative and reproducible from protected durable state.
Concurrent scans may finish in a different order from their reservations;
older attempts remain older. Retention must preserve ordering evidence,
and missing or exhausted records fail closed. The store and wrapper
do not authenticate trusted callbacks, prove actual published bytes,
establish remote permissions, or provide distributed fencing.
Synthetic tests exercise actual local coordination and mock mutation
boundaries, not installed DefectDojo behavior or cross-host durability.

## Compatibility and Migration

No manifest, run header or checkpoint JSON schema change. New protected
order records and a mandatory scan-start reservation and remote admission
boundary are introduced. Existing pre-ordering evidence is not silently
adopted; migration or reconciliation requires a separately reviewed
policy. Newly initialized deployments must provision empty scopes
explicitly. No new dependencies.

## Open Questions and Follow-Ups

- Generation publication and scanner orchestration must honor reserved order.
- #182 must reconcile actual remote outcomes using authorized evidence.
- Retention must preserve order and referenced checkpoint history.
- POC C and POC D remain mandatory before consequential operation.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
