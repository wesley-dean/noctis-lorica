# ADR-142: Establish Original Resume Evidence Verification

Date: 2026-12-05

## Status

Accepted

## Context

Task #391 separates immutable evidence verification from current
operation authorization and recovery in #186. ADR-141 observes exact
checkpoint histories but does not verify retained original inventory
or report contents. ADR-094 delivery admission is a mutating ordering
boundary and requires successful scans; it must not be used to inspect
historical partial or failed observations.

## Decision

Provide verify_resume_evidence over one explicit original run UUID,
independently retained header digest, minimum expected checkpoint keys,
explicit historical run UUID-to-header-digest selections and independent
whole-run, exact inventory and exact generation inspection authority.
Require shared integrity and former-writer/retention protection
throughout. Callbacks are bounded local checks without nested locks or
external calls. Reuse ADR-141 inventory, exact protected RunStore and
CheckpointStore reads, and original settings validation. Reject
unsupported legacy managed scan or discovery evidence rather than
silently migrate it.

For a run selecting discovery, require its exact version-three aggregate
checkpoint, preserving pending, unresolved and recorded no-effect
distinct from a verified empty inventory. Verify all retained published
terminal inventory references through ADR-128 against the exact original
attempt, digest and recorded disposition. Corroborate recorded no-effect
with protected absence; absence alone never establishes no-effect.
The current terminal published attempt supplies the selected inventory;
earlier published attempts cannot substitute for unresolved current work.
For a run without discovery, require an explicit original discovery
attempt and independently selected original discovery header. Its exact
published terminal event must match the inventory digest pinned in the
selected run header. No latest selection, implicit discovery, or rewrite.

For each original managed scan checkpoint, observe every attempt
reservation through a reusable read-only ADR-094 ledger lookup. Verify
its exact checkpoint key, attempt and generation. An unresolved attempt
remains unresolved, even with a prepared digest. A recorded no-effect
attempt must have no observed final generation under protected report-run
coordination; this corroborates rather than establishes no-effect.
For published terminal evidence, verify the exact complete immutable
original report tree and canonical manifest against the anchored digest
using ADR-118/115 under report-run coordination. Match exact original
generation/scanner identity, original plugin fingerprint and normalized
ADR-121 evidence including ordered expected analyzers and artifact
references. Preserve failed/partial observations; no inference of
remediation or delivery eligibility.

For attempted consumer records, resolve the exact original scan
reservation from the selected generation and independently supplied
original header digest, then locate its exact terminal scan history.
Verify the actual immutable generation through the same boundary,
including exact manifest digest, complete individual native analyzer
path and artifact digest. Confirmed consumer success requires the
governed successful original scan. Other remote histories remain
observed states, not proof of authorization or admission. Never invoke
stream admission, remote reconciliation, scanner, plugin, credential
provider, registry mutation or checkpoint update in this verifier.

Retain canonical headers, original checkpoint histories, observed
inventories and manifests in trusted immutable in-memory objects;
no raw reports or reusable authorization grant is returned. Bound
distinct retained records to 10,000, aggregate retained record bytes to
256 MiB, and decoded checkpoint history events to 100,000, in addition
to existing per-record and namespace limits. Verify each distinct
generation once in a protected invocation. Existing per-generation
file inventory limits apply; no aggregate report-byte or filesystem-call
deadline is asserted. Reobserve exact header, checkpoint, inventory and
reservation identities and protection before return, including the
selected current checkpoint namespace. No run-allocation lock spans
report-run coordination or vice versa. Caller-owned protection must
remain true across separate acquisitions; these observations cannot
provide fencing, cryptographic authentication or a multi-record
transaction.

## Considered Alternatives

- Inspect only the latest scan or successful checkpoints: rejected
  because retained incomplete attempts and earlier evidence matter.
- Use stream admission to verify provenance: rejected because it
  changes durable ordering and would conflate inspection with delivery.
- Trust stored digest without observing actual bytes: rejected because
  corrupt or missing immutable evidence would appear valid.
- Resolve original source from current configuration: rejected because
  changed configuration must not silently substitute historical inputs.
- Automatically reconcile an unresolved attempt on inspection: rejected
  because read-only evidence cannot establish remote effects.

## Consequences

Resume composition can consume exact verified historical references
without repeating successful work or confusing partial evidence with
success. Verification cost includes full original report reads and
bounded metadata retention. Missing historical records, absent order
reservations or corrupt evidence fail closed. The original checkpoint
schema does not bind each scan to a particular discovery attempt; this
verifier does not claim that inventory membership, current eligibility
or authorization has been independently established for a later
operation. Those and current plugin/configuration checks, scoped
credentials, exact recovery selection and retries remain separate.
Local synthetic fixtures do not qualify distributed storage, external
writer fencing or live provider behavior.

## Compatibility and Migration

No durable schema, ordering admission, retry semantics or CLI change.
Existing delivery freshness and successful scan requirements remain
unchanged. Legacy unsupported evidence requires separately governed
migration or recovery.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
- [ADR-118](ADR-118-establish-read-only-historical-generation-inspection.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-129](ADR-129-establish-version-three-discovery-checkpoint-evidence.md)
- [ADR-141](ADR-141-establish-bounded-run-checkpoint-inventory.md)
