# ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 8.1; 7.2, and its section 17 decision 011 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Earlier design proposals identified projects by slug or repository path. The owner noted that GitHub native IDs can survive renames, then proposed independent application-generated GUIDs. Native IDs are useful external evidence but not sufficient as global or lifelong application keys: installations can share numeric values, migrations can change them, and a recreated name may represent different source.

## Decision Drivers

- Preserve lifetime identity independently of external mutable metadata.
- Prevent unintended association of unrelated source or findings.
- Support auditable migration without losing historic reservations.

## Decision

- Assign one immutable application-owned UUID per registered project; UUIDv4 is the preferred initial candidate. Never change or reuse it during ordinary processing.
- Scope opaque source native IDs to stable configured forge installation identifiers. Scope consumer-native IDs to the destination instance and relevant project/analyzer stream. Store paths, display names, accounts and hosts as mutable metadata, not primary keys.
- When an authorized source is renamed or transferred within the same installation and native ID remains unchanged, update observed metadata while retaining UUID, allocated name and destination associations. A new native ID using an old name represents a new project.
- Cross-installation migration, reused external IDs or destination rebinding require explicit reconciliation; retain old bindings and reservations. Equal native IDs in different installations do not imply equality.

## Considered Alternatives

- Slug/path keys were considered for readability and simple report layout but fail across rename, transfer and recreation.
- A forge-native ID alone was considered to avoid rename churn but does not cover multiple installations, explicit migration or destination history. Account IDs identify access, not projects.

## Consequences

### Positive and expected outcome

Registry, configuration, evidence and checkpoints can share a durable identity independent of external naming.

### Costs and risks

UUIDs reduce immediate human readability and require inspectable lookup tools. Identity correctness depends on persistent registry integrity and explicit migration policy.

## Compatibility and Migration

Use UUID-keyed records and artifact references; maintain human lookup by UUID, unambiguous name or path. Do not infer an existing binding by name when recovering. No previous production registry has been established.

## Open Questions and Follow-Ups

Verify rename, transfer, recreation, equal IDs across installations, duplicate accounts, explicit migration and remote rename/missing-object scenarios. Final composite-key encoding and UUID generation details are technical planning.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
