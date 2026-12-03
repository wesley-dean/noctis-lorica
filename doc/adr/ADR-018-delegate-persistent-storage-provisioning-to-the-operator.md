# ADR-018: Delegate Persistent Storage Provisioning to the Operator

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 10.1; 13.4, and its section 17 decision 017 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The initial deployment uses NAS storage mounted on Jenkins runners. The discussion weighed SCP/SFTP, NFS and a custom container to hide transport. The owner preferred leaving storage management to the operator; the application needs reliable filesystem semantics, not a particular mounting technology.

## Decision Drivers

- Durable cross-runner evidence and state without application-owned transport.
- Detect wrong or unavailable storage rather than falling back silently.
- Avoid additional infrastructure when an operator-managed filesystem suffices.

## Decision

- Accept a configurable operator-managed persistent filesystem root. Require sufficient permissions/capacity, durable visibility, atomic same-filesystem publication, effective coordination and detectable storage failure. Use UUID/run/generation keys and documented layout without hardcoded NAS paths.
- Support local filesystem deployments where the same contract holds. NFS is an expected deployment option, not a Noctis dependency. The operator manages transport, mounts, encryption, backups and recovery.
- Preflight must establish expected storage identity and required read/write/rename behavior, using an operator-configured sentinel or equivalent where appropriate. A missing mount or incorrect root must not silently create a local replacement registry or report store.
- Coordinate state, publication, retention and access across all participating runners. No application-owned NFS provisioning, SCP/SFTP sync, object storage adapter or mandatory custom container in MVP.

## Considered Alternatives

- SCP/SFTP application transport was considered but would add remote credentials, synchronization and recovery semantics unnecessary for the current filesystem requirement.
- A custom image does not solve mount identity or distributed coordination; database/object-store infrastructure lacks demonstrated need.

## Consequences

### Positive and expected outcome

Storage remains portable across valid operator environments and downstream jobs can access durable artifacts.

### Costs and risks

Filesystem behavior and coordination vary by deployment. Shared storage requires real cross-runner validation; path existence alone is insufficient.

## Compatibility and Migration

Do not presume NFS-specific locking semantics or migrate between storage backends without validating consistency, history and artifacts. Alternate backends require separately justified design and compatibility tests.

## Open Questions and Follow-Ups

POC D must publish from one runner and consume/retry from another; test mount loss, wrong root, atomic rename, interrupted staging, coordination and restore. Exact layout, sentinel and lock mechanism remain implementation choices.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
