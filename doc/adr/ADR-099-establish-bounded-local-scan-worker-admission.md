# ADR-099: Establish Bounded Local Scan Worker Admission

Date: 2026-12-04

## Status

Accepted

## Context

Task #164 provides bounded local execution before the integrated scan
use case (#153) and dispatch/preservation orchestration (#165).
ADR-025 requires bounded workers and resources, ADR-026 requires
independent safe continuation, and ADR-029 requires isolated workspaces.
ADR-053 defines effective execution limits, ADR-095 defines scanner
resources, and ADR-097 defines raw container execution and cleanup.

## Decision Drivers

- Limit concurrent admitted attempts and outstanding work.
- Respect original effective instance policy and narrower project limits.
- Avoid shared working directories and implicit credential access.
- Reserve supervisor time for container cleanup.
- Stop new admission when resource ownership is uncertain.

## Decision

Provide a local worker pool for one independently selected deployment
and reference scanner instance. Its maximum is the smaller of the
resolved deployment-wide worker count and deployment-level instance
worker count, each within 1-256. A job contains original generation
identity and project-resolved scanner selection. Require matching
deployment, scanner instance, implementation and unchanged vendor
policy. Respect each job's resolved worker count as an additional
admission ceiling, never as permission to exceed the pool maximum.
This is a local execution limit, not a replacement for ADR-053
numeric precedence or a cross-process scheduling contract.

Consume jobs lazily in bounded waves. Admit at most the smallest
applicable ceiling among the current wave's jobs and the local pool.
A narrower lookahead job that cannot join waits for the next wave.
Retain at most one lookahead beyond the current wave and no unbounded
executor queue or accumulated result list. Yield outcomes in completion
order within a wave and drain the wave before admitting the next.
The conservative wave boundary can leave workers idle behind a slow
attempt; it trades throughput for straightforward resource accounting
and predictable narrower-policy admission. Reject overlapping iteration
on the same pool. Trusted orchestration must not create overlapping
pools sharing the same resource budget; cross-runner and phase-wide
scheduling remain Feature 9 and #165 responsibilities.

Allocate one fresh exclusive scan-<random UUID hex> directory beneath
the independently selected existing protected workspace root. Use
descriptor-relative creation, no-follow directory opens, private
0700 modes, and local root/directory identity checks. Reserve empty
source and output siblings compatible with ADR-085 and ADR-097.
Keep source and outputs separate from the trusted control-plane
working directory. No shared mutable checkout, current directory
or per-attempt environment mutation is used. Caller owns protected
ancestors and nonoverlap with persistent storage. Retain workspaces
including failures; do not recursively remove, repair or reuse
partial allocation. Cleanup and quarantine remain independently
authorized orchestration responsibilities.

Use the already resolved per-attempt timeout and immutable typed
resource policy. The reference invocation helper requires the same
generation, instance, original run identity, vendor policy, timeout
and exact allocated workspace paths as the admitted job. It delegates
to the existing plugin runner with no credential reference, grant or
provider, and an explicit trusted working directory outside workspace.
The existing ADR-097 adapter passes the resource controls to Docker
and independently validates its complete launch envelope. The caller
still verifies original checkout, current authorization, configuration
identity and other request fields.

Reserve 30 seconds beyond the raw attempt timeout in the outer plugin
supervisor: 15 seconds for the ADR-097 cleanup command and 15 seconds
for process transport, preparation and other cleanup overhead. The
existing plugin protocol maximum is 86400 seconds. Reject raw
timeouts above 86370 at this reference worker boundary rather than
silently shorten the configured budget or omit cleanup time. This
allowance is an initial policy, not a guarantee that blocked filesystem
or daemon calls finish. The trusted operation collaborator must use
a governed subprocess boundary with the admitted timeout. A Python
thread cannot safely be forcibly terminated, and the pool does not
claim to impose a timeout on arbitrary callbacks.

Collect local dispositions returned, failed, timed_out or blocked,
with the independently observed quiescence flag and optional opaque
response/workspace. Returned does not mean successful scan coverage.
Suppress exception text; do not persist raw output in this worker.
A localized failure or timeout with independently established former
writer inactivity does not prevent independent later work. Verify
quiescence after every attempted operation, even if it returns normally
or raises. An exception or nonliteral true from that verifier is
uncertain. Workspace allocation failure is also unsafe continuation.
Drain already submitted attempts, report their outcomes, and raise
before admitting further waves if any quiescence or allocation is
unverified. A lookahead job may have been read but not started.
Do not treat a released thread or killed plugin process as evidence
that a daemon-owned container stopped. Iterator closure stops new
admission and waits for submitted attempts; no automatic retry or
forced thread cancellation is introduced. The caller owns durable
checkpoints and independent current authorization, and must halt on
broader storage or integrity failures under ADR-026.

## Considered Alternatives

- Submit the entire inventory to an executor: rejected due to
  unbounded queued jobs and retained workspace/result metadata.
- Allow arbitrary overlapping pools: rejected because local ceilings
  would no longer bound admitted work.
- Treat thread timeout or return as container termination: rejected
  because daemon-owned execution can outlive its client.
- Reuse directories after a failure: rejected because stale evidence
  and possibly active writers can contaminate a later attempt.
- Force project limits into a single immutable global value: rejected
  because narrower effective policies must remain meaningful.

## Consequences

The initial worker boundary supports bounded and inspectable concurrent
attempts and independent localized failures. Conservative waves may
reduce throughput. Retained workspaces require operator capacity and
reviewed cleanup. Synthetic tests exercise genuine local thread
concurrency and the reference invocation budget; existing ADR-097
tests exercise the resource argv. Actual daemon resource enforcement,
cleanup, shared-storage behavior and measured deployment throughput
remain unverified.

## Compatibility and Migration

No deployment, checkpoint or scanner wire schema change. The new
reference worker composition requires the raw timeout to leave room
within the existing outer protocol ceiling. No new dependency or
durable state migration is introduced.

## Open Questions and Follow-Ups

- #153 integrates current authority and exact-revision scan invocation.
- #165 dispatches inventory, preservation and durable per-project outcomes.
- Feature 9 owns cross-runner scheduling and shared resource coordination.
- POC B must demonstrate actual resource enforcement, isolation and
  measured behavior before consequential execution.

## Related Decisions

- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
