# ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 8.2; 8.3; 12.1, and its section 17 decision 013 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner wants meaningful reporting names and automatic assignment for new projects, including a numeric suffix when the default is occupied. Names are useful labels but cannot establish identity. A remotely existing Product may be unrelated even if it has the expected name.

## Decision Drivers

- Zero-touch onboarding within authorized scope.
- Stable, readable allocations with deterministic collision behavior.
- Protect historical reservations and prevent implicit remote adoption.

## Decision

- Assign a default slug-derived name once and persist it. For an automatic allocation, try the base name, then `-1`, `-2`, and successive integers until available; occupied `example` and `example-1` lead to `example-2`. Do not renumber existing assignments when gaps appear.
- Check registry history, archived/deleted reservations, current destination occupancy and competing allocations. Process competing allocations deterministically and coordinate mutation. Local coordination alone cannot eliminate unrelated remote administrator races; reconcile ambiguous remote outcomes.
- Allow explicit preferred-name mappings keyed by forge-scoped native ID before registration and UUID-specific overrides thereafter. An explicit conflict is an error rather than an automatic suffix. An unrelated preexisting DD Product is occupied, not silently adopted.
- Require authorized, validated adoption/reconciliation of existing Product IDs or later mapping changes; do not implicitly rename, merge or delete remote objects.

## Considered Alternatives

- Recomputing the default name from current source path each night would break stable reporting associations.
- Using a matching DD name as proof of ownership would risk attaching findings to another project; auto-suffixing explicit mappings would conceal configuration errors.

## Consequences

### Positive and expected outcome

Automatic onboarding remains convenient while allocated names and native destination identities stay stable.

### Costs and risks

Allocation requires historical and remote occupancy checks, deterministic ordering and coordination. Slug rules can create collisions and must be documented.

## Compatibility and Migration

Name algorithm changes must not recompute persisted assignments. Explicit migration can change a display name through reconciliation while preserving UUID and old reservations. Exact prefix, normalization, case, length and Unicode rules remain open.

## Open Questions and Follow-Ups

Test local and remote collision chains, explicit conflicts, stable allocation order, name reuse after archival/deletion, concurrent allocators and remote race recovery. Determine destination-compatible slug rules and adoption procedure.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
