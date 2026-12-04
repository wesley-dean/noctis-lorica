# ADR-077: Establish Normalized GitHub Discovery and Revision Observations

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires forge-scoped opaque native IDs, explicit namespaces and
partial coverage. ADR-044 defines the normalized executable protocol.
ADR-072 separates repository policy from visibility. ADR-076 supplies a
read-only authenticated GitHub REST transport. Task #139 composes that
transport into a reference executable for discovery and revision resolution.
Checkout, durable inventory and dispatch are governed separately.

## Decision Drivers

- Preserve exact native repository identity and safe observed metadata.
- Never broaden the requested namespace or equate visibility with authority.
- Distinguish confirmed empty repositories from unavailable revisions.
- Preserve independently valid observations without claiming complete work.
- Keep vendor API fields and behavior within the reference adapter.

## Decision

Use the existing scoped GitHub transport, with its configured endpoint,
login and native account ID checks. The trusted application composition
must independently select and authorize the exact account and namespace
before invoking the executable. GitHub supports a single namespace
component; nested scopes remain supported by the core for future adapters
but are rejected here. Enumerate the authenticated user's exact canonical
login using the owner-filtered authenticated repository endpoint. For
other namespaces require an exact matching Organization identity from
the user lookup, then enumerate that organization's repositories. Do not
fall back to public-user listing or broad account enumeration. Actual
organization membership and token completeness remain independent evidence.

Normalize positive integral REST repository IDs directly to decimal
strings (up to 64 digits), with no float or common-envelope numeric
conversion. Require exact owner, basename, full name and clone URL under
the configured server base. Require explicit archived, fork and private
flags and recognized visibility; treat internal visibility as nonpublic.
Reject inconsistent fields, unsafe URLs and records outside the requested
namespace. Use the existing forge observation validator. The echoed scope
identifies the access reference; it is not a grant. The core applies
current include/exclude and deployment eligibility policy before using
observations. Task #145 records restrictions/exclusions; this task does
not extend the integration-specific request schema with core policy.

Observe default-branch revisions through the documented repository and
branch-list endpoints. Check the repository's exact normalized metadata
before and after branch reads; any observable identity or metadata change
invalidates that observation. Require exact branch-name equality and
nonzero full SHA-1 commit OID. An observed matching branch can stop the
branch listing; otherwise only a normally exhausted empty branch listing
establishes empty. Missing default branch, unavailable branch, HTTP
failure, unsupported metadata or partial paging cannot establish emptiness.
A nonempty listing without the default branch remains unresolved.
Explicit revision requests must match the requested clone URL, native ID
and current default branch; unresolved requests fail, never fall back.
These checks do not provide a transactional remote snapshot or Git object
verification; exact checkout remains separate.

Retain independently validated unresolved listing metadata after a failed
revision read, with partial coverage; discard detected changed repository
observations. Invalid rows or failed pages make the overall result partial.
Duplicate normalized native IDs or canonical paths invalidate the entire
ambiguous response. Bound normalized results to 10,000 records and the
common response size; exceeding either produces partial coverage.
Successful complete empty repository enumeration is distinct from an
empty partial result. No automatic retry or additional credential selection.

Provide a console entry point and an example operator-installed manifest
advertising only discover_repositories and resolve_revision. Validate
the original request and correlated response with existing protocol
parsers and disclosure guards. Read bounded stdin and emit one response;
success exits zero, partial/failure exits one. Malformed input that cannot
produce a trustworthy response exits one without raw exception output.
No automatic installation, checkout, remote mutation or core hardcoding.

## Considered Alternatives

- Broad authenticated enumeration or public-user fallback: rejected because
  it could exceed explicit namespace boundaries or misreport coverage.
- Infer empty from a missing default branch or HTTP conflict/not-found:
  rejected because those observations do not establish emptiness.
- Trust path alone or follow a rename implicitly: rejected because a
  recreated path may represent a different repository.
- Persist raw API responses or expose vendor fields in the wire contract:
  rejected because they are sensitive, unstable and not normalized evidence.

## Consequences

The adapter can emit bounded normalized discovery and revision responses.
Repeated metadata and branch checks consume API requests; rate-limit
failures remain explicit. Strict transport path/filter pagination and
canonical spelling can reject otherwise valid server responses; live
compatibility must be assessed rather than assumed. Current policy,
actual repository visibility completeness, permission scope, retained
evidence, executable installation trust and exact checkout remain
independently governed. The pre/post identity check cannot eliminate
remote races, including an intervening change and reversal.

## Compatibility and Migration

No common protocol or registry version changes. The new executable
advertises only implemented capabilities. Operators must install it
under an independently trusted plugin root, using a compatible package
and interpreter. GHES compatibility remains deferred.

## Open Questions and Follow-Ups

- Verify authorized GitHub.com personal/organization behavior, branch
  enumeration, pagination URL forms and visibility under controlled POCs.
- Integrate dispatch, policy exclusion recording, deduplication and
  durable coverage in the subsequent approved tasks.
- Implement exact checkout separately in #149.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-076](ADR-076-establish-read-only-github-rest-transport.md)
