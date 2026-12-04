# ADR-083: Select Current Authorized Checkout Access Deterministically

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires deterministic access selection for overlapping repository
visibility. ADR-028 and ADR-031 prohibit credential fallback that expands
authorization. ADR-071 supplies exact configured scope selection, ADR-072
supplies declared source policy, ADR-074 supplies current project work
eligibility, and ADR-082 retains independently admitted access references.
Task #147 selects a reference for one intended checkout, not a credential
value or execution authorization.

## Decision Drivers

- Respect explicit operator account preference without broadening access.
- Recheck current declared restrictions and independently current authority.
- Preserve exact source identity and revision evidence.
- Resolve secrets only through the existing per-attempt provider boundary.

## Decision

Provide select_checkout_access over current effective ForgeConfiguration,
a trusted consistent ConsolidatedSource, a fresh intended checkout request
identifier, and a mandatory independent authority collaborator. Require
resolved normalized revision evidence and valid, distinct discovery
contexts from the same deployment, stable installation and exact namespace.
Never infer access from a new account declaration, host, path or native ID
alone.

Use the current configured account array order within the stable source
installation as default preference. Consider only accounts having an
admitted discovery reference for the exact configured instance. An optional
explicit installation-local account ID restricts selection to that account.
An absent, revoked or denied override fails without fallback. No schema
field or ambient default is introduced; the caller supplies the override.

Construct the exact intended checkout OperationContext for each candidate,
including native ID and fresh request ID. Reapply ADR-072 and ADR-071 to
current effective settings. Denied declared scope is not a candidate.
Pass the proposed checkout context, immutable consolidated evidence,
independent copy of the selected settings and current credential reference
to the trusted authority collaborator. It must independently verify current
endpoint, source identity and evidence, account, checkout operation and
credential authority, including known revocation or unavailability.
Only exactly True permits selection. Explicit False denies the candidate;
without an override, consider the next independently admitted candidate.
An exception or non-Boolean decision is unavailable authority and stops
selection. Never probe credentials merely to discover which token works.

Return only the selected exact context and external credential reference,
or a fixed non-reflecting failure. No credential value, reusable grant,
remote invocation or automatic retry occurs. Current credential rotation
may change the reference only if the current exact reference is independently
authorized. The caller must still run ADR-074 current registry/lifecycle
eligibility and independently authorize the complete checkout request,
including revision, workspace and endpoint, before invocation. The existing
runner must obtain a fresh exact grant and resolve the current secret.
Selection is neither proof of remote permissions nor a durable capability.
A later invocation failure requires a newly authorized attempt, not implicit
provider fallback.

## Considered Alternatives

- Lexical account order: rejected because it ignores configured operator
  preference.
- First successful token: rejected because availability is not authority.
- Silent override fallback: rejected because it contradicts explicit
  account choice.
- Return an already resolved credential or grant: rejected because current
  full request, lifecycle and provider checks belong to invocation.
- Continue after uncertain authorization: rejected because an unavailable
  trusted authority cannot be assumed to have denied only one account.

## Consequences

Consistent sources have predictable account preference and explicit
override behavior. A known denied candidate may be bypassed only in favor
of another independently admitted and currently authorized candidate.
Uncertain authority stops selection; a missing revision cannot produce a
checkout reference. Configuration changes affect subsequent selections,
not previously issued capabilities. Live permission, provider usability,
current lifecycle and exact checkout remain separate verification boundaries.

## Compatibility and Migration

No registry, deployment or wire schema change. The optional override is
an explicit use-case argument. No new dependency, provider or plugin
capability is introduced.

## Open Questions and Follow-Ups

- #148 integrates current registry reconciliation.
- #149 implements exact revision checkout with fresh invocation authority.
- Validate live rotation, revocation and least-privilege behavior in POC E.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-071](ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-082](ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
