# ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 7; 8.1, and its section 17 decision 009 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner has multiple GitHub accounts and organizations, plus Gitea installations and potential future enterprise/GitLab contexts. Accounts may see overlapping repositories. Visibility is not permission to scan or export security evidence, and IDs from separate installations can coincide.

## Decision Drivers

- Normalize repository identity and metadata across forge types.
- Explicit account and namespace authorization with deterministic deduplication.
- Incomplete discovery must not masquerade as an empty inventory.

## Decision

- Support GitHub.com and Gitea through common forge capability contracts with configurable stable installation IDs, server/API URLs, multiple accounts and explicit authorized namespaces. Model namespaces without requiring one-level organizations.
- Normalize native repository IDs as opaque strings scoped to the forge instance; GitHub REST repository ID and Gitea native ID are initial choices. Retain safe clone URL, canonical path, branch/revision, eligibility attributes and permitted access references.
- Apply explicit namespace and repository filters with exclusions taking precedence; select credentials deterministically from authorized access references. Consolidate overlapping visibility into one source/project/scan, never by account or bare name.
- Handle pagination, rate limits and account/namespace coverage explicitly. Continue trustworthy authorized discoveries through partial failure; never turn an absence or lost access into automatic deletion or reactivation.

## Considered Alternatives

- One account per forge or scanning all organizations visible to a token was rejected because actual visibility overlaps and authorization differs.
- Path-keyed identity or global unscoped numeric IDs were rejected because renames, recreation, transfers and distinct installations break those assumptions.

## Consequences

### Positive and expected outcome

New authorized repositories can be discovered without manual setup; metadata is usable across forge types.

### Costs and risks

Adapter behavior, pagination, identity stability and scope semantics require controlled integration validation. Duplicate access must be coordinated.

## Compatibility and Migration

Configurable endpoints make enterprise validation possible but do not establish GHES or GitLab compatibility. Installation migrations and ID reuse require explicit reconciliation; existing internal UUIDs and historical bindings remain governed separately.

## Open Questions and Follow-Ups

Demonstrate real authorized GitHub.com and Gitea behavior, multi-account deduplication, exclusion precedence, empty repositories, paging failures, and incomplete discovery. Final glob and account-selection semantics remain to be specified.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-034: Define Initial Integration Scope and Extension Policy](ADR-034-define-initial-integration-scope-and-extension-policy.md)
