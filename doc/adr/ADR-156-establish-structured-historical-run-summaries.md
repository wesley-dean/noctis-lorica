# ADR-156: Establish Structured Historical Run Summaries

Date: 2026-12-05

## Status

Accepted

## Context

ADR-022 requires durable operation and attempt evidence. ADR-026 and
ADR-033 distinguish incomplete required work from findings and security
posture. ADR-101 aggregates independently expected work; ADR-141 and
ADR-142 establish bounded protected checkpoint enumeration and original
evidence verification. Task #196 needs a versioned diagnostic projection
without repeating processing or granting recovery authority.

The version-one discovery inventory records availability, eligible
projects and observation counts. It does not retain an attribution of
new registrations to that discovery attempt. Consumer checkpoints
record delivery attempts and binding evidence, but shared Product and
Engagement intent records are permanent, not necessarily attributable
to a particular run. Treating all available projects as new, or a
recorded binding as a confirmed provisioning event, would be misleading.

## Decision

Provide inspect_run_summary over one explicitly selected original run
and independently retained header digest. Reuse verify_resume_evidence
and its protected inventory, historical generation and checkpoint
verification boundaries. Do not introduce another namespace enumerator,
execute plugins, resolve credentials, reconcile effects or update records.
Require independent bounded local read authority and integrity,
former-writer and retention protection for the entire invocation.

Accept independently selected exact checkpoint expectations, each
required or explicitly excluded with a fixed policy reason. An
independent verifier corroborates complete expected coverage against
original evidence. An empty or unverified expectation set is not
implicitly complete. Preserve unexpected observed checkpoints as
unplanned work and mark the plan unverified. Report missing expected
checkpoints explicitly; do not require them to exist before observing
the namespace. The ADR-142 managed discovery checkpoint and original
evidence requirements remain mandatory. An independently selected
exclusion cannot erase an attempted obligation. Reuse ADR-101
aggregation of validated historical state projections, preserving
earlier attempts and failure evidence without inferring containment.
The combined status remains failure if the selected discovery inventory
is absent, partial or failed. Checkpoint status is separately reported.

The canonical version-one summary contains original run and header
references, expected coverage status, current operational status,
discovery account and namespace coverage, admitted observation counts,
eligible project count, registered availability, fixed exclusion and
failure reasons, historical inventory references, checkpoint state
counts and operation histories. Namespace ordinals preserve the
original account-local declaration order without exposing names.
Analyzer coverage preserves expected analyzer identities, status,
fixed reason, SARIF support and whether an individual artifact is
recorded. No finding count, severity, source repository details,
artifact path, raw binding, credential reference, native operation ID,
or arbitrary exception is included.

Delivery history distinguishes recorded binding presence and durable
delivery disposition. New registrations and run-attributed shared
provisioning outcomes are explicitly null when the existing durable
schemas cannot establish them. An independently governed future
provenance extension is necessary to report those historical facts.
Do not infer them from registry availability, filesystem timestamps,
or a later successful import.

Conservative fixed retry context describes what evidence requires
inspection, reconciliation or separate explicit admission. It is not
a current authorization decision, automatic retry, or assertion of
remote no-effect. Earlier events remain visible. Use the existing
disclosure guard on the complete projection and bound canonical output
to 32 MiB, in addition to the existing underlying evidence limits.
Recheck current read protection and the independent plan observation
before returning. Invalid or unsafe evidence produces a fixed failure.

## Alternatives considered

- Derive expected work from observed checkpoints: rejected because
  missing required work would disappear.
- Report successful checkpoints alone: rejected because partial and
  indeterminate historical observations remain significant.
- Count available projects as newly registered or infer provisioning
  from delivery bindings: rejected for lack of run-attributed evidence.
- Serialize complete durable records: rejected because of disclosure
  and diagnostic boundary concerns.
- Admit recovery during inspection: rejected because inspection
  establishes neither current eligibility nor operation authority.

## Consequences

The summary is a read-only historical operational projection, not an
independent work plan, a persisted authoritative result, a security
posture assessment or a recovery grant. The caller must independently
corroborate full expected coverage; the console and complete-run
composition remain separate tasks. Source data and all historical
records remain unchanged. The existing filesystem coordinator may
create empty rendezvous files. No persistent schema migration is
introduced. Live providers and distributed storage are not qualified
by offline fixtures.

## Verification

Exercise actual protected checkpoint and inventory reads, failed
account and expected exclusions, missing required work, partial
analyzer coverage, multiple attempts, indeterminate delivery,
unexpected and unverified coverage, corruption, authority withdrawal,
bounded output, and omission of sensitive finding and native data.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-141](ADR-141-establish-bounded-run-checkpoint-inventory.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
