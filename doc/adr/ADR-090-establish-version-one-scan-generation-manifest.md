# ADR-090: Establish Version-One Scan Generation Manifest

Date: 2026-12-04

## Status

Accepted

## Context

Task #158 defines the immutable provenance contract before report-tree
staging, inventory verification, durable run allocation and publication.
ADR-019 preserves the complete original report tree. ADR-020 requires
separate immutable manifests and exact provenance. ADR-045 distinguishes
scanner capability evidence from trusted preservation. ADR-050 captures
plugin content identity. ADR-022 and ADR-032 require recoverable attempts
and explicit incomplete observations.

## Decision Drivers

- Identify each attempt independently of mutable source names and revisions.
- Retain exact provenance and distinguish unavailable intelligence metadata.
- Preserve original paths and distinguish declared inventory from verified bytes.
- Permit independent inspection of incomplete evidence without implying success.
- Support later run allocation, checkpointing and destination ordering without
  prematurely declaring an ordering or persistence contract.

## Decision

Define a version-one closed scan manifest and pure standard-library validator.
The identity consists of deployment ID, run UUID, project UUID, configured
scanner instance ID and generation UUID. Use canonical lowercase non-nil
UUIDs for the three UUID roles, distinct within a generation. This narrows
the ADR-050 administrative run identifier grammar for new scan manifests;
a canonical UUID satisfies that existing grammar. The in-memory generation
factory creates a fresh UUIDv4 candidate for each scan attempt, including
retry or rescan at an unchanged source revision. Durable collision checking
and coordinated run allocation remain mandatory later work. Replaying or
resuming delivery of an existing published generation does not allocate a
new generation. Neither UUID lexical order nor observation time determines
destination freshness. The later coordinated ordering contract (#183)
must establish order independently; do not use timestamp-only comparison.

The manifest records the exact installation-scoped source native ID, safe
namespace/name and branch metadata, and full ADR-044 algorithm/object ID.
Record selected scanner plugin ID/version, contract version and exact
manifest and executable SHA-256 content digests from ADR-050, actual tool
name/version, actual runtime image digest (SHA-256 hexadecimal as in
ADR-045), central effective configuration identity and digest, explicit
include/exclude scope and expected native analyzer IDs. The version-one
manifest targets containerized MVP scans; an actual image digest is required
even for failure. A failed attempt may have an explicitly unknown tool
version. If required provenance is unavailable, do not fabricate a valid
generation: retain available safe failed-attempt diagnostics through the
later checkpoint/preservation path. No source URL, environment, raw tool
output or secret value belongs in this record.

Use fixed six-fractional-digit UTC timestamps consistent with ADR-068.
Require finish not before start; clocks are observation metadata, not a
monotonic ordering source. Keep expected analyzer IDs in authorized
declaration order and require exactly one matching coverage row in the
same order. Reuse ADR-045 status/reason and findings semantics; zero is
valid only for complete coverage. Success and partial use the existing
structured observation distinction. A failure without a trustworthy
structured result can record failed, unknown or independently established
excluded/inapplicable rows, not complete or partial analysis. Failed or
unknown rows may have null SARIF support when it cannot be established;
success and partial retain Boolean support. Execution is completed, failed
or explicitly unknown; failure cannot claim completed execution. Keep
independent analyzer, rule and database version strings or explicit null
for unavailable intelligence; a digest alone cannot establish reproducibility.

The inventory records every observed directory and regular file relative
to the original report root, excluding the root itself. Directory entries
have null size/hash; files have exact nonnegative byte size and SHA-256.
Include empty directories so the preserved tree can be verified in full.
Require each parent directory to be represented, reject path duplicates,
unsafe lexical components and non-file artifact references. Sort inventory
and artifact references by exact Unicode code-point path order, without
case folding, renaming or normalization. Artifact references preserve the
ADR-045 individual, aggregate, auxiliary and diagnostic roles and native
analyzer attribution; complete SARIF-supporting analyzers require their
individual reference. Inventory is independent of selection. Do not infer
eligibility to consume incomplete evidence or aggregate SARIF from shape.

Use strict bounded UTF-8 JSON, closed member sets, duplicate-member
rejection and canonical sorted-key compact ASCII-escaped JSON bytes without
a trailing newline. The manifest digest is SHA-256 of those exact canonical
bytes. Accept syntactically valid differently formatted input for inspection
but do not rewrite it or assert it matches a published byte digest. Limit
input and canonical output to 16 MiB, inventory and artifact entries to
100,000 each, analyzer/scope arrays to 10,000 each and nonnegative integers
to the interoperable JSON safe-integer bound. The existing disclosure guard
imposes its own bounded traversal and rejects recognized credential shapes
and explicitly supplied known values. These are initial contract limits,
not measured capacity or a guarantee of secret absence. The trusted caller
supplies finite decoded data and ensures provenance before validation.

Keep manifest.json outside megalinter-reports in the existing ADR-055
UUID/run/generation path. The pure validator does not read the tree,
verify bytes or publish anything. A checked-in JSON Schema provides
structural interoperability; the Python validator owns cross-field,
ordering, lexical, time and disclosure rules not expressible there.
Future trusted preservation must build the actual inventory, verify it
against staged and published bytes, and reject collisions rather than
overwrite evidence.

## Considered Alternatives

- Key generations by source SHA or timestamps: rejected because unchanged
  source can produce new observations and clocks cannot establish order.
- Embed the manifest inside the report tree: rejected because the original
  scanner output must remain verbatim.
- Inventory only selected SARIF files: rejected because unlisted evidence
  and empty directories must be preserved.
- Infer unknown intelligence or zero findings: rejected because missing
  observations cannot establish coverage or reproducibility.
- Use hashes as proof of trusted origin: rejected because simultaneous
  replacement of data and manifest is not detected by a bare digest.

## Consequences

Later tasks can reference a stable versioned generation identity and
canonical manifest digest without needing a scanner or live service.
The strict contract can reject unsafe paths, missing provenance or
oversized evidence; callers must report incomplete work instead of
truncating records. The failed-result shape retains honest diagnostic
metadata, but actual failure preservation and consumption eligibility
are separate. No claims of actual file completeness, distributed
durability, scanner isolation or MegaLinter compatibility are made.

## Compatibility and Migration

No changes to existing wire protocol or storage layout. The new manifest
is a separate version-one contract. Existing project and generation UUID
syntax and plugin identifiers remain compatible. No durable migration,
runtime dependency or allocation store is introduced.

## Open Questions and Follow-Ups

- #159 builds and verifies actual inventories; #157 atomically publishes.
- #184 establishes coordinated durable run identity; #185 checkpoints
  attempt/generation provenance; #183 establishes stream order.
- POC B and shared-storage POC D remain empirical deployment requirements.

## Related Decisions

- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-050](ADR-050-establish-run-scoped-plugin-content-identity.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
