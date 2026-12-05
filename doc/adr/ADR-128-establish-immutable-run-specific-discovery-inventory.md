# ADR-128: Establish Immutable Run-Specific Discovery Inventory

Date: 2026-12-05

## Status

Accepted

## Context

Task #338 introduces the durable representation of ADR-127 reconciliation
without changing checkpoint transitions or implementing phase dispatch.
ADR-091 reserves the original run header before discovery; its pending
inventory reference cannot include a digest not yet known. Discovery may
complete with no admitted rows, incomplete coverage, or independently
safe candidates alongside localized failures. Losing this distinction
would permit false success or a scan of a substituted revision.

## Decision Drivers

- Preserve exact original run identity, source revisions and scope evidence.
- Protect administrative metadata independently of authorization to scan.
- Preserve previous attempts and distinguish absence, corruption and uncertainty.
- Reuse established local storage and exclusive publication contracts.
- Avoid changing existing run-header and checkpoint schemas.

## Decision

### Identity and canonical representation

Use a version-one record identified by deployment ID, storage UUID,
original run UUID, original complete header SHA-256 and a separately
allocated non-nil discovery attempt UUID. The attempt UUID is distinct
from the run UUID. The caller establishes that the dispatch and ADR-127
result actually belong to this attempt. A data class, matching scope or
digest cannot establish that provenance independently.

Serialize closed JSON objects as sorted-key compact ASCII-escaped JSON
without a newline. Reject duplicate members, unsupported versions,
noncanonical bytes, nonfinite values and recognized credential disclosure.
Use a 16 MiB byte limit, at most 10,000 scopes and the existing registry
project bound, bounded reason counts and existing page/protocol limits.
Reject overflow rather than truncate. Retain the SHA-256 of exact bytes
independently of the record; do not trust a digest supplied by the record
itself.

Reconstruct the original validated forge configuration from the header
snapshot using the trusted integration schema validator. Require one
coverage entry for each configured instance/installation/account/namespace
in original declaration order, including disabled declarations and
explicitly missing attempts. Retain exact original request IDs for actual
attempts; reject duplicate requests and scopes. Retain admitted counts,
fixed aggregate exclusion reasons, fixed error codes and negotiated
page evidence when available. Unknown page detail remains null. Validate
page counts against admitted plus excluded normalized rows; do not invent
page evidence. Distinguish complete, complete-empty, excluded, partial,
failed and missing coverage. Required incomplete coverage cannot become
successful through filtering or lack of eligible projects.

Compare the reconciled coverage and consolidation flag to the original
admitted dispatch; recompute consistent source groups and require each
eligible candidate to retain exactly its admitted normalized observation
and a nonempty subset of original access contexts. Preserve only active
initialized or validated legacy owners with resolved source evidence,
exact project UUID, stable installation/native identity, normalized
metadata, safe clone URL and exact branch and revision. No registry
record history, raw response, grant, credential value or rejected identity
is included in a candidate. Sort candidate identities lexically by source
and references lexically by configured instance, account, namespace and
request ID. Derive credential reference IDs from the original validated
configuration; never infer additional references. Recheck original policy,
scope correlation and per-scope admitted-count bounds when decoding.
Retain unique current registry identities with observed or unknown
availability, ordered by UUID, including historical owners no longer in
configured scope. Unknown availability is not a deletion or access signal.

The exact retained candidate evidence is established by trusted
construction and independently retained digest, not by schema validation
alone. Decoding rejects structural and policy inconsistencies but cannot
prove that a syntactically valid revision or source was actually observed
without original trusted evidence. The disclosure guard detects known
credential values and conventional shapes; arbitrary unknown secrets
remain beyond its guarantees.

Preserve reconciliation exclusion and failure counts using fixed reason
vocabularies. Derive disposition as complete only when coverage and
consolidation completed and no reconciliation failure remains. Otherwise
use partial when independently admitted candidates or complete/partial
scope evidence exists, and failed when neither exists. Both partial and
failed are incomplete required discovery. No run success, scan planning
authorization or security posture is implied.

### Exclusive publication and observation

Store each attempt at runs/<run-uuid>/inventory-<attempt-uuid>.json beside
the immutable original header. Do not use the reserved inventory.json as
a mutable latest pointer. Serialize publication and reads with the
existing run-allocation lock. Require independently verified storage,
the exact original durable header and explicit independent scope
authority. Creation additionally requires exact-record retention
authority. Authority callbacks are bounded local checks under the lock,
without network or nested locks.

Stage at the deterministic sibling .noctis-inventory-<attempt-uuid> using
exclusive no-follow creation. Flush exact bytes and protected mode
(0600 by default; 0640 or 0660 for trusted group access), flush the file
and parent, check the stage bytes and identity, and use the established
Linux RENAME_NOREPLACE primitive (ADR-117/126), without replacement
fallback. Reopen the protected parent and check identities, flush the
publication directory, reread the complete canonical record, compare exact
bytes and recheck the header and target before reporting success after
normal lock release. Never overwrite an existing target, even if identical.

Any ordinary failure after staging is attempted is indeterminate.
A surviving stage is unresolved even if a target also exists. Never
remove the stage, adopt it as inventory, or retry automatically. Explicit
reconciliation may inspect the exact original attempt under the lock.
An observed target without a stage may be decoded and compared with an
independently retained expected digest. A read without an expected
digest is inspection evidence only. Missing target and stage establish
observed absence, not writer quiescence, no effect or permission to retry.
Corruption and unsafe storage fail closed. A prior writer must be
independently established quiescent before an uncertain effect is
reconciled; this store does not perform that reconciliation.

### Compatibility and boundaries

Do not rewrite the original ADR-091 pending inventory header. A later
checkpoint must bind the original header, exact attempt UUID and exact
inventory digest, including earlier attempts. A later scan-only header
retains the existing explicit original run UUID and digest; later
composition must resolve the exact independently selected attempt and
verify that digest, without using a latest alias. No lookup by digest
alone, new checkpoint schema, phase dispatch, scan invocation, registry
mutation, remote call, cleanup or retry is introduced in this task.

The storage adapter requires stable protected layout, trusted ancestors,
effective writer coordination, qualified filesystem semantics and
independent authority. Local exclusive rename, fsync and reread cannot
prove distributed fencing, cross-host visibility or crash durability.
POC D and former-writer quiescence remain independent requirements.

## Considered Alternatives

- A mutable run inventory would erase earlier evidence and undermine
  checkpoint correlation.
- A single immutable file per run would preclude retaining subsequent
  explicitly authorized attempt evidence without rewriting the first.
- A digest-named target alone would allow competing bytes to claim the
  same attempt; an attempt-named exclusive target prevents this locally.
- Embedding inventory in the original header would introduce a dependency
  cycle or require rewriting the original resolved inputs.
- Mutable record publication with allow_missing permits replacement;
  it is inappropriate for immutable evidence.
- Retaining raw responses or full grants would increase disclosure risk
  and conflate observation with independent authorization.
- Treating absent paths as safe retry evidence is unsound on uncertain
  shared storage.

## Consequences

Downstream composition can distinguish valid empty coverage from required
failure and select exact original eligible revisions without relying on
current enumeration or mutable aliases. Each attempt has a separate
bounded durable record; interrupted publication requires explicit
reconciliation and may withhold otherwise useful work. The format
retains sensitive administrative identifiers and must remain protected.
The producer and consumer still need independent current authority.

## Verification and Follow-Ups

Offline tests exercise complete/partial/failed/missing and filtered
coverage, exact candidate revisions and references, tampering,
authorization denial, protected exclusive publication, restart, collision,
corruption and uncertain rename effects. These tests do not establish
live forge behavior or shared-storage qualification. Task #339 owns
checkpoint binding and recovery evidence; #151 owns integrated dispatch,
scan eligibility and final required operational outcome.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-082](ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
- [ADR-084](ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
- [ADR-126](ADR-126-establish-recoverable-project-registration-and-settings-initialization.md)
- [ADR-127](ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md)
