# ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 5.2; 6, and its section 17 decision 002 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Noctis needs to coordinate discovery, scanning, evidence preservation, and delivery without teaching its core about every forge or scanner. The owner explicitly requested clean architecture and runtime-discovered adapters. The first four reference integrations are necessary, but future ones are not yet justified.

## Decision Drivers

- Dependency direction must preserve domain invariants independently of products and infrastructure.
- Previously unknown compatible plugins must be usable without core changes.
- Keep the initial design small enough to validate end to end early.

## Decision

- Adopt clean/hexagonal architecture with a plugin-based microkernel. Domain and application own use cases, invariants and ports; concrete storage, process, and credential implementations sit outside them.
- A composition root wires ports and a runtime plugin registry. Discovery of installed plugins is the runtime's responsibility; domain logic consumes abstract capabilities.
- Forge, scanner and consumer behavior belongs to their plugins; core owns configuration, identity, checkpoints, preservation, authorization policy and orchestration. Storage and credential resolution are application-owned ports but need not be discoverable plugins in the MVP.
- Avoid product-specific core branches and avoid gratuitous empty modules. The proposed directory layout is illustrative.

## Considered Alternatives

- Hardcoded GitHub/Gitea/DD adapters would be faster to wire initially but make every new integration a core release and blur domain boundaries.
- A general enterprise plugin framework, service bus or speculative distributed system was not selected because it adds infrastructure before the vertical slice establishes a need.

## Consequences

### Positive and expected outcome

Integration changes can be localized and the core can be verified with synthetic capabilities.

### Costs and risks

Contracts and composition impose design and compatibility work. A clean dependency diagram alone does not establish actual isolation.

## Compatibility and Migration

Bundled reference plugins and independently installed executables must satisfy the same public contracts. New plugin types or port changes require compatibility review; no existing deployed API is assumed.

## Open Questions and Follow-Ups

Use POC A to discover and invoke previously unknown synthetic forge, scanner and consumer executables without hardcoded entries. Confirm dependency direction in review; defer exact module layout.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-007: Discover Operator-Installed Plugins at Runtime](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
