# ADR-035: Establish Deterministic Testing Through Synthetic Plugins

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.4; 14.4; 16.1; 18.2, and its section 17 decision 034 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Noctis will orchestrate several external APIs and executable tools whose behavior varies by version, authorization and failure conditions. Ordinary development must remain deterministic and independent of external services, but live integration semantics cannot be inferred from mocks. The owner favors inspectable engineering, offline tests and evidence-driven release readiness.

## Decision Drivers

- Deterministic, repeatable offline unit, contract and recovery tests.
- Validate unknown plugins and high-risk integration assumptions early.
- Separate simulated evidence from controlled live compatibility proof.

## Decision

- Use deterministic offline unit, application and contract-conformance tests with fixtures, fakes and synthetic forge/scanner/consumer executables. Ordinary tests require no live credentials, external forge, scanner image or DD instance; fixtures must not include real secrets or private evidence.
- Demonstrate a previously unknown compatible executable through configured discovery and the complete synthetic workflow without core edits. Exercise malformed manifests/responses, versions, scoped credentials, bounds, identity collisions, tombstones, partial failures, interrupted state publication, indeterminate operations, stale replay, unsafe artifacts, storage failure and independent recovery.
- Establish early authorized controlled live proofs of concept: A contract/restartability; B actual MegaLinter observation integrity; C installed DD lifecycle and parser/reimport behavior; D distributed persistence/restore; E credential and source isolation; F end-to-end zero-touch onboarding and failed-but-useful nightly operation. Use real deployed versions for compatibility claims.
- Develop vertical slices rather than imposing a rigid milestone waterfall. Document actual test results, supported versions and limitations; distinguish mock coverage, controlled integration verification and production readiness. Apply the adopted testing, security, release and approval standards.

## Considered Alternatives

- Using live systems for ordinary tests would introduce mutable service state, credentials, network availability and nondeterministic failure modes.
- Relying only on mocks would not establish actual API/parser, shared-storage, analyzer or Jenkins behavior. Building every abstract subsystem before a vertical proof risks costly late discoveries.

## Consequences

### Positive and expected outcome

Contributors can verify core and contracts offline while targeted live experiments address consequential uncertainty early.

### Costs and risks

Maintaining realistic fixtures and integration environments costs effort. Some compatibility conclusions require explicit operator-provided environments and authorization.

## Compatibility and Migration

Preserve regression fixtures and versioned public contract tests across upgrades; update fixtures with traceable evidence, not unverified assumptions. No actual test execution or supported-version matrix exists yet.

## Open Questions and Follow-Ups

Establish the Python testing stack and package validation, contract fixtures and POC plans. Record authorized environments and evidence for actual DD/ML/GitHub/Gitea/Jenkins/storage behavior. Review temporary scanner reductions before release; tests, security checks and integration evidence must satisfy applicable governance.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033: Separate Operational Execution Status from Security Posture](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
