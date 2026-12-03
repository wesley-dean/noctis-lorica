# ADR-034: Define Initial Integration Scope and Extension Policy

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 4.1; 4.2; 2.2; 18.2, and its section 17 decision 033 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The initial design considered both DD and SQ, multiple forge environments, a custom application container and storage transport alternatives. The owner narrowed delivery to DD and postponed SQ, GitLab, compression and other additions. GitLab may become billable later, but there is no current funded requirement; the NAS currently has ample capacity. The plugin architecture is intended to accommodate extension without speculative implementations.

## Decision Drivers

- Ship an independently useful, validated MVP before adding integrations.
- Preserve extension boundaries without treating deferred ideas as delivery commitments.
- Keep security evidence, registry and recovery semantics stable.

## Decision

- Limit the MVP reference integrations to authorized GitHub.com and Gitea discovery, MegaLinter security observations, and DD consumption. Include runtime-discovered executable contracts, UUID registry and automatic authorized onboarding, JSON settings and credential references, operator-managed filesystem, full report preservation, checkpoint/recovery and Jenkins orchestration.
- Defer SonarQube, GitLab, actual GHES compatibility validation, Forgejo/Bitbucket and other forge/scanner/consumer implementations; FIP, SBOM/Dependency-Track ingestion, dashboards and metrics; optional post-processing, compression, tiering/deduplication, SCP/SFTP/object storage, database/distributed queue, custom application image, automatic remediation/policy gating and web UI/REST service.
- Defer expanded scan scope (history, additional branches, submodules, LFS, workloads, built images) and guaranteed historical source retention. Configurable endpoints and future source-dependent consumer capabilities do not establish support or require speculative implementation. Operator-owned plugin installation is a trust boundary, not an automatic marketplace/update requirement.
- Record proposals in the post-MVP backlog; no item becomes a roadmap commitment or MVP acceptance criterion merely because it is documented. Reconsider with demonstrated requirements, funding/operational justification, applicable governance and empirical validation.

## Considered Alternatives

- Implementing DD and SQ together would introduce a second source-dependent lifecycle before DD and observation integrity are demonstrated.
- Implementing potential GitLab work, alternate persistence or storage optimizations before evidence of need creates speculative scope and operational burden.

## Consequences

### Positive and expected outcome

The first release can concentrate on a useful, testable nightly workflow and risk-driven vertical slices.

### Costs and risks

Deferred integrations remain unsupported; future compatibility may require contract evolution or additional infrastructure. Some backlog proposals may never be appropriate.

## Compatibility and Migration

Future adapters must conform to versioned public contracts or introduce reviewed compatibility changes. Deferred capabilities are not required for existing deployments, and no implicit migration or support claim follows from configurable endpoints.

## Open Questions and Follow-Ups

Use POCs A through F and the MVP acceptance checklist in handoff section 18.3. Review backlog issues #68–#85 separately and validate actual need before approval. No implementation estimates or supported versions are established by this ADR.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-004: Establish Independently Executable Processing Phases](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-006: Distribute the Application as an Installable Python Package](ADR-006-distribute-the-application-as-an-installable-python-package.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-033: Separate Operational Execution Status from Security Posture](ADR-033-separate-operational-execution-status-from-security-posture.md)
