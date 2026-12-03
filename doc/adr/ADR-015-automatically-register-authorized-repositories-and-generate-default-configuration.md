# ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 9.1; 9.2; 8.2, and its section 17 decision 014 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner wants a newly authorized GitHub repository to become visible in DefectDojo without manual per-repository configuration. Discovery alone does not establish authorization. Registration must survive a crash between durable registry creation and generation of the editable project settings.

## Decision Drivers

- Automatic onboarding inside expressly authorized scopes.
- Durable identities, inherited defaults, and preservation of operator edits.
- Recoverable initialization without duplicate or reactivated projects.

## Decision

- For a genuinely unknown eligible forge-scoped native ID, coordinate registration, allocate a UUID and persistent name, and create the minimal editable UUID-keyed configuration once. Use inherited defaults or explicit empty overrides rather than freezing concrete deployment values.
- Do not overwrite existing project configuration during discovery. Existing active projects update observed metadata; archived and deleted records remain excluded. A disabled deployment or revoked authorization cannot be bypassed by generated project settings.
- Make interrupted registration recoverable: reconcile partially created registry/config records against their durable identity before retry, never allocate a fresh UUID on every failure. Treat mapping conflict and ambiguous state as explicit failures requiring reconciliation.
- Allow authorized new projects to proceed to scanning and identity-safe DD provisioning without manually creating destination objects. Registry and configuration authority remain separate.

## Considered Alternatives

- Manual registration was rejected because it recreates the operator's portfolio maintenance burden.
- Generating a full copy of current defaults on each discovery would overwrite user changes and prevent future inheritance. Blind reinitialization after crashes risks duplicate identity.

## Consequences

### Positive and expected outcome

The authorized portfolio can expand without per-repository onboarding steps.

### Costs and risks

Multi-file initialization requires an explicit recoverable protocol; remote provisioning is separately indeterminate and must not be treated as one local transaction.

## Compatibility and Migration

Generated settings become operator-owned once created. Later schema changes require explicit compatible migration, not overwriting operator edits. No existing production configuration migration is implied.

## Open Questions and Follow-Ups

Demonstrate new repository discovery through DD findings, repeated discovery, interrupted initialization on both sides of the registry/config write, later default changes, preserved overrides and inactive tombstones. Exact transaction/recovery mechanism remains open.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
