# ADR-002: Adopt Python as the Primary Implementation Language

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 5.1, and its section 17 decision 001 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The original nightly scanner proposal was a Bash workflow.  Subsequent requirements added durable project identity, multi-account API discovery, configuration inheritance, checkpointed state, and multiple independently versioned integration contracts.  The owner considered Python instead of Bash and accepted the direction. Existing Bash tooling, especially the SARIF uploader, has independent value and its own governance.

## Decision Drivers

- Structured domain and application data, typed validation, and explicit error handling.
- Maintainable HTTP integration, packaging, and deterministic testing.
- Retain the owner's existing executable tooling where it satisfies the contract.

## Decision

- Use Python for Noctis's domain, application orchestration, and core infrastructure.
- Prefer standard-library facilities where sufficient; introduce dependencies for evidenced requirements rather than a speculative framework stack.
- Keep plugin implementations language-independent. Bash remains appropriate for existing tools and small executable integrations; no mandatory rewrite.

## Considered Alternatives

- A Bash-first application was attractive for continuity and existing reusable tools. It was not selected because complex data, state transitions, and structured validation would put more responsibility on shell glue.
- A service-first or pervasive asynchronous framework was not selected: the initial application is a CLI coordinating external operations, and bounded workers are sufficient to evaluate first.

## Consequences

### Positive and expected outcome

Domain invariants can be expressed and tested in a structured application; reusable tools remain accessible.

### Costs and risks

Python packaging and dependency maintenance add obligations. The choice does not prove performance or integration correctness.

## Compatibility and Migration

Existing Bash utilities retain their public interfaces and release governance. The executable plugin contract, not the language, defines compatibility. There is no prior Noctis runtime to migrate.

## Open Questions and Follow-Ups

Select the minimum supported Python version, dependency set and concurrency implementation using evidence from the initial vertical slice. Demonstrate offline tests and an isolated install; do not turn exploratory engineering estimates into commitments.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-006: Distribute the Application as an Installable Python Package](ADR-006-distribute-the-application-as-an-installable-python-package.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
