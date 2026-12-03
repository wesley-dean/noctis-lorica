# ADR-013: Establish Persistent Project Registry and Lifecycle Management

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 8.3; 8.4; 9.1, and its section 17 decision 012 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

A repository may disappear from enumeration because of token failure, deletion, policy or an upstream service outage. That is not evidence of a desired application lifecycle change. The owner requested states active, archived and deleted and processing of active records, with old identifiers retained.

## Decision Drivers

- Durable operator authority over project lifecycle.
- Separate lifecycle from observed source availability and scan coverage.
- Fail closed on inconsistent or lost registry state.

## Decision

- Maintain an application-owned persistent registry for immutable UUIDs, allocated names, source and consumer bindings, history and lifecycle. A per-project JSON record is the proposed MVP storage shape, not a transaction guarantee.
- Support active, archived and logically deleted states. Only active projects can be eligible for routine work, subject to authorization, configuration, availability and applicable policy. Archive/restore and logical deletion are explicit operations; discovery cannot reactivate inactive records.
- Record observed upstream archival, absence, access failure and availability separately from internal state. Revalidate current lifecycle and authorization before consequential work, including retry/replay; define coordination around already in-flight operations.
- Registry identity and name/binding mutations must be serialized, validated and recoverable. Ordinary lifecycle transitions do not delete DD objects, findings or history.

## Considered Alternatives

- Deriving lifecycle from current discovery would turn a failed or incomplete account query into destructive changes.
- Physically removing project records on delete would discard history and allow unintended reuse. Neither is consistent with the owner's tombstone decision.

## Consequences

### Positive and expected outcome

Operators can exclude or restore projects deliberately without losing historical associations; partial discovery remains safe.

### Costs and risks

Persistent state becomes critical infrastructure. Coordinated transitions and recovery require testing; an already completed remote operation cannot be undone by a subsequent state change.

## Compatibility and Migration

Registry schema and lifecycle transitions must be versioned and documented. Do not initialize a replacement over existing state without an explicit validated recovery operation. External objects are not implicitly migrated or deleted.

## Open Questions and Follow-Ups

Exercise active/archived/deleted behavior, restore policy, observed missing/unreachable states, current authorization during retries, corruption, interrupted mutations and concurrency. Decide exact status vocabulary and administrative deletion-reversal policy separately.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
