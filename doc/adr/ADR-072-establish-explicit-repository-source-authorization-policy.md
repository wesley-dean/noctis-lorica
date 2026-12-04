# ADR-072: Establish Explicit Repository Source Authorization Policy

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 and ADR-031 require explicit scope authorization independent of
remote visibility, exclusions taking precedence, and current authority
checks. ADR-046 defines account namespace allowlists and repository
pattern arrays but deliberately leaves pattern evaluation unspecified.
ADR-071 supplies exact configured scope selection; ADR-060 supplies
immutable source identities and current observed names. Task #144 defines
a reusable pure source-policy predicate before dispatch, inventory
reconciliation, and operational lifecycle guards are implemented.

An account can see repositories the operator has no permission to scan.
A repository can move between namespaces without changing its native ID,
and current policy can narrow after discovery. A valid read credential,
an earlier observation, or a successful source-policy match cannot alone
authorize security analysis, retention, or export.

## Decision Drivers

- Require explicit account and exact namespace boundaries.
- Define deterministic, platform-independent full-path matching.
- Deny unknown eligibility flags and mismatched source identities.
- Give exclusions precedence without implicitly selecting another account.
- Make the same decision reusable at discovery and current-policy checks.

## Decision

Reuse the validated ForgeConfiguration snapshot and OperationContext
from ADR-071. Preserve the deployment policy in the same independently
copied snapshot. The pure predicate accepts the ADR-060 source binding
and metadata, plus explicit observed Boolean fork and private flags.
Require the source installation and namespace to match the context;
when the context identifies a native repository, require that ID to
match exactly. Reject invalid observations, unknown Boolean flags,
disabled deployment or instance, missing accounts, and unlisted
namespaces. Do not interpret a matching namespace as a grant.

Match patterns against the entire canonical namespace/name path using
case-sensitive fnmatchcase semantics restricted to star and question
mark. Star matches zero or more characters and question mark matches
one character; both may match slash. There is no implicit basename
matching, case folding, escape processing, bracket syntax, or special
double-star meaning. A literal star pattern permits any repository
within the exact separately listed namespaces, including nested
namespaces; it never authorizes a namespace by itself. Reject bracket
and backslash syntax, empty slash components, and literal dot or parent
components in configuration validation. Existing bounded text rules
also apply. Reject malformed include and exclude declarations rather
than ignoring an exclusion. Empty include means deny all; empty exclude
adds no denial.

Evaluate exclusions before inclusions, then deployment archive, fork
and private eligibility flags, in that order. Require all applicable
flags to permit the observation; unknown visibility or fork status
cannot be treated as false. Return a fixed reason code for the first
denial or allowed. Codes contain no source metadata or credentials.
An exclusion applies to the explicit account under evaluation; the
predicate never chooses another account or consolidates access.
Overlapping observations and deterministic authorized access selection
remain tasks #146 and #147.

Use current effective configuration and independently current, trusted
observations before consequential work. A successful decision establishes
only this declared source-policy condition. It does not establish
actual endpoint trust, remote membership, source availability, lifecycle,
checkout integrity, permission to retain evidence or consumer export
authority. Callers must independently verify those conditions and obtain
an exact per-attempt grant where needed. Do not treat the returned
decision as a durable capability or cache it across changes.
ADR-031 remains governing for deployment and organizational isolation.

## Considered Alternatives

- Match bare repository names: rejected because names repeat across
  namespaces and would obscure explicit organizational boundaries.
- Case folding or platform-native path globbing: rejected because
  canonical names are opaque and policy must behave consistently.
- Treat slash as a glob barrier: rejected because the existing illustrative
  star includes all repositories in explicitly listed nested namespaces.
  Exact namespace membership remains the mandatory separate boundary.
- Full shell glob grammar, including bracket ranges and escapes: deferred
  to avoid ambiguous or malformed exclusions. Fail closed on unsupported
  syntax instead of silently broadening an include.
- Issue a credential grant or make registry mutations on an allowed
  decision: rejected because source policy is only one authorization
  condition and those operations have separate governance.

## Consequences

Discovery and registry guards share a deterministic source predicate.
Operators can express explicit account and namespace scopes with simple
whole-path globs, including nested paths. Case mismatches are denied;
operators must use the canonical observed spelling. Broad star patterns
can match slashes, so narrow namespace declarations remain essential.
Pattern validation rejects previously shape-valid unsupported syntax.
No runtime authorization or isolation claim follows from synthetic
tests. The caller must refresh observations and account for changes
between a successful check and the actual operation.

## Compatibility and Migration

Version-one deployment shape remains unchanged. Existing documented
examples use supported patterns. Any previously supplied bracket,
escape, or invalid slash-component patterns now fail validation and
must be explicitly rewritten; no silent migration occurs. No registry
or executable protocol schema changes.

## Open Questions and Follow-Ups

- Apply decisions and record exclusions in #145.
- Implement current lifecycle/authorization guard in #130 and authorized
  rename/transfer reconciliation in #124.
- Consolidate overlapping observations and select credentials under
  #146 and #147.
- Validate remote authorization and isolation only through separately
  authorized controlled integration evidence.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-071](ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
