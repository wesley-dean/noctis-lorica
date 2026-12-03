# ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 10.3; 13.2; 11.1, and its section 17 decision 019 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Evidence needs to be attributable to a specific observation even if repository names, tools and settings change. A repeated scan may use identical source but different rule databases. A published generation must be durable and independently verifiable; a retry cannot overwrite the original.

## Decision Drivers

- Separate evidence identity from current paths and mutable run settings.
- Verify integrity and record coverage, tool and source provenance.
- Enable independent replay and recovery without inventing reproducibility.

## Decision

- Identify each scan generation durably by project UUID, run and distinct generation/attempt identity where needed. Publish once from staging after verifying the copied tree; never mutate or overwrite a published generation to retry.
- Store a separate versioned manifest outside the original report tree with exact source branch/commit and safe source metadata, scanner/plugin instance/version, actual image digest, effective configuration identity/checksum, scope/exclusions, timestamps, analyzer outcomes, supported artifact references and complete file inventory/checksums.
- Record available analyzer/rule/vulnerability intelligence versions and distinguish unavailable metadata from known values. A container digest alone does not prove every dynamically updated input is reproducible.
- Verify artifact identity, paths and recorded integrity before consumption/replay. Keep credential values out of manifests and snapshots. Checksums detect differences from recorded values; they do not prove trusted origin against modification of both data and manifest.

## Considered Alternatives

- Using a mutable `latest` directory or source slug as authoritative input was rejected because retries could consume a different generation or overwrite evidence.
- Using only Git SHA or image tag as provenance was rejected because configuration, tool versions, analyzer outcomes and vulnerability intelligence can change independently.

## Consequences

### Positive and expected outcome

Historical evidence and partial outcomes remain inspectable, and consumers can select precise generations across runners.

### Costs and risks

Manifest production and validation add work and metadata storage; integrity and publication require trusted access controls and coordination.

## Compatibility and Migration

Any convenience `latest` reference is non-authoritative and cannot determine a specific resume input. Version manifests; retain original files and accommodate schema changes through explicit compatible readers or migration.

## Open Questions and Follow-Ups

Validate exact source checkout, actual tool/config identity, full file checksums, missing metadata, corrupted artifacts, interrupted staging, duplicate run/generation attempts and independent retry. Final schema, digest algorithm and generation ordering mechanism remain open.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
