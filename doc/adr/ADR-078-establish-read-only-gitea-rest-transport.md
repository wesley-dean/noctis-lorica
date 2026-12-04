# ADR-078: Establish Read-Only Gitea REST Transport

Date: 2026-12-04

## Status

Accepted

## Context

Task #140 requires a scoped read-only Gitea REST client under ADR-010,
ADR-028, ADR-031 and ADR-071. ADR-076 already establishes the GitHub
transport's strict HTTPS, credential, identity, request and response
boundaries. Gitea documents different authentication and pagination
parameters, configurable server-side page limits and a total-count
response header. Copying the existing transport would create divergent
security-sensitive implementations.

## Decision Drivers

- Keep vendor authentication and pagination behavior adapter-local.
- Preserve the verified TLS, bounded response and disclosure protections.
- Support explicit self-hosted HTTPS server and API prefixes.
- Do not confuse partial pagination with complete discovery.
- Preserve existing GitHub behavior and public adapter interfaces.

## Decision

Extract the ADR-076 common HTTPS request, response and exact account
verification mechanisms into an adapter-local ReadOnlyRestClient base.
Neither the application core nor a vendor-specific adapter selects or
dispatches another vendor. Each adapter supplies its own settings validator,
authorization scheme, Accept and fixed headers, error subclass, and pagination
implementation. Existing GitHub public interfaces remain unchanged; its
tests patch the actual shared HTTPS boundary. Preserve all prior bounds,
no redirects or proxy discovery, verified TLS, fixed errors, no retry,
and selected-credential-only behavior. Reject sudo query parameters and
ambiguous duplicate total-count headers at the shared boundary as
additional defense in depth. No impersonation headers are supplied.

Use Gitea's documented Authorization token header, JSON media type, and
GET /user login and native user ID verification. The operator provides
explicit, separately authorized server_url and api_url, account_identities,
timeout_seconds and max_pages. A deployment behind a reverse proxy may
use nondefault HTTPS ports and API path prefixes. Do not derive or
discover either endpoint or accept ambient credentials. The local login
grammar permits ASCII alphanumeric, underscore, dot and hyphen within
the documented adapter bounds; remote identity must still match exactly.
The operator independently verifies token permissions and deployment trust.

Use Gitea page and limit query parameters, beginning at page one with
requested limit 50. The server can cap the effective page size. Reject
caller-controlled page, limit, per_page and sudo parameters; reject
credential-shaped query fields under the existing disclosure guard.
Validate next links using the exact approved origin, path and fixed
filters plus the next sequential page. Never forward a server URL.

When X-Total-Count is present, require a nonnegative decimal count of
at most twelve digits, consistent presence and value across pages,
and agreement between cumulative row count and the presence of the
next link. Reject an empty nonterminal page. Complete only on an exact
count match. When no count is present, probe sequentially until an empty
page with no next link, even after a short nonempty page or absent Link.
The configured page limit bounds those probes. A nonempty page without
count and without next does not by itself prove completion. Validate
each page before yielding, and only normal iterator exhaustion establishes
completion. Incomplete pagination must remain a failed attempt; previously
yielded rows do not establish complete coverage. The normalization layer
must independently reject duplicate or inconsistent identities. Counts
are remote declarations, not proof of a stable snapshot.

Use existing timeout, transport, authentication, forbidden, missing,
redirect, server and rate-limit classifications. Stop on 429 or explicit
rate-limit evidence; never sleep or retry automatically. No remote
mutation, write endpoint, token creation, alternate credentials or
administrative impersonation is introduced. The trusted caller must
authorize the actual read route and enforce the whole-attempt deadline.

## Considered Alternatives

- Duplicate the GitHub HTTP implementation: rejected because later
  security corrections would have to be applied independently.
- Inherit directly from the GitHub adapter: rejected because Gitea is
  independent and must not depend on GitHub headers or semantics.
- Infer completion from a short page or missing Link: rejected because
  server-side caps and incomplete metadata can hide further rows.
- Use arbitrary remote pagination URLs: rejected because changed
  destinations or filters could broaden authority or expose credentials.

## Consequences

Two reference transports share the same transport and identity safeguards
while retaining explicit vendor behavior. Gitea's strict count consistency
may report incomplete coverage during concurrent changes or on endpoints
with inconsistent headers; no automatic fallback relaxes the contract.
An additional empty-page probe may be necessary, consuming a page and
API request. Synthetic tests cover both clients but cannot establish
remote permission, actual server compatibility or account completeness.
The transport neither normalizes repository data nor constitutes an
installed Gitea executable plugin.

## Compatibility and Migration

No deployment, registry or wire protocol schema version changes. GitHub's
existing settings and adapter imports are retained. Gitea introduces an
integration-specific schema, not a new core configuration field.
The additional sudo and duplicate-header restrictions fail closed.
No new dependencies are introduced.

## Open Questions and Follow-Ups

- #141 implements normalized Gitea discovery and executable composition.
- Verify authenticated Gitea behavior on an explicitly authorized
  representative self-hosted installation before acceptance.
- Integrate current policy, dispatch and durable coverage separately.

## References

- [Gitea API usage](https://docs.gitea.com/1.26/development/api-usage/)
- [Gitea API reference](https://docs.gitea.com/api/)

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-071](ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
- [ADR-076](ADR-076-establish-read-only-github-rest-transport.md)
