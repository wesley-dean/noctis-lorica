# ADR-135: Establish Empirical DefectDojo Triage Preservation Boundary

Date: 2026-12-05

## Status

Accepted

## Context

Task #179 extends the disposable, operator-run POC C from ADR-107.
The recorded API schema identifies DefectDojo 3.5.400. The operator
supplied two journals, including one stopped after HTTP 400 for a
generic mitigation PATCH and a complete second experiment. Review
the [selected evidence](../../tests/fixtures/empirical/defectdojo/triage.md)
for exact scope, observed dispositions, and original journal digests.

## Decision

Retain the ADR-107 conservative baseline: minimum_severity Info,
verified=false, close_old_findings=false,
close_old_findings_product_scope=false, push_to_jira=false,
auto_create_context=false and do_not_reactivate=true for reimport.
Supply these explicitly, not through caller-controlled overrides.
The eight successful observed imports/reimports reported explicit
deduplication completion and correlated new history records. Under
these fields the observed finding IDs, hashes and selected analyst
dispositions persisted across identical, reduced, valid empty and
returning positive Trivy reports. A separate empty Semgrep reimport
changed only its own history. Keep the original identity, evidence,
authority and completion requirements; these observations do not
provide a new completion signal.

Preserve analyst ownership: the application must not automatically
verify, mark false positives, accept risk, mitigate, reactivate or
otherwise change human disposition. The experiment used explicit
analyst operations only in a disposable context, not application
behavior. In particular, the false-positive action also resulted
in mitigation state; do not infer that disposition flags are
independent. Risk acceptance used an exact finding ID and remained
associated with that finding. The close endpoint set mitigation
in the observed case; it is not an application endpoint.

Do not infer remediation from disappearance, reduced scope, empty
reports or successful import statistics. Only independently complete
eligible individual original SARIF may be submitted under ADR-106
and ADR-116. Missing and failed reports are not empty reports.
A deliberately derived subset is a test control, not eligible
production evidence of a new source revision. Keep automatic
closure disabled, including product-wide closure. A malformed
submission returned 400 with no observed change to selected
findings or histories; this does not generalize to all failures.
Do not retry ambiguous remote effects or weaken ADR-134.

## Considered Alternatives

- Enable automatic closure for empty or reduced reports: rejected
  because those observations cannot establish remediation, and
  closure-enabled behavior was not tested.
- Automatically restore or overwrite analyst flags: rejected
  because analyst ownership and provider semantics are independent
  of scanner observations.
- Generalize the result to all report types and provider versions:
  rejected because the experiment covers only a narrow observed
  baseline and an empty independent Semgrep stream.

## Consequences

The next policy implementation can enforce explicit conservative
parameters and reject unsupported or contradictory inputs. A
persisting finding may be inactive, mitigated or risk-accepted even
when a subsequent scan still reports it; scanner results and human
disposition are distinct. Do not treat an unchanged finding count
as proof of successful deduplication.

## Compatibility and Migration

No production implementation or schema change is introduced.
Evidence is bounded to the tested 3.5.400 installation, observed
Trivy report shapes and empty Semgrep report. The loopback HTTP
experiment does not supersede HTTPS or scoped transport governance.
No production permission or concurrent-writer qualification is
established.

## Open Questions and Follow-Ups

Positive overlapping analyzer streams, changed-source scan coverage
rather than a derived subset, risk expiry, closure-enabled behavior,
other versions, permission boundaries, concurrent writers and
production TLS remain unqualified. The conservative mapper and
confirmed initial/recurring import implementation remain separate
approved tasks #180, #176 and #178. Feature 12 is deferred until
the MVP is operational.

## Related Decisions

- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-116](ADR-116-establish-bounded-individual-sarif-selection.md)
- [ADR-134](ADR-134-establish-explicit-durable-defectdojo-import-recovery.md)
