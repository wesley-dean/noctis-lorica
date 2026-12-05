# ADR-123: Establish Bounded Managed Scan Portfolio Integration

Date: 2026-12-04

## Status

Accepted

## Context

Task #165 completes the decomposition into durable scan checkpoint
evidence (#328), single-generation managed execution (#329), and bounded
portfolio integration. ADR-099 bounds local worker waves; ADR-100 governs
continuation, ADR-101 requires complete expected coverage, and ADR-122
retains the last positively observed checkpoint on uncertain effects.
A worker returning normally does not imply successful analysis or safe
continuation. A preselected lookahead must not bypass an admission stop.

## Decision Drivers

- Bound concurrent work while preserving independently useful results.
- Reconcile outcome references with exact original durable checkpoints.
- Preserve missing required work and deployment integrity failures.
- Avoid new persistence, implicit recovery, and distributed claims.

## Decision

Introduce execute_scan_portfolio for one original run and one selected
scanner instance. Accept the original independent header digest, complete
ordered tuple of required project UUIDs, and at most one PlannedScan per
expected project, containing the exact ScanJob, expected prior checkpoint
digest or explicit creation, and expected ordered analyzer IDs. Require
a separately trusted verifier of original inventory identity/digest,
eligibility mapping, completeness and resolved baseline/worker/workspace
policy against the loaded original header. This is a trusted composition
port, not an inventory loader or proof derived from returned scans.
Reject invalid, duplicate, cross-run, unexpected, or incompatible jobs
before submitting any work. Missing selections remain absent required
work. Bound the finite input to 10,000 projects; no unbounded executor
queue or copies of all checkpoint bytes are retained. Project UUID
is the aggregation unit token for this single scanner; a separate
deployment integrity obligation uses a distinct fixed token.

Use the existing ScanWorkerPool with its deployment, instance, vendor,
per-job and supervisor limits. Serialize pools that share a resource
budget; no distributed or multiple-scanner scheduler is introduced.
Add an optional last-mile admit_wave callback to ADR-099, evaluated
after prior wave drain and before submission, including retained
lookahead. Standalone worker callers retain their existing behavior.
A failed gate stops admission, not already submitted work.

Bind the existing execute_managed_scan directly for each allocated
workspace using its exact original selections. The trusted per-job
collaborator binder supplies the ADR-120 execution port, timestamps,
provenance, containment, no-effect proof and optional explicit retry
authority; it cannot override scope or portfolio guards. Caller owns
independent original and current authority, exclusive operation
ownership, protection and retention exclusion. Collaborators must be
thread-safe and bounded under coordination. Require current exact
authorization, shared integrity and independence from all contained
failures from earlier drained waves before each managed attempt and
through its consequential boundaries. An authorization/dependency
denial does not invoke managed execution; record denied required work.
A failed shared integrity observation is latched across the portfolio.
An unknown local effect stops the next wave but does not automatically
invalidate other independently protected in-flight evidence.

Independently verify former-writer quiescence through both the managed
and worker boundaries. Match each returned managed outcome to the exact
job and workspace, reload its last positively observed checkpoint under
normal coordination, compare exact record, original header, schema and
generation identity. Retain compact project, generation, workspace and
checkpoint key/digest references and project disposition. A reread is
not a new artifact verification or current delivery authorization.
Terminal successful or contained failed outcomes require matching
version-two terminal evidence. Unknown or mismatched checkpoint,
quiescence, allocation, shared integrity or coordination evidence
stops further waves. Already submitted attempts drain and their
outcomes remain recorded when available; no forced cancellation,
implicit retry, deletion, or second persistence mechanism.

Project validated checkpoint histories into ADR-101 classifications,
preserving order, and append the invocation classification when it
differs from the last durable classification. Do not rewrite historical
records. Aggregate against the entire expected project tuple, not just
returned outcomes; missing required work remains explicitly absent.
Include a separate deployment-level portfolio-integrity obligation that
fails when admission stops on unknown integrity, even if every returned
project completed. Return ordered observed compact references and the
aggregate with missing units. A rejected plan fails before execution.
A previously confirmed attempt cannot be repeated by this operation;
reentry is rejected conservatively rather than automatically adopting
historical completion. Independently authorized recovery/evaluation
remains a separate boundary. No consumer, CLI, Jenkins, automatic
cleanup or phase checkpoint publication occurs here.

## Considered Alternatives

- Submit every project to an executor: rejected because pending work
  would bypass bounded resource and subsequent admission decisions.
- Stop by closing the iterator on first failure: rejected because
  it could discard outcomes from already admitted independent work.
- Treat every returned worker as complete: rejected because transport,
  analysis coverage and durable preservation are distinct.
- Duplicate checkpoints or publish a second portfolio record: rejected
  because existing immutable generation and managed checkpoint evidence
  remain the authoritative per-project records.
- Infer the plan from dispatched projects: rejected because omitted
  required work would appear successful.

## Consequences

The scanner-side application now has a finite bounded integration
boundary; independent contained failures can coexist with confirmed
published results. Waves may conservatively leave capacity idle, and
a blocked dependency can withhold later work. Compact results retain
exact references rather than whole checkpoint records; aggregate
history projections are bounded by the finite plan and checkpoint
history limits. Original inventory validation and current authority
remain trusted prerequisites; local fixture success is not evidence
of real daemon resource enforcement, NFS durability or cross-runner
coordination. Operational CLI/Jenkins wiring and consumer admission
remain separate.

## Compatibility and Migration

No durable record, manifest, plugin protocol or configuration schema
change. The optional worker admission callback preserves existing
callers. No implicit migration, new dependencies or remote operations.

## Related Decisions

- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-099](ADR-099-establish-bounded-local-scan-worker-admission.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-122](ADR-122-establish-single-generation-managed-scan-composition.md)
