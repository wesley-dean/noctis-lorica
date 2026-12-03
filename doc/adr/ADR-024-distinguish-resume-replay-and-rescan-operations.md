# ADR-024: Distinguish Resume, Replay, and Rescan Operations

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 13.2; 10.3; 8.3, and its section 17 decision 023 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The handoff distinguishes completing incomplete work, retrying definite failures, deliberately consuming historical evidence again, and collecting a new observation. These operations have different effects on configuration, evidence, and destination state. A single force option could otherwise bypass freshness or authorization and silently overwrite history.

## Decision Drivers

- Immutable evidence and predictable recovery inputs.
- Explicit operator intent and current authorization.
- Protect newer destination observations from historical replay.

## Decision

- Resume completes pending or incomplete work using the original run configuration, inventory, bindings and exact generation. Retry reattempts a known failed or reconciled operation without repeating unrelated confirmed work.
- Replay deliberately consumes a preserved generation; any changed mapping or policy must be explicitly resolved and recorded. Rescan produces a new observation/generation rather than overwriting existing evidence. A specific run/generation, not latest output, identifies recovery input.
- Resolve current secret values by reference and enforce current lifecycle, authorization and storage integrity before consequential action even when the original snapshot permitted it. Changes to installed tools or mappings that invalidate the original contract require explicit reconciliation.
- Reject stale generation delivery to a stream by default; coordinate ordering with current remote state. Any intentional historical override or separate destination/stream requires reviewed semantics, not an unrestricted force switch. A source-dependent action fails explicitly when the exact source is unavailable.

## Considered Alternatives

- A generic rerun or force operation obscures intent and can discard confirmed work or regress current findings.
- Applying current mutable configuration automatically to old reports undermines reproducibility. Guaranteed historical source retention is deferred until justified by a source-dependent consumer.

## Consequences

### Positive and expected outcome

Operators can choose appropriate recovery behavior without changing original evidence or silently applying new policy.

### Costs and risks

Different modes require clear interfaces, validation and documentation. Some operations cannot be recovered automatically after changed authorization, unavailable source or unresolved remote state.

## Compatibility and Migration

Maintain original run and attempt history across recovery modes. Future replay or schema changes require explicit compatibility and migration rules; no existing command-line spellings are established.

## Open Questions and Follow-Ups

Verify unchanged versus changed configuration, rotated credentials, revoked authorization, archived/deleted projects, corrupted evidence, late retries after a newer import and unavailable exact revision. Define CLI options and safe replay policy in technical planning.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
