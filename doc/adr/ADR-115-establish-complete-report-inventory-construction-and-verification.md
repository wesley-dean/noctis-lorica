# ADR-115: Establish Complete Report Inventory Construction and Verification

Date: 2026-12-04

## Status

Accepted

## Context

Task #159 connects the ADR-090 manifest declaration, ADR-098 private
verbatim staging and ADR-106 bounded scanner observations. ADR-019
requires preservation of all original files and directories; ADR-020
requires independent integrity verification before publication and
delivery. Atomic generation publication and historical manifest
retrieval remain separate tasks.

## Decision Drivers

- Derive actual complete checksums rather than trusting declared hashes.
- Preserve exact source, configuration, tool and coverage correlation.
- Keep manifest metadata outside the report tree and raw sensitive bytes
  out of provenance records.
- Fail closed on unsafe, missing, changed or extra filesystem objects.

## Decision

Expose build_staged_manifest and verify_report_inventory in a separate
trusted report_inventory module. Build accepts an exact StagedReport
handle, independently observed StorageIdentity, independently verified
source/plugin/tool/configuration/scope/time metadata, original scanner
request and correlated response, and independent current quiescence
guard. Trusted composition establishes the response/process boundary,
actual provenance and correspondence of this stage to the original
request and report tree; a staging handle or protocol parse alone
cannot establish those facts.

Require the request's exact project, generation, configured scanner,
source revision, configuration digest and ordered expected analyzers
to match the supplied metadata and generation. Require the result's
tool metadata to match independently established actual tool metadata.
Keep optional independently observed analyzer/rule/database versions;
unavailable values remain null. Order coverage by authorized expected
analyzer IDs. A failure/null response retains unknown execution,
unknown coverage and null support/count, not invented zero or complete
observations. Required actual image/configuration and source provenance
remain mandatory even for failure. Reject invalid or missing metadata
rather than fabricate it.

Translate scanner output-root-relative references to original
report-root-relative references only by removing the exact leading
megalinter-reports/ component. Validate unchanged remainder; do not
normalize, follow or select arbitrary output paths. Sort artifacts by
exact path. Use the existing manifest validator to require references
to actual inventoried regular files and consistent analyzer coverage.
Do not infer delivery eligibility or parser compatibility.

Derive the exact storage path under reports/project UUID/run UUID/
private stage or generation UUID/megalinter-reports. Reopen the
expected storage identity and marker through the existing protected
descriptor-relative parent helper. Never accept arbitrary external
report paths or latest aliases. A stage handle must match its exact
derived path. Require independent quiescence before and after reading.
Protected ancestry, applicable coordination and stable ownership
remain caller obligations.

Enumerate every original file and directory, including hidden,
aggregate, auxiliary, binary and empty-directory entries. Validate
the existing lexical path grammar. Use no-follow descriptor-relative
operations, same-device checks, single-link regular files and
directory-only traversal; reject special objects, symlinks and
world-writable objects. Hash exact observed file bytes with SHA-256 in
one MiB chunks, check size, before/after descriptor and path metadata,
and reject short/extended reads. Compare directory metadata across
traversal. Reopen the selected storage and report root and perform a
second complete metadata observation; require identical metadata
and root/parent observations. Sort complete inventory by exact path.
This detects observed drift, not a hostile writer that conceals
changes, same-device bind mounts, or every concurrent filesystem
failure. No content parsing, transformation or execution occurs in
the inventory boundary.

Retain the existing 100,000 entry, depth 64, path and manifest-size
bounds and safe integer file-size bound. Read memory is chunked;
there is no new aggregate byte quota, filesystem-call deadline or
proof of shared-storage behavior. Reject excess rather than truncate.
Caller establishes sufficient capacity and execution limits.

Return canonical manifest bytes and digest from the existing pure
validator; do not write manifest.json in this task. It belongs beside
the report tree in later exclusive publication. The disclosure guard
checks declared metadata and actual names/hashes with explicitly
known credentials, never the raw report contents. A recognizable
credential in metadata blocks generation construction; raw scanner
evidence remains sensitive and is preserved unchanged. Unknown secrets
cannot be ruled out.

Independent verification requires the exact supplied manifest bytes,
independently obtained expected canonical SHA-256 and generation
identity, storage identity, optional explicit staging UUID, and
quiescence. Require byte-for-byte canonical representation and matching
digest and scope, then perform a fresh full inventory observation and
compare every row including directories, sizes, paths and hashes.
The caller obtains actual sibling manifest bytes safely from trusted
storage; retrieval and atomic publication remain separate. Successful
verification establishes only observed agreement with the independently
selected record at that time. It cannot prove origin, prevent
subsequent replacement, establish durable publication or authorize
consumption. Do not mutate, clean up, repair or replace evidence on
failure.

## Considered Alternatives

- Trust scanner-provided paths or checksums without independent reads:
  rejected because declarations are not actual file evidence.
- Hash only selected SARIF: rejected by complete verbatim retention.
- Write a manifest within the report directory: rejected because it
  changes the original scanner tree.
- Treat a bare checksum as authentication: rejected because simultaneous
  replacement of evidence and its record is not detected.
- Rewrite or redact report contents: rejected because preservation is
  separate from disclosure-guarded provenance.

## Consequences

Later atomic publication and consumer selection can compose complete
inventory verification with independently obtained canonical records.
Each observation reads every file and repeats metadata traversal;
large trees impose I/O cost. Failed observations require reconciliation
under caller-owned protection. Synthetic tests and the checksummed
empirical findings tree exercise local behavior, not distributed
durability or production authorization.

## Compatibility and Migration

No manifest, registry, checkpoint, staging or report hierarchy schema
changes. Existing canonical manifests require actual matching complete
inventory to pass verification. Noncanonical bytes remain parseable by
the pure manifest parser but do not pass this publication-oriented
verifier. No runtime dependency or public generation creation is added.

## Open Questions and Follow-Ups

- #157 owns exclusive manifest placement, atomic publication and safe
  staging reconciliation.
- #160 owns historical generation selection and safe manifest retrieval.
- #175 owns parser-qualified individual SARIF selection.
- Qualify shared-storage behavior and immutable publication under POC D.

## Related Decisions

- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-098](ADR-098-establish-descriptor-relative-verbatim-report-staging.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
