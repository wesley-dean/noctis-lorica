# ADR-032: Distinguish Complete, Partial, and Failed Security Observations

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 11.1; 11.2; 11.4; 16.1, and its section 17 decision 031 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

MegaLinter can produce individual SARIF, aggregate SARIF, logs and auxiliary outputs. The supplied tree contains 14 analyzer logs and 11 individual SARIF candidates, but it does not establish why three analyzers have no matching SARIF or whether any particular report proves complete coverage. A scanner process can succeed despite missing evidence, or return nonzero because it found a vulnerability. Vulnerability intelligence also changes without a source commit change.

## Decision Drivers

- Truthful analyzer-level completeness and observation semantics.
- Preserve failed and partial diagnostic evidence; consume valid independent streams.
- Do not equate absence of a report with zero findings or remediation.

## Decision

- Model analyzer outcomes separately from source lifecycle and operational run status. Distinguish complete observations with findings, validated complete observations without findings, legitimate exclusions/inapplicability, partial and failed analysis, and missing or unknown evidence. Record actual expected analyzer coverage, output support, execution evidence and reasons.
- Interpret the installed MegaLinter version's exit, log, analyzer status and report semantics in the scanner plugin. Neither file existence, syntactically valid SARIF, nor scanner exit alone proves complete analysis. Retain complete original output and available failed diagnostics with honest coverage metadata.
- Continue independently valid analyzer observations when other streams fail; mark incomplete required work as failure. A missing, incomplete or failed analyzer never implies that its prior findings were remediated. Disable automatic closure initially and require validated comparable scope and complete stream semantics before any later reviewed closure policy.
- Include unchanged source revisions in nightly scanning; rules, databases and other security inputs can change without source changes. Do not skip on Git SHA alone or claim a scan covers every asset, language or vulnerability.

## Considered Alternatives

- Treating missing reports as an empty successful result would permit false remediation and hide lost coverage.
- Using aggregate findings count or one scanner exit as the only observation status would hide failed streams. Skipping unchanged revisions was rejected because security intelligence changes independently of code.

## Consequences

### Positive and expected outcome

Coverage and finding trends can be interpreted without implying unsupported resolution; useful independent results remain available through partial failures.

### Costs and risks

Analyzer-specific semantics require actual-version validation and maintenance. Complete artifact copying is not equivalent to complete analysis; conservative unknown status can leave findings open.

## Compatibility and Migration

Version coverage and analyzer identities. Changing tools or configuration can make observations incomparable; record the change and never implicitly reset a finding stream. The fixture demonstrates output structure, not installed-version compatibility.

## Open Questions and Follow-Ups

POC B must exercise findings, valid empty output, unsupported/inapplicable analyzers, missing output, scanner/analyzer crash and timeout with actual configured MegaLinter. Validate the supplied tree and determine candidate SARIF suitability (including SBOM-related outputs) before ingesting. Use POC C to establish actual DD triage and closure behavior.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-033: Separate Operational Execution Status from Security Posture](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-036: Establish External Tool and Dependency Version Management](ADR-036-establish-external-tool-and-dependency-version-management.md)
