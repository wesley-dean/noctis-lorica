# ADR-076: Establish Read-Only GitHub REST Transport

Date: 2026-12-04

## Status

Accepted

## Context

ADR-008 and ADR-009 keep integration behavior behind executable plugin
boundaries. ADR-010 requires configurable forge endpoints, authenticated
account discovery and explicit pagination coverage. ADR-028, ADR-031 and
ADR-058 require scoped credentials, verified TLS, independent authorization
and safe diagnostics. Task #138 implements the GitHub-specific transport
used by the subsequent repository normalization task (#139). The transport
is not an installed executable plugin or a discovery orchestration phase.

The deployment account ID is distinct from the authenticated remote user.
A valid token may belong to another account. A server-provided redirect
or pagination URL may change host, path, query scope or credentials.

## Decision Drivers

- No source mutation, ambient credential fallback or cross-origin forwarding.
- Explicit endpoint, account and pagination configuration with bounded reads.
- Fixed diagnostics and independent authorization before source observation.
- No vendor-specific dispatch in the application core or new dependencies.

## Decision

Provide a standard-library GitHub REST client in the reference adapter
package. The closed integration configuration requires server_url, api_url,
account_identities, timeout_seconds and max_pages. The two HTTPS bases are
explicit, not derived from one another. Account identities map configured
account IDs to the exact expected canonical login and positive decimal REST
user ID string. Both must match GET /user before any ordinary API reads.
The native user ID is not a project or repository ID. Account renames
require an explicit configuration update. The operator independently
approves the endpoints, configured account mapping and read-only token
permissions; lexical validation and identity matching do not prove remote
permission scope. The caller selects the account using ADR-071 and supplies
only its already injected NOCTIS_CREDENTIAL. No ambient token search or
fallback is permitted.

Use http.client.HTTPSConnection and a client TLS context with default
trusted CA certificates and hostname verification. Send only GET requests,
with the credential in the Authorization header, never in request URLs or
arguments. Pin the 2022-11-28 REST API version, subject to authorized live
compatibility verification. Do not follow redirects, discover environment
proxies, disable TLS verification or enable wire debugging. Bound each
socket wait to the configured 1–300 seconds; the executable invocation
runner must separately enforce the whole-attempt deadline. The trusted
operator controls the runner's trust store and network egress.

Read identity-encoded JSON only, bounded to 8 MiB per response. Reject
duplicate JSON members, nonfinite constants, ambiguous framing, incomplete
declared content length and recognized credential disclosures. Apply the
existing ADR-058 guard to settings, request components and decoded results
using only the selected current credential. Raw API data is adapter-local,
not normalized evidence, and must not be logged or persisted by callers.
Diagnostics contain fixed error codes, not remote text, URLs or secrets.

The client exposes literal API-relative paths and explicit nonsecret query
parameters to trusted adapter code. It does not itself authorize repository
routes: later discovery composition must enforce the current namespace and
repository policy before observation or persistence. Use the pagination
iterator for list endpoints; it owns page and per_page (100), limits pages
to the configured 1–1000, and yields only bounded arrays of JSON objects.
Validate Link syntax and require the next URL to preserve the configured
HTTPS authority, exact API path, all fixed query parameters and the next
sequential page. Reconstruct the request from those trusted components;
never forward the raw Link URL. Ignore other recognized relations. Reject
unsupported pagination styles and changed paths rather than silently
reporting complete coverage. Only normal iterator exhaustion establishes
paging completion. A subsequent error makes the sequence incomplete;
already validated pages are not proof of complete namespace coverage.

Classify unauthorized, forbidden, missing, rate-limited, server, redirect,
transport, TLS, timeout and malformed-response failures. Recognize 429 and
403 with rate-limit headers; an unmarked 403 remains a forbidden failure.
Stop further requests when the remaining quota is zero. No automatic
retry or sleep occurs; recovery belongs to separately authorized attempts,
with operator policy respecting rate-limit backoff. A non-success response
must never become an empty successful inventory.

## Considered Alternatives

- Use a third-party HTTP library: deferred because the existing standard
  library supports the bounded transport without a new dependency.
- Use a default API hostname or infer the account from the token: rejected
  because deployments may use different endpoints and access identities.
- Follow redirects and pagination links directly: rejected because this
  can broaden scope and forward credentials to an unintended target.
- Treat a response without complete pagination as an empty inventory:
  rejected because it obscures incomplete required work.
- Implement discovery policy, revision normalization and executable dispatch
  in this task: rejected to preserve the approved task boundary.

## Consequences

The next GitHub adapter task can compose this client without exposing
vendor-specific configuration to core dispatch. Explicit account identity
validation may require updating login metadata after a remote rename.
The narrow URL/pagination contract deliberately rejects some otherwise
valid REST endpoint styles; extend only with reviewed compatibility
evidence. Per-socket timeouts are not a total deadline, and the caller must
provide trusted endpoint authorization, current policy and invocation
isolation. Fixture tests establish local transport decisions, not actual
GitHub.com behavior or token permissions.

## Compatibility and Migration

No deployment, registry or wire-envelope version changes. The GitHub
integration-specific schema is new; existing fictional deployment examples
remain examples, not production adapter configuration. Actual GHES
compatibility and alternative API versions are outside the current MVP.

## Open Questions and Follow-Ups

- #139 implements normalized personal/organization discovery, revision
  evidence and executable plugin composition.
- Verify real authorized GitHub.com authentication, namespace coverage,
  pagination and permission behavior in separately approved integration
  tests.
- Integrate current source policy, credentials, runtime deadline and
  partial coverage reporting when dispatch is implemented.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-034](ADR-034-define-initial-integration-scope-and-extension-policy.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-071](ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
