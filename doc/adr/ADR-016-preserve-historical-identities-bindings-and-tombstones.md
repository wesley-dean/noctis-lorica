# ADR-016: Preserve Historical Identities, Bindings, and Tombstones

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 8.3; 10.4, and its section 17 decision 015 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner expressly requested retaining old project IDs even if only to reserve them against reuse. Evidence retention is a different lifecycle from identity preservation: old source/destination associations may be needed to detect collisions after the corresponding reports have expired.

## Decision Drivers

- No accidental reuse of identity or historical names.
- Maintain auditable rebinding and recoverable registry state.
- Separate lifecycle deletion, report expiry and remote destruction.

## Decision

- Retain historical UUIDs, source and consumer native bindings, allocated names, lifecycle transitions and logical tombstones independently of scan generation retention. Default to indefinite historical reservation.
- Represent deletion logically; do not remove the record or automatically reactivate or reclaim its bindings or names when a similarly named source appears.
- An explicitly authorized migration/rebinding may preserve the UUID while recording the former binding, provenance and rationale. Missing upstream objects, a renamed Product or a recreated source do not automatically imply identity continuity.
- Exceptional reclamation or reversal of deleted state requires a separately reviewed, auditable policy. No ordinary registry transition or evidence expiry authorizes deletion of remote findings or destination objects.

## Considered Alternatives

- Physical deletion would reduce registry size but removes evidence needed for uniqueness and association safety.
- Expiring tombstones along with reports would conflate storage retention with identity and could make previously used names and IDs appear free.

## Consequences

### Positive and expected outcome

Historical associations remain inspectable and future allocations can avoid unsafe reuse.

### Costs and risks

Registry history grows and needs protected backups and validation. Administrators need explicit reconciliation when genuine migrations or exceptional reclamation are necessary.

## Compatibility and Migration

Schema migration and backup/restore must preserve reservations, bindings, transitions and UUIDs. Do not reconstruct identity from a current forge/DD inventory alone.

## Open Questions and Follow-Ups

Test historical collisions after report expiration, archived/deleted rediscovery, migration with prior bindings retained and restoration of registry reservations. Any retention limit for historical identity requires a new reviewed decision.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
