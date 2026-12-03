# ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.1; 6.2; 14.2; 14.4, and its section 17 decision 029 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Dynamic plugin discovery enables independent integrations, but plugins are executable dependencies, not merely data. A malicious or altered executable can exercise the privileges passed to it. The subprocess boundary does not establish isolation from a compromised installed plugin.

## Decision Drivers

- Operator-controlled software supply chain.
- Trusted discovery roots and validated executable identity.
- Bound privileges and reject unsupported or unexpected version changes.

## Decision

- Restrict installation and discovery to explicitly configured operator-managed directories protected from source/artifact modifications. Discover inert manifests; validate IDs, versions, capabilities, relative entry paths and containment, including symlink/traversal checks. Do not execute unconfigured plugins during discovery.
- Treat installed executable plugins as trusted software dependencies subject to code review, pinned versions/identities, appropriate permissions and release governance. No remote automatic download, installation, marketplace or update. Record actual plugin identity/version in run provenance and detect unexpected mid-run changes.
- Constrain operations with scoped credential/environment injection, validated structured input/output, time and output limits, and deployment-specific isolation. Do not describe a subprocess as an OS sandbox.
- Reject missing, incompatible, duplicate or unsafe plugin installations explicitly. Operators may install compatible external plugins under the same trust and conformance requirements as reference integrations.

## Considered Alternatives

- Searching scanned repository paths or automatically downloading unknown plugins was rejected because it gives untrusted content control-plane execution authority.
- Treating plugin subprocesses as inherently safe or accepting mutable versions without provenance would conceal trust and reproducibility risks.

## Consequences

### Positive and expected outcome

The application can support independently distributed integrations without silently expanding its trust boundary.

### Costs and risks

Operators maintain protected installation paths and verify dependencies; plugin version/identity tracking and contract testing add maintenance.

## Compatibility and Migration

Version public plugin contracts and installation metadata; upgrade intentionally, preserving supported compatibility or explicitly migrating. No marketplace or automatic updater is implied by runtime discovery.

## Open Questions and Follow-Ups

Use POC A/E to verify inert discovery, unsafe path rejection, duplicate and incompatible manifests, no execution of unconfigured plugins, changed installed identity, scoped secrets and bounded failures. Document actual installation trust and permissions.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-007: Discover Operator-Installed Plugins at Runtime](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
