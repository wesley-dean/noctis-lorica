# ADR-036: Establish External Tool and Dependency Version Management

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 5.1; 10.3; 12.2; 14.4; 15.2, and its section 17 decision 035 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Noctis is itself a sensitive supply-chain component because it accesses source, credentials and evidence infrastructure. Scanner tags, installed plugins, analyzer databases and upstream uploader releases can change independently of a source revision. The repository has adopted released coding standards and retains centralized Renovate policy for routine dependency maintenance.

## Decision Drivers

- Reproducible, inspectable dependencies and distribution artifacts.
- Capture actual run identities and detect incompatible or unexpected drift.
- Preserve independent upstream tool governance and review boundaries.

## Decision

- Version the application and reference plugin distributions and public contracts. Pin and review applicable external dependencies, scanner images and tool/plugin releases under adopted standards; record resolved image digests and actual runtime/plugin/configuration identities in run manifests. Track available analyzer/rule/database versions without pretending all dynamic inputs are reproducible.
- Use centralized Renovate for applicable routine dependency maintenance under ADR-001; retain required human approval, tests, review and signed-commit rules. Do not let automated dependency updates bypass governance or silently change an immutable run's resolved inputs.
- Evaluate the existing Bash SARIF uploader at a pinned compatible release. If changes are needed for safe DD outcomes, stable reimport, context or HTTP validation, inspect its current governing docs, preserve supported public interfaces and propose independently reviewed upstream changes/releases. No mandatory rewrite or unreviewed generated-artifact modification.
- Build versioned installable distributions, document prerequisites and support matrix, publish integrity information, and verify actual tests and compatibility before declaring a release ready. Temporary development-only scanner reductions do not establish full release security coverage; revisit them before operational release.

## Considered Alternatives

- Floating image tags and unrecorded tool versions would prevent reliable attribution and can change observation behavior between attempts.
- An automatic plugin updater or unreviewed rewrite of the existing uploader would expand trust and compatibility obligations. Pinning alone is not proof of correctness or vulnerability-free software.

## Consequences

### Positive and expected outcome

Releases and historical observations are easier to audit, reproduce within documented limits, and recover without unexplained version drift.

### Costs and risks

Pinning, updates and version compatibility testing add maintenance; external analyzer intelligence can remain dynamic. Separate upstream fixes may be necessary before Noctis can rely on a release.

## Compatibility and Migration

Version public data/contract formats and provide explicit compatibility or migration procedures. No package index, supported runtime version, scanner tag or uploader release is selected by this ADR. Restore appropriate scanner coverage and establish release gates before operational readiness.

## Open Questions and Follow-Ups

Validate clean package builds/installs, version and digest recording, dependency provenance, unexpected tool changes and compatibility tests. Reinspect uploader current source and supported public contract; validate installed integration versions and actual CI/review behavior. Establish reproducible release and checksum process under governing standards.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-002: Adopt Python as the Primary Implementation Language](ADR-002-adopt-python-as-the-primary-implementation-language.md)
- [ADR-006: Distribute the Application as an Installable Python Package](ADR-006-distribute-the-application-as-an-installable-python-package.md)
- [ADR-007: Discover Operator-Installed Plugins at Runtime](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-035: Establish Deterministic Testing Through Synthetic Plugins](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
