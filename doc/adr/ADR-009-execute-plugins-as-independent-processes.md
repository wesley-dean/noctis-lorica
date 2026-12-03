# ADR-009: Execute Plugins as Independent Processes

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.2; 14.1; 14.2, and its section 17 decision 008 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

An installed plugin may be written in Bash, Python or another language. Dynamically importing arbitrary code into the application interpreter would entangle runtime dependencies and state. Conversely, a subprocess is not a sandbox and installed plugins remain trusted executable dependencies.

## Decision Drivers

- Language independence and bounded execution.
- Explicit diagnostics and validated outcomes.
- Least-privilege scoped environments without false isolation claims.

## Decision

- Execute each plugin as an independent executable process with a validated entry point and operation. Use versioned JSON over stdin/stdout, stderr for diagnostics, and documented exit semantics.
- Construct a minimal per-operation environment, passing only explicitly permitted credential values outside JSON, arguments and persisted metadata. Validate output, enforce time and size limits, and classify malformed, nonzero, timeout and partial outcomes.
- Treat subprocess isolation as a runtime and dependency boundary, not an OS security sandbox. Plugins must be operator-installed and trusted; enforce additional deployment isolation where needed.
- Do not source arbitrary shell scripts or import untrusted plugin modules into the core interpreter.

## Considered Alternatives

- In-process imports and sourced scripts were rejected because they share state and privileges and constrain language/dependency choices.
- Unbounded subprocess invocation was rejected because a failing plugin could hang or exhaust the orchestrator and produce ambiguous outcomes.

## Consequences

### Positive and expected outcome

Plugin runtime failures can be attributed and contained at an operation boundary.

### Costs and risks

Process startup, serialization, diagnostics and resource enforcement introduce overhead; the trusted plugin can still exercise granted privileges.

## Compatibility and Migration

Existing Bash tools can be wrapped as executable plugins without changing their public interfaces, subject to contract conformance and safe credential handling. No implicit shell evaluation of manifest or repository content.

## Open Questions and Follow-Ups

Establish subprocess cleanup, signal/timeout semantics, output limits and safe redaction; verify unrelated credential values are absent and unconfigured executables are not invoked.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
