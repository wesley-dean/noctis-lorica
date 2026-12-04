# ADR-071: Establish Typed Forge Configuration and Scoped Selection

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires multiple forge installations and accounts without confusing
identity or authorization. ADR-046 already defines their deployment JSON
shape, uniqueness rules and trusted integration-settings validation. ADR-044
and ADR-047 establish exact operation scopes and per-attempt credential
grants. Task #142 makes those declarations consumable through a typed
application boundary before dispatch or vendor-specific API clients exist.

An installation ID is stable even if its endpoint changes. Two installations
may share a hostname, and account names and native repository IDs can repeat
across installations. An account is an access identity rather than a source
identity. Configuration validity and an exact account match cannot establish
authorization to scan a repository or export evidence.

## Decision Drivers

- Reuse existing validation and operation scope contracts.
- Preserve distinct installation, configured instance and account identities.
- Avoid mutable aliasing between validated declarations and selected settings.
- Keep endpoint schemas and vendor-specific behavior out of the core.
- Prevent implicit account or credential fallback.

## Decision

Define typed JSON-shaped ForgeInstanceSettings and ForgeAccountSettings
and a ForgeConfiguration snapshot in the application core. Validate the
entire copied deployment using the existing ADR-046 validator and its
trusted plugin-settings collaborator, including all instance kinds.
Accept current decoded deployment settings or resolved effective settings.
No new JSON fields, defaults, or normalization are introduced.

Retain forge declarations in document order, including disabled instances.
Expose independent copies for enumeration and explicit selection. The
snapshot does not track later changes to the operator's settings; rebuild
from current effective settings before evaluating authority. The caller must
prevent concurrent mutation while constructing the snapshot.

Select using an existing OperationContext. Require forge kind, exact
deployment ID, configured instance ID, stable installation ID, account ID,
and declared literal namespace. Deny disabled deployment or instance
settings. Reject missing or mismatched references using fixed diagnostics;
no fallback by account name, host, implementation, native ID or available
credential. Return only the matched configured account and instance, as
independent copies. The configured credential ID is a reference; the
existing builder must compare it against an independently authorized grant.
Repeated reference declarations are not newly prohibited: providers and
trusted policy must independently authorize the complete per-attempt scope.

Server and API URLs remain integration-specific settings. The trusted
implementation schema must validate the actual configured endpoints,
including permitted HTTPS forms and absence of credentials; no hardcoded
vendor names, URL derivation or endpoint defaults belong in this boundary.
A schema collaborator accepting arbitrary data is not proof of endpoint
trust. Actual implementation schemas, TLS, remote identity verification,
and authentication remain tasks #138 and #140.

Repository include/exclude matching, capability selection, current
authorization and lifecycle, dispatch, coverage, and access selection across
overlapping observations remain separate. An exact configured namespace
match is a necessary upper boundary, not authorization. No grant is issued,
no secret is obtained, and no network operation occurs here. Preserve
ADR-060 source identity as the pair of installation ID and opaque native ID.

## Considered Alternatives

- Duplicate validation in a second forge schema: rejected because divergence
  could permit ambiguous declarations already forbidden by ADR-046.
- Derive installation identity from hostname or select a default account:
  rejected because endpoints are mutable and accounts are access scopes.
- Put GitHub and Gitea endpoint schemas in the core: rejected because
  integration-specific settings are governed by the trusted implementation
  collaborator and future adapters must not require core changes.
- Return aliases to mutable input or issue grants from a successful match:
  rejected because configuration can change and matching is not authorization.

## Consequences

Dispatch can consume a bounded typed configuration surface and bind an
explicit invocation to a specific credential reference. Revalidation and
copying cost memory proportional to the configuration; the existing loader
bounds file-backed settings. Direct callers remain responsible for finite
decoded JSON. Returned dictionaries are caller-owned, not immutable security
tokens. This is an ordinary programming boundary, not isolation from hostile
code in the interpreter.

Synthetic tests exercise two fictional GitHub and two fictional Gitea
installations, overlapping account and native IDs, identical hosts, scoped
reference matching, disabled settings, invalid endpoint declarations and
mutation independence. They do not establish live adapter compatibility,
actual credential ownership or remote authorization.

## Compatibility and Migration

Deployment schema version one remains unchanged. Existing valid declarations
remain valid, and no registry or plugin-protocol migration is required.

## Open Questions and Follow-Ups

- Implement vendor endpoint schemas and read-only authentication in #138
  and #140.
- Implement explicit repository authorization in #144 and discovery dispatch
  in #143 when prerequisites are complete.
- Verify live integration only in separately authorized environments.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-034](ADR-034-define-initial-integration-scope-and-extension-policy.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
