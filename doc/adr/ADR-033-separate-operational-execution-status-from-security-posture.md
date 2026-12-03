# ADR-033: Separate Operational Execution Status from Security Posture

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 11.4; 12.3; 13.3; 15.1; 2.2, and its section 17 decision 032 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Noctis coordinates observation and delivery rather than determining whether source is secure. The operator wants failure notifications for incomplete required work while valid findings remain accessible in DD. DD owns analyst triage and disposition. Future FIP analysis may use observations as one evidence source but cannot infer actual incident frequency from scanner findings alone.

## Decision Drivers

- Separate execution success, coverage, finding counts and human disposition.
- Avoid false claims of security, verification or remediation.
- Maintain useful reporting and appropriate external ownership.

## Decision

- Report operational outcome according to whether required authorized discovery, scanning, preservation and consumption completed truthfully. Severe findings do not by themselves fail execution; a successful zero-finding observation does not establish security. Incomplete required observation or delivery is a failure even when some results are available.
- Expose structured run/project/analyzer coverage, exclusions, errors, confirmed and indeterminate delivery, attempts and safe resume context separately from finding severity/count. Do not invent results for missing observations. Notifications are operational signals, not a claim of security posture.
- Preserve DD authority over human verification, false-positive classification, accepted risk, and mitigation/disposition. Noctis supplies observations; it must not silently assert analyst verification, infer remediation from absence or replace a vulnerability management system.
- Do not claim scan-derived results demonstrate actual reductions in security incidents or policy compliance. Such conclusions require additional evidence and separately governed analysis; FIP integration is deferred.

## Considered Alternatives

- Using a severity threshold as nightly pipeline failure would conflate the discovery of vulnerabilities with failure to observe them.
- Treating successful execution as a clean bill of health, or assigning human triage from scanner presence/absence, was rejected as unsupported.

## Consequences

### Positive and expected outcome

Operators can distinguish a healthy observation pipeline from the security posture it observes, and analysts retain responsibility for finding disposition.

### Costs and risks

Independent dimensions require clear summaries and documentation. Partial coverage and unknown states complicate simple dashboards and trend comparisons.

## Compatibility and Migration

Keep operational result and observation/finding metadata distinct in interfaces and consumers. Any later policy-gating or remediation feature requires independent authorization and ADR review, without changing the meaning of existing execution outcomes.

## Open Questions and Follow-Ups

Verify complete severe-finding runs, complete empty observations, incomplete required runs, expected skips, and actual analyst disposition persistence. Confirm summaries and notifications do not leak sensitive finding details or overstate security conclusions.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-034: Define Initial Integration Scope and Extension Policy](ADR-034-define-initial-integration-scope-and-extension-policy.md)
