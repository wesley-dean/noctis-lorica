# ADR-146: Compose Independent Named Consumer Delivery

Date: 2026-12-05

## Status

Accepted

## Context

Task #188 composes existing ADR-139/140 native delivery, ADR-144
retry selection and ADR-145 shared parent readiness. Individual
consumer execution must not rediscover or checkout source, invoke
a scanner, or depend on the previous workspace.

## Decision

Provide ConsumerPhase for one independently selected explicit
original run, header digest and configured consumer instance.
Validate original/current enabled and allowed consumer declarations,
require exact selected instance configuration and independent
installed adapter identity and version qualification. Other
deployment instances are not executed. The independently supplied
current source observations are local observations, not live source
requests. Existing adapter current lifecycle, authorization and
scoped client factories remain authoritative.

Accept an independently verified complete finite ordered expected
stream plan, explicit prior checkpoint digests or absence, exact
source checkpoint/manifest records and per-project parent plans.
Observe the protected run checkpoint namespace and select only
the named consumer; reject unexpected or stale records. Invoke
ADR-144 for exact pending and known failed selection. Confirmed
work and expected exclusions do not invoke delivery or provisioning.
Missing checkpoints and stream ordering state are not initialized
implicitly: require existing independently initialized records;
new stream initialization is a separate governed operator/composer
action. Explicit shared parent initialization uses ADR-145 only.

For a selected stream verify exact original source, reservation,
successful managed scan, original header plugin fingerprint,
manifest digest and actual individual SARIF bytes using existing
protected report selection under report-run coordination. Read
run-allocation records outside report-run coordination and recheck
the exact checkpoint and reservation afterward. Caller maintains
independent writer/retention exclusion and current publication
authority throughout delivery. Partial or failed scan evidence is
not eligible for ordinary delivery under ADR-094. No parser
qualification or provider compatibility is expanded.

Bind current native TestPlan to exact project, consumer, originating
scanner, analyzer, original source, required flag and selected
native Product Type. Prepare shared parents only for selected
eligible work with verified original artifact. Observe readiness
once per project in an invocation; a blocked shared parent
blocks dependent streams. Existing importers revalidate current
parent and stream evidence at each attempt. Resolve exact Test
under project-before-stream coordination using existing read-only
boundary. Select initial import for verified empty unbound slot,
recurring reimport for verified bound Test. Release locks before
calling the native importer, which independently repeats required
checks, acquires existing coordination, records exact intent,
enforces ordering and confirms semantic completion. No attempt
or mode fallback after failure; prior failed work alone receives
explicit retry selection. Verify exact returned durable record
and original history. No generic mutation or success callback
replaces existing native importer semantics.

Sequentially retain every expected outcome. Independent containment
and pairwise dependency independence are mandatory after any
incomplete unit; unknown shared integrity or containment stops
later admission. Current protection, selected configuration and
authority are rechecked at consequential boundaries. Output exact
checkpoint references and fixed operational dispositions, not raw
SARIF, credentials, or findings. A complete prior checkpoint is
historical completion, not new artifact or provider verification.
Missing, blocked, failed or indeterminate work contributes failure.
An uncertain publication requires independent inspection; no
automatic reconciliation, retry within an invocation or rollback.

## Considered Alternatives

- Run the scanner again for a missing artifact: rejected because
  independent consumer work uses original immutable generations.
- Use latest generation or names to find a Test: rejected because
  they do not establish original intent or native identity.
- Reset missing checkpoint/order or shared parent intent: rejected
  because this could duplicate remote effects.
- Parallel delivery or a single lock over the phase: deferred;
  sequential processing and existing narrow locks preserve
  coordination and inspectable failure boundaries.
- Deliver a complete analyzer from failed/partial scan: rejected
  for ordinary admission under the existing successful scan rule;
  changing that rule requires separate governance.

## Consequences

Independent named consumer execution has an explicit application
composition without implicit discovery, checkout or scanning.
Missing initialization, unsupported parser or unresolved intent
blocks the applicable unit. Concrete CLI/operator composition
must provide independently established initial checkpoint/order
scope, complete expected coverage and qualified current adapters.
No distributed fencing or live provider qualification is claimed.

## Compatibility and Migration

No persisted schema, provider policy, retry state machine, scanner
behavior or remote API changes.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-139](ADR-139-compose-confirmed-initial-defectdojo-import.md)
- [ADR-140](ADR-140-compose-confirmed-recurring-defectdojo-reimport.md)
- [ADR-144](ADR-144-select-exact-checkpoint-based-retry-work.md)
- [ADR-145](ADR-145-compose-explicit-shared-consumer-parent-readiness.md)
