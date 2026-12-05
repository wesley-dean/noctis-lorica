# ADR-129: Establish Version-Three Discovery Checkpoint Evidence

Date: 2026-12-05

## Status

Accepted

## Context

Task #339 binds the ADR-128 immutable discovery inventory to an exact
durable attempt. ADR-091 retains original intent and resolved inputs;
ADR-092 records append-only operation checkpoint history. Version one
has no inventory digest and treats abandoned local attempts as failed.
Version two is specifically governed by ADR-121 for scan generation
publication and analyzer outcomes. Discovery can have incomplete required
coverage with independently valid candidates, or uncertain local
publication or registration effects. Neither the existence of a file
nor its absence proves completion or no effect.

## Decision Drivers

- Anchor the exact independently built inventory digest before publication.
- Preserve earlier attempts and terminal evidence without repeating work.
- Distinguish complete, incomplete, no-effect and unknown outcomes.
- Prevent generic checkpoint updates from asserting usable durable results.
- Preserve legacy and managed scan compatibility and independent authority.

## Decision

### Version and scope

Add schema version three only for the original discovery phase aggregate
key (phase discovery, operation phase). The selected phase is required;
there is no managed skip transition. Preserve the existing key, filename,
original header digest, bounded canonical representation, CAS and
append-only history. Select schema_version=3 explicitly at creation.
Do not use account or namespace checkpoints as alternative aggregate
keys; coverage remains subordinate to the ADR-128 inventory. Do not
silently migrate, reinterpret or downgrade legacy discovery checkpoints.
Old readers reject version three. Existing version-one records and
version-two scan semantics, including order reservation, remain unchanged.

Every version-three event adds discovery_evidence. Pending has null
evidence, no attempt and no generation, bindings or remote operation.
Running starts allocate a distinct attempt UUID, different from the
run UUID and any earlier attempt. The closed evidence object contains
prepared_inventory_sha256, publication, inventory_sha256 and disposition.
Publication is unresolved, published or no_effect. The initial running
intent is unresolved with all digest and disposition fields null.

Before any immutable inventory staging/publication for this attempt,
record running/prepared with the exact independently constructed
inventory digest. Preparation is allowed once, only while running, and
cannot change the attempt or other scope. Require the preparation to
be durably read back before calling the inventory publisher; the
application composition in #151 owns that sequencing. Preparation is
not an observation of actual publication. Preserve the prepared digest
in all subsequent events of the same attempt. Unresolved events always
have null actual digest and disposition.

### Transitions

| From | To | Reason |
| --- | --- | --- |
| pending or failed | running | started |
| running | running | prepared |
| running | success | confirmed |
| running | failed | definite_failure |
| running | indeterminate | uncertain_local_publication or abandoned_local_unknown |
| indeterminate | success | reconciled_success |
| indeterminate | failed | reconciled_failure or reconciled_no_effect |

An abandoned managed discovery is indeterminate, not a definite failure;
caller-established quiescence is required to classify abandonment.
Running also blocks another attempt even when an indeterminate update
could not be persisted. Indeterminate does not permit preparation, retry
or a claim of usable evidence. Confirmed success remains terminal. An
explicit later attempt after verified failure needs independently current
authorization and reconciliation of effects; a fresh UUID and CAS alone
are not an authorization grant. Preserve the earlier history and
immutable inventory files. No automatic retry, re-enumeration, stage
cleanup or registry rollback is performed here.

### Terminal verification and recovery

Only CheckpointStore.finish_discovery may durably publish a version-three
terminal outcome. Generic update rejects managed terminal transitions.
Use the exact prior checkpoint CAS digest, independently current
header/attempt authorization, stable storage and independently
established quiescence and protection. The caller must retain applicable
operation ownership, retention exclusion and protection against former
writers throughout. All callbacks are bounded local checks under
run-allocation, without network or nested locks.

Under the same run-allocation lock, verify the actual original header and
checkpoint, then use the ADR-128 inventory store's protected observation
without reacquiring coordination. For published resolution require the
prepared digest and observe the exact attempt target with no unresolved
stage. Validate exact canonical bytes, scope, original header and attempt
and match the previously prepared digest. Derive disposition from the
actual immutable record; complete is success, partial or failed is
failed required work. Both incomplete dispositions retain the verified
digest and exact reference to any independently admitted candidates.
No-effect or failure never becomes a fabricated empty success.

For no_effect require an additional independent verifier that establishes
no publication occurred or was retired and that there are no
unreconciled consequential effects, including registry registration
or settings effects. This is not inferred from file absence, age, lock
release or a filesystem exception. Observe actual absence of both
target and stage under the existing protected run parent. An unsafe
parent, existing inventory, surviving stage or invalid evidence rejects.
Retain the prepared digest if any, null actual digest and disposition,
and a failed state. Preserve any prior durable evidence and do not
remove or reconcile stages in this operation. A no-effect declaration
does not authorize a new attempt.

Use the existing coordinated checkpoint replacement and exact readback.
Re-observe the same inventory or absence, original header and authority
after replacement under the same lock before returning. If replacement
was attempted and subsequent verification or lock release fails, the
checkpoint publication is indeterminate. Inspect the exact persisted
checkpoint and independently reverify any bound inventory before
continuation; never blindly replay the same transition. No lock or
filesystem observation establishes distributed fencing or crash
durability. The caller must maintain the independently established
protection throughout the operation.

The pure parser replays and validates all declarations without actual
storage effects. A decoded terminal checkpoint is not sufficient on its
own to establish current usable inventory. Later consumers select an
explicit historical event and original attempt, check the exact recorded
digest by protected InventoryStore.load, and separately revalidate
current authority, lifecycle and work eligibility. Do not select the
latest inventory or infer authorization from a successful checkpoint.
The version-one run header retains its pending reference unchanged.

## Considered Alternatives

- Add an optional inventory field to version one: rejected because
  strict readers and legacy local-failure semantics would be ambiguous.
- Extend version two across both phases: rejected because the accepted
  scan-specific schema and generation/order invariants would change.
- Store a subordinate mutable checkpoint evidence record: rejected
  because two independently published mutable records introduce an
  extra interruption and correlation boundary.
- Derive the prepared digest from a published file: rejected because
  it would not establish an independent expected content anchor.
- Treat missing inventory or a failed publication call as no effect:
  rejected because former writers and prior registry/publication effects
  are independent of present path visibility.

## Consequences

The original discovery attempt can retain a complete or incomplete
durable result without equating usable independent work with phase
success. Checkpoint CAS and actual inventory observation share one
existing local lock; no new coordination kind is needed. The additional
preparation transition and independent recovery verifiers are mandatory
for managed composition. Historical records grow with explicit retries
within existing bounds. Conservative recovery may withhold work until
authority and effect reconciliation are established.

## Compatibility and Migration

No changes to original run headers, inventory schema, plugin protocol,
registry records or scan version-two schema. Existing version-one
discovery checkpoints remain readable but do not qualify as managed
evidence; their recovery or migration requires a separate decision.
No operational phase dispatch, scan selection, aggregate run result,
CLI wiring or live experiment is introduced. Task #151 owns operational
composition and must require this version.

## Verification and Follow-Ups

Offline unit tests exercise exact prepared digest, wrong attempt, stale
CAS, actual publication, independently retained partial candidates,
terminal history, explicit fresh retry, no-effect guard and absence,
unresolved staging, uncertain checkpoint replacement and legacy
compatibility. Existing scan tests remain applicable. Shared-storage
qualification, actual former-writer quiescence, live forge behavior
and production operation remain separate empirical requirements.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-127](ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
