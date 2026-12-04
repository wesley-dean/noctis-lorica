# ADR-084: Negotiate Page Evidence and Aggregate Discovery Coverage

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010, ADR-026 and ADR-033 require explicit coverage and operational
failure when required discovery is incomplete. ADR-043 and ADR-044 define
closed version-one common and forge envelopes. ADR-080 and ADR-081 preserve
scoped admitted observations and exclusion counts, but version-one
discovery reports only complete/partial namespace coverage and fixed
failure codes. Task #150 requires account, namespace and page evidence.
The core cannot reconstruct page boundaries from normalized rows.

## Decision Drivers

- Preserve compatibility with existing version-one executable plugins.
- Report observed inventory-page evidence without retaining rejected identities.
- Distinguish complete empty, filtered, partial, failed, excluded and missing
  scopes and do not invent evidence.
- Keep vendor-specific pagination implementation inside adapters.

## Decision

Extend ADR-044's discovery payload with an explicitly negotiated optional
feature, discovery_pages_v1. The existing manifest capability array advertises
this additional feature token, not a callable operation. A compatible core
requests coverage_detail equal to pages-v1 only when the selected pinned
manifest advertises the feature. The runner checks that capability before
invocation. Without negotiation the original closed scope-only request and
three-field result remain unchanged. With negotiation the success or partial
result requires exactly one additional page_evidence member. Unsupported
detail values, unsolicited evidence and missing requested evidence fail
validation. Common envelope, error vocabulary, operation names, version
and failure-null-result semantics remain unchanged. This is an explicitly
negotiated payload extension, not an unnegotiated incompatible version-one
change. Older cores do not request it; older plugins need not advertise it.

Evidence records authentication (verified or failed), enumeration (complete,
incomplete or not_started), a fixed reason, and an ordered bounded array of
repository-list pages. Each page records sequential one-based position,
received/failed/not_attempted outcome, received row count or null, and a
fixed reason. Record a received page only after the existing transport
validates it. Normal iterator exhaustion establishes completed enumeration.
A terminal failed position denotes a failed next-page observation, not
necessarily an HTTP call; pagination bound exhaustion is not_attempted.
The page list covers inventory enumeration, not per-repository branch
pagination or HTTP traffic logs. Revision and normalization failures still
make the namespace incomplete. No raw URLs, repository identities, headers,
credentials, remote messages or per-row denial metadata appear in page
evidence. At most 1000 received pages and one terminal incomplete position
are permitted, with the existing common byte bound; reserve response space
for evidence. No retries or remote authority expansion occur.

For negotiated attempts with a known authentication or namespace-read failure
before enumeration, a correlated empty partial result can report that
stage and fixed reason, never successful empty coverage. The dispatcher
classifies not_started evidence as a failed required scope. Malformed input,
unexpected internal failures or ambiguous identity failures may still return
a null failure or no trustworthy response; no individual pages are inferred.
Legacy plugins retain the original behavior. Preserve common fixed error
codes and validated page evidence on the admitted dispatch attempt,
independently of admitted row count and policy exclusions.

Provide a pure coverage summary over the effective configuration used for
dispatch and its trusted admitted results. Group every expected configured
instance, stable installation, account and literal namespace in declaration
order. Missing attempts are explicitly incomplete. Reject duplicate request
or scope identities, extra scopes and mixed deployments. Distinguish complete
empty (reported complete with zero observed rows and no exclusions), complete,
partial, failed, excluded and missing. An expected policy exclusion is not a
failed attempt; retention denial or partial page evidence cannot be made
complete by filtering. Unknown legacy page evidence stays absent, not zero.
Complete legacy namespace outcomes remain valid adapter declarations,
not independent proof of remote coverage. Preserve original admitted source
observations independently; do not deduplicate coverage across accounts.
Incomplete required scope makes its account and aggregate incomplete.
Counts and scopes are protected administrative data; no registry mutation,
durable publication, run checkpoint, notification or export is introduced.

## Considered Alternatives

- Infer page count from repository count: rejected because provider page
  limits, filtering, duplicate records and failed pages make that inference
  unsound.
- Add an unconditional version-one result field: rejected because existing
  strict readers would fail.
- Introduce a new common envelope version for every plugin: unnecessary
  for a capability-negotiated forge payload extension.
- Treat failed or missing coverage as empty: rejected under ADR-026.
- Persist raw REST traces: rejected because of confidentiality and scope.

## Consequences

The reference adapters report bounded page-level evidence when explicitly
requested; other plugins can continue using the original wire shape.
Manifest capability claims and correlated results do not establish actual
remote permission or completeness. Page evidence is intentionally about
repository listing, not all underlying revision requests. Failure-null
responses can lack page detail; the absence is explicitly unknown.
Existing caller/provider trust and isolation obligations remain.

## Compatibility and Migration

No common protocol version, registry or deployment schema change.
Update reference executables and their operator-installed manifests
together when enabling the feature. Old manifests continue to request the
legacy payload. Existing discovery results add optional page evidence and
fixed error codes with empty defaults. No dependency is introduced.

## Open Questions and Follow-Ups

- #151 integrates coverage with durable inventory and final run outcomes.
- Validate representative actual forge pagination and permission behavior
  through separately authorized integration tests.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-080](ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
- [ADR-081](ADR-081-enforce-discovery-restrictions-before-inventory-admission.md)
