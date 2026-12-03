# ADR-008: Establish Versioned, Language-Independent Plugin Contracts

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.2; 6.3; 6.4, and its section 17 decision 007 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The core is Python but the reference uploader is Bash, and future integrations may be written in other languages. Integration data and failures must be comparable without sharing an interpreter or relying on product-specific conventions.

## Decision Drivers

- Stable language-neutral public extension surface.
- Versioned validation of data and failure semantics.
- Capability-specific contracts with no speculative consumer implementation.

## Decision

- Define versioned JSON request and response envelopes for executable forge, scanner and consumer plugins. Validate common envelopes in the runtime and integration-specific configuration within the plugin.
- Document supported kinds, capabilities, operation semantics, normalized identities, coverage, artifact references, errors and compatibility. Configured instances select capabilities rather than hardcoded product names.
- Requests carry validated configuration and operation metadata without credential values. Supply only scoped secrets out of band; define stdout, stderr, exit, timeout and output bounds with the process protocol.
- Provide reusable contract-conformance fixtures and demonstrate an independently developed executable. Incompatible or malformed responses must fail explicitly; do not infer success from exit alone.

## Considered Alternatives

- Python-only import interfaces would simplify object calls but constrain independent plugin implementation and make reuse of existing tools harder.
- Ad hoc shell output or unversioned JSON was rejected because contract evolution, validation, and reliable failure interpretation would be opaque.

## Consequences

### Positive and expected outcome

Plugins can be developed and tested in multiple languages and versioned independently.

### Costs and risks

The wire contract is a compatibility obligation; schema and version evolution require tests, documentation and reviewed migration.

## Compatibility and Migration

Proposed JSON examples in the handoff are not a released v1 schema. Define compatibility and rejection rules before exposing a stable release; future changes must maintain or deliberately version public contracts.

## Open Questions and Follow-Ups

Design exact schema fields and operation vocabulary using the synthetic vertical slice. Test version mismatch, malformed and oversized output, capability validation, scoped environment, partial outcomes and restart behavior.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-007: Discover Operator-Installed Plugins at Runtime](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-035: Establish Deterministic Testing Through Synthetic Plugins](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
