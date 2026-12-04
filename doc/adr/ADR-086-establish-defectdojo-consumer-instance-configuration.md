# ADR-086: Establish DefectDojo Consumer Instance Configuration

Date: 2026-12-04

## Status

Accepted

## Context

ADR-017 establishes declarative configuration and ADR-046 already defines
consumer instance IDs, external credential references and trusted integration
schema collaborators. ADR-027 requires persistent destination bindings and
conservative DefectDojo finding policy; ADR-028 requires scoped credentials
and verified TLS. Task #166 establishes the reference adapter settings before
HTTP requests or installed-version verification.

## Decision Drivers

- Preserve stable destination identity independently of its mutable URL.
- Reuse the current deployment and credential boundaries without vendor
  dependencies in the application core.
- Reject ambiguous or credential-bearing endpoints and unsafe finding policy.
- Support operator-configured deployment prefixes and independent instances.
- Separate lexical validity from authorization and empirical compatibility.

## Decision

Implement an adapter-local closed schema and typed scalar settings projection
in defectdojo_configuration. Reuse the configured consumer ID and external
credential_id in the existing core instance record; neither belongs inside
the vendor configuration. No new core fields or selection mechanisms are
introduced. A trusted collaborator explicitly selects the schema for its
implementation and kind; no vendor lookup is hardcoded in the core.

Require an HTTPS server_url with a DNS/IPv4-style authority and optional
literal deployment prefix, no trailing slash; no userinfo, query, fragment,
encoded components, whitespace, dot segments or unsupported authority forms.
Require an api_path beginning and ending with slash, and distinct literal
import_path and reimport_path relative to that prefix. Operation paths may
have a trailing slash. Compose by concatenation, preserving the base
deployment prefix rather than resolving an absolute path against the origin.
Reject unsupported TLS options. Actual TLS verification, endpoint authorization,
redirect rejection and bounded transport are responsibilities of #167.
No remote I/O is performed by this schema.

Require nonempty bounded product_type and engagement names and a positive
HTTP timeout of at most 300 seconds, aligned with the existing reference
REST timeout bound. The outer plugin invocation deadline remains independent.
Names are desired configuration, not native identities or permission to
adopt existing objects. Multiple instances may share a URL without sharing
identity or authority.

Accept optional minimum_severity from Info, Low, Medium, High and Critical
with Info as the default. Verified and close_old_findings default to false
and accept only false in this initial contract. Explicit true, null,
unsupported values, unknown fields and recognized credential metadata fail
closed. Do not expose automatic context creation, product-wide closure,
external ticket pushes, or insecure TLS switches. Revisit policy extensions
only with evidence and reviewed governance. Actual remote severity filtering,
verification and closure behavior must be established through POC C.

The existing core validator invokes a trusted collaborator on a copy
without altering settings. The adapter parser materializes defaults into
a fresh scalar mapping; the validator wrapper discards that projection.
This preserves current configuration resolution and operator-owned JSON.
Unknown secrets cannot be reliably detected by lexical checks; independently
trusted operator provenance, scope, provider checks and disclosure guards
remain required.

## Considered Alternatives

- Add vendor-specific core fields: rejected because that couples the
  microkernel to one consumer and duplicates existing identity/reference fields.
- Accept arbitrary URL resolution or configurable authentication headers:
  rejected because these expand credential-forwarding and endpoint ambiguity.
- Allow true verification or automatic closure now: rejected because analyst
  disposition and incomplete analyzer observations require empirical safeguards.
- Hardcode the stock API paths and product context: rejected because deployments
  may differ and actual installed API behavior is not yet characterized.

## Consequences

The reference adapter has explicit, deterministic nonsecret settings and
conservative defaults. Strict syntax excludes IPv6 literals, trailing slash
on the base URL and encoded paths in the initial contract; these can be
reconsidered with concrete requirements. Validation does not check endpoint
reachability, certificates, server identity, permissions or API compatibility.
The timeout is an I/O setting, not a complete attempt deadline. Names may
not establish identity, and settings are not authorization.

Offline tests exercise synthetic custom paths, multiple consumer declarations,
missing credential references, invalid endpoints and limits, and disabled
closure/verification. No remote credentials, API requests or mutations are
needed. The existing forge transport is unchanged.

## Compatibility and Migration

Deployment schema version one and generic plugin contracts remain unchanged.
The new schema applies only when explicitly selected for this reference
integration. Earlier examples were illustrative and do not require migration
of existing valid generic consumer records. No additional dependency or
credential provider is introduced.

## Open Questions and Follow-Ups

- Implement the scoped DefectDojo transport in #167 without weakening forge
  read-only guarantees.
- Characterize actual installed API, parser, identity and finding semantics
  in #168 with explicitly authorized POC C evidence.
- Preserve existing binding identity and explicit adoption in later tasks.

## Related Decisions

- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
