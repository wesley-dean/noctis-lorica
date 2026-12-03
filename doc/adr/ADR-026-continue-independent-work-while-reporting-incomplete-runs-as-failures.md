# ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 7.3; 11.4; 13.3; 13.4, and its section 17 decision 025 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner explicitly rejected UNSTABLE as the terminal result for partially successful nightly work. Valid independent results should still be delivered, then an incomplete required run must fail and notify the operator. A forge account error or one failed analyzer need not invalidate trustworthy work from unrelated projects.

## Decision Drivers

- Retain useful valid results through localized failure.
- Truthful failure aggregation and actionable operator notification.
- Fail closed when shared integrity or authorization makes work unsafe.

## Decision

- Continue independently safe and authorized discovery, scanning, preservation and consumption after localized account/project/analyzer/import errors. Preserve available diagnostics and consume only validated independent observations.
- Fail affected work when authorization is absent or current lifecycle prohibits processing. Stop affected or broader unsafe work on corrupted registry, wrong/unavailable storage, invalid required coordination or other shared integrity failures; do not fabricate observations.
- Return structured outcome summaries and nonzero status when required discovery, observation, preservation or consumption remains incomplete, even if valid findings were delivered. Jenkins reports FAILURE and notifies the operator after safe work is collected; do not substitute UNSTABLE.
- Distinguish expected policy exclusions and legitimate inapplicability from incomplete required work. Security finding severity/count alone is not an operational failure. Preserve original failed-attempt history even when a subsequent resume succeeds.

## Considered Alternatives

- Fail-fast across the entire portfolio would unnecessarily discard independent useful observations.
- Reporting partial success as UNSTABLE or success was superseded by the explicit owner requirement; reporting all findings as operational failures confuses posture with workflow execution.

## Consequences

### Positive and expected outcome

Operators receive useful findings and an unmistakable failure signal for incomplete work.

### Costs and risks

Failure aggregation requires carefully defined dependencies, coverage and safe stop boundaries. Some shared failures necessarily prevent further work.

## Compatibility and Migration

CLI and orchestrator must agree on outcomes and exit semantics; wrappers must not mask incomplete work. No existing deployment or exact exit-code vocabulary is established.

## Open Questions and Follow-Ups

Verify failed account with other valid results, failed scanner/analyzer, partial imports, no valid output after failure, expected exclusions, corruption, revoked authorization and complete scan with severe findings. Demonstrate actual Jenkins FAILURE and notification while valid findings are available in DD.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-004: Establish Independently Executable Processing Phases](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033: Separate Operational Execution Status from Security Posture](ADR-033-separate-operational-execution-status-from-security-posture.md)
