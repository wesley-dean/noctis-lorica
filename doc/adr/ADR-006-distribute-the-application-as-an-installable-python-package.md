# ADR-006: Distribute the Application as an Installable Python Package

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 5.1; 10.1, and its section 17 decision 005 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The core is a Python application; scanner execution uses upstream images. The owner raised whether the project itself ought to be containerized to abstract transport, then favored operator-managed storage. A mandatory custom image would add build, distribution and storage responsibilities without a current product requirement.

## Decision Drivers

- Isolated, reproducible installation and stable console access.
- No requirement for a bespoke orchestrator container or privileged nested Docker.
- Document supported runtime and dependency identity.

## Decision

- Distribute the core as an installable, versioned Python package with a console command and documented installation into an isolated environment such as a virtual environment or pipx.
- Use standard packaging metadata and build/install validation. Reference plugins may be distributed alongside the core initially but the runtime treats them as ordinary compatible installations.
- Use configured upstream scanner/tool images; do not require a custom Noctis application image. Credentials, filesystem access, and orchestration remain deployment configuration.

## Considered Alternatives

- A mandatory container was considered for transport/deployment uniformity; it adds a custom image lifecycle and does not itself establish the filesystem or isolation contract.
- An unversioned script copied into a runner was not selected because support, dependency provenance, and clean installation would be harder to verify.

## Consequences

### Positive and expected outcome

Operators can install the CLI without Jenkins or a custom image; package releases can be checked independently.

### Costs and risks

Packaging and compatibility tests add maintenance; tool runtimes and host prerequisites must still be documented.

## Compatibility and Migration

The working repository name is Noctis Lorica; the historical handoff used Noctis Securitas and proposed package names. Neither package-index availability nor a final distribution/import identifier is established by this decision. The intended short CLI command is `noctis`; verify its availability and document any changes.

## Open Questions and Follow-Ups

Build and install a package in a clean environment, exercise help/version without secrets, and validate supported Python versions and plugin installation. Decide distribution channel and exact package identifiers during technical planning; publication to PyPI is not required.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-002: Adopt Python as the Primary Implementation Language](ADR-002-adopt-python-as-the-primary-implementation-language.md)
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
