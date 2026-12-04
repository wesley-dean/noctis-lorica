# ADR-087: Establish Scoped DefectDojo HTTP Transport

Date: 2026-12-04

## Status

Accepted

## Context

Task #167 supplies a bounded HTTP client after ADR-086 settings validation.
ADR-023 requires distinguishing acceptance from confirmed remote completion
and reconciling indeterminate mutations. ADR-028 and ADR-047 require scoped
credentials and independent authority. ADR-076 and ADR-078 provide read-only
forge transports whose guarantees must remain intact.

## Decision Drivers

- Bind the selected credential to an explicit authorized HTTPS origin and
  exact method/path scope without ambient credential or proxy fallback.
- Preserve conservative mutation ambiguity and prohibit automatic retry.
- Bound response decoding and pagination without reflecting sensitive data.
- Avoid vendor-specific transport dependencies in the application core.
- Leave installed-version behavior to authorized empirical characterization.

## Decision

Create a separate adapter-local client using the standard library.
Require current validated ADR-086 settings, an explicitly supplied scoped
child environment and a nonempty exact GET/POST method/path allowlist.
The trusted caller must independently authorize destination, method, path,
filters, payload and current operation. A local allowlist is a consistency
check, not authority; provider enforcement and current eligibility remain
independent. No remote identity endpoint is assumed. Require the existing
single NOCTIS_CREDENTIAL field, with bounded ASCII header-safe syntax, and
reject recognized credential disclosure in settings, scope, query, JSON
request or decoded response. Do not serialize clients or log raw responses.

Construct literal same-origin targets preserving deployment and API
prefixes. Use standard TLS certificate and hostname verification, the
configured socket timeout, no proxy discovery or redirects, and candidate
Token authentication. The outer invocation deadline is still required.
No automatic retries or account fallback. Once rate-limited, the client
stops making requests. Use bounded JSON object POST only for explicitly
selected mutations; multipart SARIF upload is not introduced in this task.

Bound request and response JSON to 8 MiB, validate response framing and
media type, reject duplicate members and nonfinite numbers, and use
ADR-058 disclosure checks. Error bodies are never interpreted or exposed.
Diagnostics contain fixed local categories and optional observed status,
not remote messages, headers, URLs or credentials. Guarded successful
payloads are transient evidence, not semantic validation or permission
to persist arbitrary remote data.

GET requires a guarded 200 object. POST accepts guarded 200, 201, 202
or empty 204 as AcceptedSubmission, never verified completion. Observed
4xx except 408 are HTTP rejection, not proof that remote state did not
change. Attempted mutations with 408, redirects, 5xx, transport failure
or invalid success evidence are indeterminate. Failures before request
attempt are local failures. Preserve ambiguity instead of blindly retrying.
The caller owns durable intent, remote reconciliation and freshness.

Support an initial candidate DRF limit/offset pagination contract:
require count, next, previous and results, fixed 100-item pages and at most
1000 pages (a caller may narrow the bound). Reconstruct each request and
verify the next link's exact origin, path and query; never follow it.
Require consistent count, full nonterminal pages, sequential offsets and
exact terminal count. The caller must exhaust the iterator and cannot
infer consistent snapshot isolation from count alone. Different installed
pagination behavior fails closed pending POC C evidence.

## Considered Alternatives

- Extend the shared read-only forge class to accept mutations: rejected
  because this weakens its security contract and couples unrelated APIs.
- Treat successful status as completed import or retry on timeout:
  rejected because remote effects may occur before response or checkpoint.
- Follow remote links or redirects directly: rejected to prevent scope
  expansion, credential forwarding and unbounded traversal.
- Assume multipart or installed API semantics from documentation:
  rejected pending authorized evidence and a governed artifact boundary.

## Consequences

Later tasks can compose a bounded GET and JSON mutation transport without
implementing provisioning or import policy. Strict page size and link
validation may reject deployments with different DRF behavior. Socket
timeouts are not whole-operation deadlines. The token scheme, API
permissions, actual pagination and mutation semantics are unverified.
Synthetic tests exercise transport classification, redaction, response
framing, TLS configuration and scoped requests; no API calls are made.

## Compatibility and Migration

No core or forge transport changes, schema migration or new runtime
dependencies. This introduces an adapter-local Python interface only.
Multipart, installed-version compatibility, and any necessary pagination
extensions require separately reviewed work.

## Open Questions and Follow-Ups

- POC C in #168 must establish actual API behavior in an explicitly
  authorized disposable context.
- Product occupancy, identity and explicit adoption remain #169 and #171.
- Durable intent and reconciliation are separate later tasks.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-076](ADR-076-establish-read-only-github-rest-transport.md)
- [ADR-078](ADR-078-establish-read-only-gitea-rest-transport.md)
- [ADR-086](ADR-086-establish-defectdojo-consumer-instance-configuration.md)
