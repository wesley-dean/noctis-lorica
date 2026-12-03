# ADR-019: Preserve Complete Scanner Output Directories Verbatim

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 10.2; 11.2; 20.13, and its section 17 decision 018 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Earlier proposals retained selected SARIF, renamed files or excluded the aggregate report from storage. The owner explicitly superseded those ideas: copy the entire scanner-produced `megalinter-reports` directory as-is. Storage capacity is ample; complete evidence has greater value than premature optimization.

## Decision Drivers

- Preserve broad original evidence independent of downstream interpretation.
- Avoid transformation, selection and loss during collection.
- Treat scanner output as untrusted and prevent partial publication.

## Decision

- After scan output production is complete, use a trusted preservation operation to copy the entire `megalinter-reports` tree, including individual and aggregate SARIF, all logs, SBOMs, IDE files and auxiliary data. Preserve original relative paths, names and regular-file bytes.
- Do not move original files, rename, partition, normalize, merge, perform ETL or filter the tree during collection. Keep the manifest outside the copied tree. Stage and verify the copy on the destination filesystem, then atomically publish the destination generation; never overwrite published evidence.
- Do not follow unsafe symlinks, traverse outside the root, execute report content or preserve hazardous special objects/ownership blindly. Reject or explicitly record unsafe/incomplete preservation. Retain available safe diagnostic output from failed scans with coverage/failure metadata.
- Consumer selection is independent: DD receives validated original individual analyzer SARIF only; the aggregate is retained but not ingested. Compression and post-processing are deferred.

## Considered Alternatives

- Selective copying and filename normalization were originally considered to simplify ingestion; rejected because they destroy or alter context and couple evidence retention to one consumer.
- Moving files or compressing immediately was rejected because the user prefers complete copying, capacity is not a present issue, and replay/recovery would become more complicated.

## Consequences

### Positive and expected outcome

Future consumers, troubleshooting and integrity verification have access to original evidence; downstream selection does not mutate collection.

### Costs and risks

Full reports can contain sensitive data and require protected storage. Unsafe objects and interrupted copies require defined failure semantics; copying complete output is not proof of complete analysis.

## Compatibility and Migration

Earlier illustrative transformed layouts are superseded by this decision. Original tree and filenames are stable inputs; consumers must not depend on a synthetic normalized report tree. A future archive format requires separate validation and governance.

## Open Questions and Follow-Ups

Use the supplied MegaLinter fixture (33 files, including root aggregate, 11 individual SARIF candidates, logs and auxiliary files). Verify exact hierarchy/bytes, interrupted copy, unsafe objects, complete and partial output, atomic visibility and consumer exclusion of aggregate/auxiliary artifacts.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021: Establish Retention, Backup, and Recovery Responsibilities](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
