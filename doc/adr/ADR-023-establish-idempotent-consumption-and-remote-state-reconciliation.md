# ADR-023: Establish Idempotent Consumption and Remote State Reconciliation

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 12.4; 13.2, and its section 17 decision 022 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Remote Product/Test creation or import and local checkpoint publication do not share a transaction. A request may be accepted by DD immediately before connection loss or process failure. Retrying blindly can create duplicates or regress findings; treating every transport error as a definite failure or every response as confirmed success is unsafe.

## Decision Drivers

- Preserve identity and prevent duplicate or stale mutations.
- Explicitly represent indeterminate outcomes.
- Use actual remote completion evidence and bounded reconciliation.

## Decision

- Use stable destination-native IDs and observable remote operation identifiers where supported. Record intended operation, stream, generation and relevant evidence before mutation, and mark success only when required remote completion is established.
- Distinguish known success, known failure and indeterminate outcome. Skip confirmed work by default; retry known failures according to policy. Reconcile ambiguous operations by observing the intended remote object/operation and validating its identity and outcome before issuing another mutation.
- If reconciliation cannot establish the result, require operator intervention instead of assuming success, creating another object or guessing a binding. Apply generation ordering and coordination to prevent historical retry from superseding newer observations.
- Do not claim exactly-once delivery across external services. Design for safe repeated operation where verified remote semantics permit it and preserve unresolved ambiguity visibly.

## Considered Alternatives

- Blindly repeating HTTP POST after a timeout can duplicate accepted mutations; transport success alone cannot prove semantic completion.
- Name-based lookup without persistent identity and reconciliation can associate unrelated objects. A universal exactly-once guarantee cannot be justified across arbitrary remote APIs.

## Consequences

### Positive and expected outcome

Recoverable, auditable consumption can proceed without indiscriminate duplicate creation or false success.

### Costs and risks

Remote API capabilities may limit automatic reconciliation; some ambiguous operations require human intervention and can remain incomplete.

## Compatibility and Migration

Existing uploader behavior must be rechecked against these requirements before use. Changes to its HTTP and identity contract require upstream governance and compatible releases. Checkpoint evolution must preserve ambiguous outcomes.

## Open Questions and Follow-Ups

Test accepted remote creation/import followed by client timeout or crash before durable success, remote object rename/disappearance, explicit adoption, repeated reimport and out-of-order attempts in the actual DD version. Establish what evidence proves completion and what ambiguity cannot be resolved.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
