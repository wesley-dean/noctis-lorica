# ADR-158: Compose Independently Authorized Complete Application Run

Date: 2026-12-05

## Status

Accepted

## Context

ADR-004 and ADR-005 distinguish independently callable phases from
external scheduling. ADR-022 and ADR-026 preserve original attempt
history and allow independent continuation only after established
containment. ADR-150 and ADR-152 through ADR-154 supply independent
consumer, discovery and scan runtime boundaries. ADR-156 supplies
read-only historical summaries. Task #198 needs their application
composition in dependency order without Jenkins or child-job triggers.

A downstream authority cannot be manufactured from a successful
return or precomputed for an inventory or generation that does not
yet exist. Complete-run execution must preserve the original run and
exact independently established phase selection at each handoff.

## Decision

Expose RunOrchestrator as a single-use application use case for one
explicitly preselected new run, one independently selected scanner,
and one named DefectDojo consumer. The run UUID must already be
bound to independent new-run discovery authority. Reject an existing
header selection, downstream checkpoints before new work, scanner
selection substitution and reuse of the invocation. Reuse
DiscoveryRuntime to create the immutable original header and
discovery checkpoint. All three phase declarations are required.
No implicit resume, replay, rescan, retry or recovery is introduced.

Supply separate protected discovery selection, trusted bounded
independent scan and consumer selectors, current deployment and
UUID settings, scanner supervision, and independent original
read, shared integrity, writer/retention protection and handoff
authorization collaborators. The selectors run outside application
locks and receive verified original evidence, never an authorization
grant. They obtain the exact downstream selections from the
independent issuer; they must not generate evidence by reflecting
the candidate inputs. The application does not poll, wait
automatically, mint grants, resolve credentials itself or invoke
external job scheduling. Underlying phase runtimes continue to
enforce their independent authorities and last-mile controls.

After discovery, verify original checkpoint, header and immutable
inventory through ADR-142. A terminal partial discovery may proceed
only under independent handoff authorization and the scan runtime's
own per-candidate checks. Missing original inventory stops downstream
work. The independently selected ScanRuntime consumes the same
run and inventory, with the selected scanner and no prior scan
checkpoint. Reject shared integrity loss, stopped portfolio or
unverified coverage before any consumer selection.

Reobserve original evidence and match every scan candidate against
the retained inventory. Offer only complete individual analyzer
artifact references from verified successful current scan checkpoints
of this run and scanner. A partial or failed scan is not a delivery
source, even if some of its analyzers recorded artifacts. Other
successful projects may proceed under independent handoff containment
and dependency verification. The independently supplied consumer
plan must cover exactly the offered project/scanner/analyzer
identities and exact same-run source artifact references, with no
prior delivery checkpoint or substituted source. An optional delivery
may be excluded only by the governed consumer runtime. Empty offered
coverage still requires an independently selected empty consumer plan
and runtime verification; it is not implicit phase success. Invoke
ConsumerRuntime once, using its separately protected authority.

Reobserve original evidence after selection and delivery. Require
exact returned consumer coverage and confirmed durable successful
checkpoint and artifact correlation; unexpected or changed original
records fail closed. Preserve missing, denied and incomplete work.
Latch lost shared protection within the orchestration invocation.
Do not attempt downstream work after uncertain or stopped scanning.
Do not treat an incomplete consumer result as success.

Return a fixed RunResult with run UUID, observed header digest when
available, separate phase statuses, stopped indicator, overall
operational status and ADR-156 summary when independently available.
Reuse inspect_run_summary with exact expected checkpoint obligations
and a separately supplied complete-coverage verifier. Preserve
unplanned and absent work, expected exclusions and all durable
attempt histories. A failed or stopped phase, missing summary,
unverified coverage or incomplete required work prevents success.
If the original evidence cannot safely be read, return failure with
no summary rather than infer no effects. A partial scan remains a
run failure after successful independent delivery.

## Alternatives considered

- Use Jenkins or child-to-child jobs for phase dependencies: rejected
  because orchestration belongs at the application boundary.
- Use one static phase authority or infer downstream authorization
  from success: rejected because independent exact evidence is
  required after original publication.
- Deliver artifacts from partial source generations: rejected under
  the existing successful-scan delivery contract.
- Infer completeness from observed checkpoints or omit failed work:
  rejected because missing obligations would become success.
- Automatically retry or resume after a stop: rejected because
  uncertain effects and new-run execution have different authority.

## Consequences

The first complete-run use case supports the existing single-scanner
portfolio and one independently named consumer. Multi-scanner and
multi-consumer composition is not silently inferred. An independently
authenticated issuer and external supervisor must supply current
phase selections and handoff controls; local code cannot establish
distributed fencing or live provider qualification. No durable schema
changes or separate authoritative aggregate record are introduced.
Attempt histories remain in the existing durable phase records.
The invocation aggregate is returned, not represented as a persisted
original invocation status. CLI exposure and explicit recovery
selection remain task #199.

## Verification

Offline composition tests use actual synthetic forge and scanner
executables, Git revision verification and protected original
registry/checkpoint/inventory/report stores. A synthetic consumer
application port records fictional delivery outcomes against exact
offered artifacts, using the actual checkpoint store. Native consumer
execution and semantic receipts have separate existing offline
runtime coverage. Exercise complete phase order, successful independent
delivery after partial scan, lost shared protection, missing
quiescence, incomplete consumer selection and refusal to repeat.
This does not establish a live full-toolchain end-to-end qualification.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-150](ADR-150-compose-independently-authorized-named-consumer-runtime.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-153](ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-156](ADR-156-establish-structured-historical-run-summaries.md)
