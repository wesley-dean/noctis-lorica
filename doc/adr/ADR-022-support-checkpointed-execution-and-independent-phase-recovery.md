# ADR-022: Support Checkpointed Execution and Independent Phase Recovery

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 13.1; 13.2, and its section 17 decision 021 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

A scan can take much longer than consumption. The owner asked to recover DD delivery without repeating completed scans. The handoff gives a 100-project example in which 73 imports succeeded before an outage; the remaining work should be independently recoverable. A successful process exit or HTTP submission is not necessarily confirmed completion.

## Decision Drivers

- Durable recovery independent of transient Jenkins workspaces.
- Preserve confirmed work, original inputs, and operation history.
- Distinguish definite failures from ambiguous remote outcomes.

## Decision

- Persist a unique run ID, resolved inventory and secret-free configuration, and durable checkpoints at run, project and relevant analyzer/remote-operation granularity. Record generation/digest, destination and native identities, outcomes and attempts.
- Use atomic checkpoint publication with explicit states distinguishing pending, running, confirmed success, failed, skipped and indeterminate work. A remote mutation interrupted before checkpointing must be reconciled before retrying.
- Expose independent phase invocation and recovery from the specific run and immutable artifacts. By default, do not repeat confirmed successful scans or imports. Revalidate current authorization, lifecycle, artifact integrity and binding invariants before continuing.
- Retain original attempt history even after successful recovery. Continue independent valid work when safe, and report incomplete required work as failure.

## Considered Alternatives

- Restarting the complete nightly pipeline after a consumption failure wastes completed scan work and can generate different observations.
- A project-only checkpoint cannot represent independent analyzer streams or a partially successful import; a mutable latest pointer cannot identify the original inputs reliably.

## Consequences

### Positive and expected outcome

Operators can resume a run on another runner and retry only affected units while preserving evidence.

### Costs and risks

State transitions, operation granularity, concurrency and remote/local ambiguity must be designed and tested. Atomic local updates cannot guarantee exactly-once remote delivery.

## Compatibility and Migration

Version checkpoint schemas. Historical run state must remain attributable to its original inputs and bindings; a schema migration must not convert unknown outcomes into success or discard history.

## Open Questions and Follow-Ups

Use offline synthetic failures and actual DD controlled tests: complete 73 of 100 projects, fail during delivery and retry only the other 27 and unfinished analyzer units. Test abandoned running operations, interrupted checkpoint writes, changed authorization and recovery on another runner. Final state vocabulary and storage encoding remain open.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-004: Establish Independently Executable Processing Phases](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
