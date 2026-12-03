# ADR-004: Establish Independently Executable Processing Phases

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 13.1; 4.1, and its section 17 decision 003 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Early planning proposed four phases including SonarQube. The owner narrowed the initial consumer to DefectDojo and needs to rerun delivery after an expensive scan without repeating observation. The original schedule-offset and child-chain ideas do not express durable dependencies.

## Decision Drivers

- Separately recoverable phases and durable evidence.
- One consistent execution identity across independently invoked processes.
- Do not implement future consumers or post-processing speculatively.

## Decision

- Define three MVP phases: discovery reconciles registry and produces a resolved run inventory; scan consumes authorized exact revisions and publishes immutable report generations; consumption selects validated artifacts and records confirmed destination outcomes.
- Each phase exposes an independent CLI operation with explicit durable inputs, run identity, prerequisite checks, and structured results. No phase relies on another process's workspace or implicitly invokes its successor.
- The complete invocation coordinates these phases by actual dependencies. Consumption can operate on valid published artifacts even when other scans fail. DD is the sole MVP consumer and does not require source checkout during ingestion.
- Future consumer or post-processing capabilities may extend the orchestration contract only through justified, reviewed design.

## Considered Alternatives

- Four phases with immediate SonarQube ingestion was superseded by the explicit DD-only MVP.
- A single inseparable scan-and-upload loop makes downstream recovery repeat expensive observations. Clock-offset schedules and implicit child triggers hide dependencies.

## Consequences

### Positive and expected outcome

Operators can recover a failed phase from durable inputs and retain partial useful results.

### Costs and risks

Persisted contracts and prerequisites become essential; partial availability, independent invocation, and ordering require explicit coordination.

## Compatibility and Migration

Historical artifacts, inventories and checkpoints are phase contracts; schema changes must be versioned. No reliance on a Jenkins workspace or future SQ-specific source retention is implied.

## Open Questions and Follow-Ups

Validate the minimal end-to-end synthetic workflow, then real scanner and DD integration. Define final phase names and flags, run/generation schemas, and prerequisite/exit semantics during technical planning.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
