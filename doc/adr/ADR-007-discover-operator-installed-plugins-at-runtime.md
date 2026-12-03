# ADR-007: Discover Operator-Installed Plugins at Runtime

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.1; 6.4, and its section 17 decision 006 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner described adapters as installed plugins discovered at runtime, with the tooling responsible for knowing search locations rather than finding or importing arbitrary code. A plugin registry must be inspectable even when a particular plugin is not configured for use.

## Decision Drivers

- Operator-controlled trust and independent extension.
- Inert discovery and deterministic failure on ambiguity.
- Support several configured instances of an installed implementation.

## Decision

- Discover manifests in explicitly configured trusted filesystem locations. Enumerate compatible IDs, kinds, versions, capabilities, and executable requirements without executing manifest content or unconfigured plugins.
- Validate manifest/schema versions, duplicate IDs, path resolution within protected installation roots, executable availability and contract compatibility. Missing configured plugins, unsafe paths and incompatible manifests must be explicit errors.
- Separate installed implementations from stable configured instances. The application receives validated registrations through a port; an unknown compatible plugin needs no hardcoded core entry.
- Do not search scanned repositories or report output for executable plugins. Operators own install, update and dependency management; no remote marketplace or automatic download.

## Considered Alternatives

- Static registration in the core was rejected because it makes extension contingent on core edits.
- Executing discovery hooks or downloading missing plugins was rejected because it expands the trust boundary and makes runs less reproducible.

## Consequences

### Positive and expected outcome

Plugin inspection and independent distribution become possible.

### Costs and risks

Trustworthy installation directories, version compatibility and deterministic duplicate handling must be established and maintained.

## Compatibility and Migration

Installed plugins remain compatible only with the declared supported contract; unknown manifest versions are rejected rather than guessed. Existing examples are illustrative, not published manifests.

## Open Questions and Follow-Ups

Validate multiple search paths, missing/unsafe locations, duplicate IDs, unconfigured plugin nonexecution and discovery of previously unknown executable plugins with offline fixtures.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
