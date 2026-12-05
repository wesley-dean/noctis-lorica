# ADR-122: Establish Single-Generation Managed Scan Composition

Date: 2026-12-04

## Status

Accepted

## Context

Task #329 composes ADR-120 exact revision execution, ADR-119 diagnostic
preservation, ADR-117 immutable publication, and ADR-121 managed scan
checkpoints. The publisher and checkpoint store use different coordination
scopes. An uncertain effect in either must not authorize an implicit retry.

## Decision Drivers

- Persist intent and reserve order before consequential execution.
- Persist an independently constructed digest before any publication.
- Preserve original available evidence and independent analyzer outcomes.
- Stop on unknown containment or effects without overwriting history.

## Decision

Introduce execute_managed_scan as the single-attempt application
composition. Accept an independently admitted ScanJob, fresh retained
AttemptWorkspace, independently retained original header digest, exact
expected checkpoint CAS digest (or explicit exclusive creation), ordered
analyzer inventory, and trusted collaborators for timestamps, current
authorization, integrity, former-writer quiescence, containment, no-effect
proof and manifest provenance. The execution port binds ADR-120
scan_exact_revision with its trusted checkout/current registry/runtime
collaborators. It is not an arbitrary plugin or a substitute for the
original inventory, independently selected source and current authorization.
The caller owns exact attempt ownership, protected disjoint workspace
and persistent roots, initialized order ledger, existing protected
report-run parent, and retention exclusion throughout all lock gaps.
All guard and provenance collaborators used under coordination are
bounded and local. These are prerequisites, not inferred fencing.

Load the exact independently selected run header and configured scanner
implementation, validate selected job and workspace, and use the original
project/scanner scan checkpoint key. Explicit creation uses schema
version two. An exact existing pending record may start. An exact failed
record may start only with independent explicit retry authorization and
a fresh generation and attempt UUID; ADR-094 rejects reused identities.
Do not resume running or indeterminate records, repeat confirmed work,
migrate legacy records, or implicitly recreate missing checkpoints.
Before starting, observe the exact generation, stage and quarantine
namespace unoccupied through the publisher. Use the new attempt UUID
as the private staging UUID for this composition; it is retained in
checkpoint history and determines the exact recovery scope even after
process interruption. Persist running/started and receive normal verified
CAS return before invoking the execution port exactly once. Recheck
authority and integrity at each consequential boundary.

Require independently observed former-writer quiescence before reading
or copying output, including after invocation failures. Correlate the
returned ScanAttempt, exact job/workspace, original request instance,
project/generation, workspace paths, and expected analyzers. Validate
response correlation; an actual invocation failure without trustworthy
response remains unknown. Denied/excluded admitted required work is a
failure contribution. A prelaunch application failure or denied scan can
resolve no-effect only with independent containment, absent or empty
original output, and independent proof of no publication/retirement.
Nonempty output without trustworthy original request/provenance, missing
or unsafe storage, unexpected exceptions or unknown containment remain
unresolved. Do not create synthetic reports or claim clean coverage.

For successful declared analysis stage the entire original report tree
under report-run coordination and build the canonical manifest from
independently supplied provenance. Reject missing, empty or unsafe
successful output. For incomplete observations use ADR-119, including
its no-report and empty-report distinctions. Extend its existing
standalone API with an optional before_publish preparation callback,
called only after normal staging-owner lock release and before the
publisher acquires its lock. Managed composition always supplies this
callback; ordinary standalone callers retain their original contract.
Callback must return literal True; otherwise no rename is attempted.
Both routes verify exact generation, original plugin provenance and
expected analyzer inventory, then append running/prepared using the
canonical manifest digest. Do not acquire run-allocation under report-run.
Recheck protection after the prepared CAS and before publication.
The publisher still independently checks actual stage bytes and exclusive
rename; finish_scan independently verifies the published generation
against the prepared digest before terminal CAS. No-effect uses
finish_scan with separate proof and exact safe absent final directory.
Never conflate publication success with successful analysis.

Return ManagedScanOutcome with the job, retained workspace, last
positively observed checkpoint (possibly null), fixed diagnostic code and
ADR-100 continuation decision. A last observed record is not a claim of
current state after uncertain persistence. Confirmed complete required
work is complete; independently contained published partial or failed
work and proven no-effect failure are local failure contributions.
Denial is failed required work. Any unresolved preparation, publication,
checkpoint, authority, storage or containment condition conservatively
returns unknown integrity, stopping subsequent deployment admission.
Do not attempt another write to infer terminal state after an exception.
An observed running or prepared record remains the durable recovery
barrier under ADR-121; explicit reconciliation is separate.
Preserve all workspaces and stages; never automatically retry, clean,
quarantine, roll back or invoke a consumer. The caller independently
verifies containment and integrity again before admitting further work.

## Considered Alternatives

- Reserve order after execution: rejected because interrupted execution
  would have no durable original ordering or attempt identity.
- Publish incomplete evidence before recording its digest: rejected
  because reconciliation would lack an independently anchored digest.
- Hold report-run across checkpoint transitions: rejected by the
  existing lock-order contract; independent ownership spans lock gaps.
- Allocate an unrelated private staging UUID: rejected for this managed
  composition because interruption could lose the exact stage identity.
- Convert exceptions directly into failed retryable work: rejected
  because effects, containment or checkpoint durability may be uncertain.

## Consequences

This boundary connects one managed scan to real preservation and
durable analyzer outcomes, without portfolio admission or delivery.
The caller must establish original inventory and effective configuration,
protect operation ownership and storage, and arrange independently
verified quiescence. The report-run parent and ordering ledger must
already exist; this operation does not initialize missing infrastructure.
A failed or uncertain attempt consumes retained storage until separately
authorized reconciliation/cleanup. No local test establishes actual
daemon isolation, NFS durability, or cross-runner scheduling safety.

## Compatibility and Migration

No new durable schema or lock type. Existing standalone diagnostic
preservation calls retain their behavior; the optional preparation gate
is required by managed composition. No operational CLI, remote delivery
or automatic recovery. Portfolio admission and aggregation belong to
#165; partial analyzer consumption remains separately governed.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-099](ADR-099-establish-bounded-local-scan-worker-admission.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
- [ADR-119](ADR-119-establish-incomplete-scan-diagnostic-preservation.md)
- [ADR-120](ADR-120-establish-exact-revision-scan-composition.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
