# ADR-021: Establish Retention, Backup, and Recovery Responsibilities

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 10.4; 8.4; 4.2, and its section 17 decision 020 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The NAS has substantial capacity, but retention remains necessary for long-running operations. Registry and binding history cannot reliably be reconstructed from external services. Pending or indeterminate work may need old evidence to reconcile or resume; expiry is not equivalent to deletion of an identity.

## Decision Drivers

- Protect critical registry and recoverability.
- Operator-defined retention of eligible evidence without premature loss.
- Coordinate expiration and access; keep remote destruction out of scope.

## Decision

- Allow configurable expiry of eligible complete scan generations under documented policy. Protect pending, failed-to-ingest and indeterminate generations from ordinary silent expiration; define explicit authorized abandon/purge and report its consequences.
- Coordinate expiration with active consumers, replay, writers and registry operations. Validate paths and ownership before deletion. No expiry of project UUIDs, historic bindings, reservations or tombstones as part of report retention, and no implicit remote DD deletion.
- The operator owns backup, storage provisioning, encryption and disaster recovery. Treat registry, operator config and native associations as critical; preserve checkpoints and valuable evidence according to policy. Provide validation, explicit initialization and documented tested restoration; fail closed on missing/corrupt registry rather than silently creating a new one.
- Compression, tiering, cold storage and storage optimization are not MVP requirements. Thirty days was a suggested retention example, not an approved default.

## Considered Alternatives

- Unconditional age-based deletion would be simple but can destroy unresolved evidence and make recovery impossible.
- Rebuilding registry from live forge or DD names loses UUIDs and old reservations. Compression or automatic backup management was deferred because storage is currently sufficient and provisioning is operator-owned.

## Consequences

### Positive and expected outcome

Operators can manage growth while retaining durable identity and actionable recovery state.

### Costs and risks

Protected failed generations may grow until resolved; retention and backup policy require operator attention and validated coordination.

## Compatibility and Migration

Backup/restore must preserve registry history and schema compatibility. Do not migrate or delete older evidence silently on upgrade. Future archival must demonstrate integrity and replay before original data is removed.

## Open Questions and Follow-Ups

POC D and operational readiness must test retention of unfinished work, concurrent readers, storage errors, restoration with historical names/IDs, corrupt/missing registry and explicit recovery. Specify retention duration, backup schedule and exceptional purge procedure during deployment planning.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-034: Define Initial Integration Scope and Extension Policy](ADR-034-define-initial-integration-scope-and-extension-policy.md)
