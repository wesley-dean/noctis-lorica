# ADR-119: Establish Incomplete Scan Diagnostic Preservation

Date: 2026-12-04

## Status

Accepted

## Context

Task #163 composes ADR-098 report staging, ADR-106 empirical analyzer
classification, ADR-115 manifest construction and ADR-117 publication.
ADR-019 requires verbatim retention of available diagnostic evidence;
ADR-026 and ADR-032 prohibit treating incomplete analysis as success.
A process timeout may leave useful original bytes without a trustworthy
response, or may leave a daemon-owned writer running.

## Decision Drivers

- Preserve original available diagnostics without inventing report output.
- Retain independently corroborated analyzer references in partial results.
- Keep primary scanner failure distinct from preservation failure.
- Reject unsafe or unavailable evidence without repair or overwrite.

## Decision

Introduce preserve_incomplete_scan as a trusted application composition.
Accept exact independent storage and generation identities, fresh staging
UUID, original validated request, process-validated partial/failure
response or an actual application invocation failure without trustworthy
response, independently established provenance, and current exact
authority and quiescence guards. Validate request scope and response
correlation before reading or writing evidence. Reject success, conflicting
inputs or malformed supplied response rather than silently downgrade.
Caller independently establishes source/output correspondence, process
correlation, provenance, protected ancestry, stage ownership and former
writer quiescence, including daemon-owned containers. Process exit or
timeout is not proof of quiescence.

Derive only the original megalinter-reports child of the exact request
output root. Require disjoint protected workspace output and storage.
Acquire the ADR-117 report-run lock, check storage and final generation
absence, and safely observe report-root presence or emptiness using
no-follow descriptor-relative access. Missing child beneath an observed
existing parent and observed empty report root have distinct no-output
states. Do not create a synthetic report root, synthetic empty SARIF or
manifest to represent either; an unavailable parent or unsafe object is
a rejection. Reobserve absence/emptiness before releasing the lock.
A real nonempty report tree is staged verbatim, including diagnostics,
hidden files and auxiliary output. Unexpected change or an empty staged
inventory after nonempty observation fails closed.

Construct the canonical manifest using ADR-115 while holding staging
ownership; release that lock before GenerationPublisher.publish acquires
it again. Use independently constructed canonical bytes and digest,
rechecked exact authority and quiescence, exclusive immutable publication
and independent complete inventory verification. Never overwrite,
automatically retry, repair or delete original evidence or staging.
Preserve uncertain publication for explicit ADR-117 reconciliation.

Extend build_staged_manifest to accept explicit None for response only
when trusted composition independently establishes actual invocation
failure without a trustworthy response. This is a local input contract,
not a fabricated scanner protocol response. As with a valid failure/null
response, record failure, unknown execution and unknown analyzer coverage,
null findings and SARIF support, and no claimed analyzer references.
Required actual image/configuration and source provenance still apply;
missing required provenance rejects publication. Do not infer coverage
from files or treat absent reports as findings remediation.

For a process-validated partial response preserve original correlated
coverage and references under ADR-115, including independently complete
analyzers, without promoting the overall scan. Missing declared artifacts
or unsafe objects reject the generation, not silently strip references
or selectively copy the tree. ADR-116 and later consumption policy still
govern candidate qualification, authorization and actual delivery.

Return immutable DiagnosticPreservation with exact generation/stage
identity, original partial/failure outcome, fixed primary diagnostic code,
separate preservation state and optional verified manifest. Normalize
invocation failures using ADR-049, never raw exception text. Preservation
states are published, no_report_root, empty_report_root, rejected and
indeterminate. Only published returns a manifest; every result remains
incomplete. Rejected does not establish failure containment and
indeterminate requires reconciliation. No automatic retry or continuation
authorization follows either. The caller must preserve both outcomes in
durable checkpoints, apply ADR-100 continuation and ADR-101 aggregation,
and record independently valid work without masking required failure.
Durable integration and per-project outcomes belong to #165.

## Considered Alternatives

- Fabricate empty SARIF or a successful response after timeout: rejected
  because missing evidence is not complete zero findings.
- Preserve only safe subsets of an unsafe tree: rejected because it
  breaks the complete original inventory and can conceal loss.
- Treat successful publication as successful scanning: rejected because
  observation and preservation are distinct required work.
- Always publish a generation without output or actual provenance:
  rejected because it invents evidence. Retain safe outcome metadata
  through the separate checkpoint boundary.
- Retry uncertain publication automatically: rejected by ADR-117.

## Consequences

Trusted callers can retain failed-but-useful evidence with explicit
unknown or partial coverage. Preserved evidence remains sensitive;
no raw output or arbitrary errors are emitted. Full-tree copying and
verification incur I/O cost. No-output and rejected attempts require
durable outcome recording by the later integration; this return alone
is not durable failure audit evidence. Shared storage, daemon isolation
and actual integration remain subject to empirical qualification.

## Compatibility and Migration

No manifest, registry, scanner protocol or checkpoint schema changes.
The existing manifest builder accepts a new explicit absent-response
case; existing byte-response callers retain their behavior. No external
dependency, operational CLI, scanner launch or delivery is introduced.

## Related Decisions

- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-049](ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
- [ADR-098](ADR-098-establish-descriptor-relative-verbatim-report-staging.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
- [ADR-116](ADR-116-establish-bounded-individual-sarif-selection.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
