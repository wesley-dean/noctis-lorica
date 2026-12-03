# ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 6.3; 10; 11; 12, and its section 17 decision 010 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Scanner output contains different evidence types, including aggregate and individual SARIF, logs and SBOMs. The owner selected full-tree preservation and individual analyzer ingestion into DD; a future source-dependent consumer may have different requirements. The core must not encode product-specific parsing.

## Decision Drivers

- Separate observation, preservation and consumption.
- Preserve complete original evidence; select only validated supported artifacts for delivery.
- Express capability differences without speculative integrations.

## Decision

- Define generic scanner and consumer contracts under the executable plugin model. Scanners analyze a specific authorized source revision and report artifact directory, tool identity, execution and analyzer coverage evidence. Consumers declare supported artifact capabilities, select validated immutable inputs, provision destination associations and report confirmed outcomes.
- The core owns trusted publication, manifest/checkpoint and identity invariants; MegaLinter-specific report and status interpretation belongs to the scanner plugin and DD-specific parsing/remote associations to the consumer plugin.
- Make SARIF first-class for the MVP without equating every report or auxiliary file with a finding stream. Preserve entire output and keep selection separate. DD ingests validated individual analyzer SARIF, not aggregate or SBOM auxiliary files.
- Allow contracts to express a later consumer's requirement for exact source. DD ingestion does not require source checkout; do not implement guaranteed historical source retention or a speculative universal artifact format now.

## Considered Alternatives

- An aggregate-report-only or transformation-first interface would lose independent analyzer semantics and violate the final preservation decision.
- Hardcoded consumer requirements or source retention for future SQ were rejected as premature scope expansion.

## Consequences

### Positive and expected outcome

Additional consumers can use the same evidence boundary while preserving per-analyzer identity and independent recovery.

### Costs and risks

Capability negotiation, coverage and supported artifact semantics need careful validation; a file extension alone establishes neither completeness nor parser compatibility.

## Compatibility and Migration

Keep original artifact bytes and paths stable; version capability contracts and require explicit compatibility review. Future source-dependent consumers require validated retrieval and authorization; no existing supported consumer is assumed beyond the intended MVP.

## Open Questions and Follow-Ups

Use synthetic contract fixtures, actual MegaLinter report output and controlled DD import/reimport tests. Validate source capability and artifact eligibility semantics before stabilizing schemas.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-004: Establish Independently Executable Processing Phases](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-008: Establish Versioned, Language-Independent Plugin Contracts](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-034: Define Initial Integration Scope and Extension Policy](ADR-034-define-initial-integration-scope-and-extension-policy.md)
