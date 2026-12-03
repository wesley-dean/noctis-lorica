# ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 8.2; 8.4; 10.4; 13.4, and its section 17 decision 024 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The application may run on multiple Jenkins runners and via independent manual CLI invocations. Portfolio scans benefit from bounded concurrency, but registry-wide uniqueness, atomic generation publication, retention and ordered remote mutations are shared invariants. A Jenkins parent concurrency setting or atomic replacement of one record cannot by itself enforce them.

## Decision Drivers

- Bound CPU, memory, disk, network and remote-service load.
- Coordinate all participants in shared durable state, not only one scheduler.
- Avoid unnecessary database or distributed scheduler infrastructure.

## Decision

- Use configurable bounded workers, operation timeouts and resource controls. Isolate workspaces and keep scanner/consumer concurrency appropriate to measured deployment behavior.
- Enforce a single-writer policy for registry-wide identity/name/binding allocation and lifecycle mutations across participating processes and runners. Coordinate remote occupancy and reconciliation; local locking alone cannot serialize unrelated external administrators.
- Coordinate generation publication, checkpoint state, destination stream freshness/import operations and retention with readers and writers. Concurrent/manual operations cannot duplicate identities or overwrite newer observations. Establish lock acquisition, ownership, recovery and failure behavior that is effective on the deployed storage.
- Jenkins orchestration can prevent overlapping parent invocations, but independent phase jobs and CLI must honor the same safety contract or be explicitly prevented from bypassing it. Stop affected work if required coordination cannot be established.

## Considered Alternatives

- Unbounded parallelism makes resource consumption and remote mutation ordering unpredictable.
- A single parent scheduler lock is insufficient for separate CLI/jobs; per-file atomic replacement does not enforce registry-wide uniqueness. A general distributed queue/database was deferred absent evidence of need.

## Consequences

### Positive and expected outcome

Bounded throughput can be tuned without compromising durable identity or generation ordering.

### Costs and risks

Cross-runner locks, remote races, recovery and reader/writer coordination are consequential implementation risks. Conservative serialization may reduce throughput.

## Compatibility and Migration

Concurrency defaults and lock mechanisms are not fixed by the handoff; migration to a different filesystem/backend must prove equivalent semantics. Existing manual commands cannot bypass locking simply because they are invoked outside Jenkins.

## Open Questions and Follow-Ups

POC D must exercise simultaneous registration, scheduled/manual import, stale generation rejection, interrupted lock ownership, concurrent retention/readers, storage failure and recovery across runners. Measure resources and choose limits from actual evidence.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
