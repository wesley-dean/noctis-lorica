# ADR-159: Expose Complete Run CLI and Explicit Phase Resume

Date: 2026-12-05

## Status

Accepted

## Context

ADR-158 composes actual independent phase runtimes through an application
orchestrator. ADR-004, ADR-005 and ADR-022 require independent execution
and explicit recovery without Jenkins. ADR-024 separates resume, retry,
replay and rescan. ADR-143 supplies the explicit recovery application
boundary, while ADR-151 and ADR-155 expose independently authorized
consumer, discovery and scan commands. Task #199 exposes the complete
application use case and explicit original-phase selection.

The exact downstream selections cannot be fully specified before new
discovery and scan evidence exists. A console must not calculate authority
from the result, treat a directory as a grant, or poll indefinitely for
a later selection.

## Decision

Expose noctis run for a new independently selected original UUID, with
explicit configuration, deployment/storage/registry identities, named
scanner and consumer, independently pinned discovery authority and issuer
directory, selected controller identity, protected run-control directory
and separate scan supervision directory. Reuse governed current
configuration resolution and actual UUID project settings, read-only
storage observation, explicit reference schema validators and keyed live
environment. The console does not manufacture a new UUID or resolve
credentials. Compose the actual RunOrchestrator once.

Provide a protected local current run-control observer for ADR-158's
independent collaborators. Each version-one query binds the new discovery
scope, discovery authority digest, controller, named scanner and consumer,
claim and exact detail. The independent authenticated producer publishes
the query-keyed record; the runtime reads it through the existing
protected directory observation mechanism. Require exact canonical query
equality, record identity, affirmative current validity of at most five
minutes and closed field validation. No implicit polling, network
controller invocation or fallback selection. The operator must ensure
trusted ancestry, producer authenticity and runtime exclusion from
producer access, including child processes and all runtime/control
workspaces. Local file checks do not establish external control
enforcement. Reject control and supervision directory overlap with
storage or workspace roots; the existing scan runtime additionally
checks its own control directory.

Read claims select the exact original header, inventory attempt or
generation. Protection is a separately established current shared
integrity and writer/retention observation. Handoff claims select exact
original header/inventory/checkpoint/manifest references and a digest of
the ordered delivery offers; scan and consume handoffs include the
independently issued downstream authority selection and, for consumption,
the separate consumer plan selection. Pin those selected paths and raw
digests across both handoff checks. The final independent coverage claim
binds the exact observed evidence and digest of expected obligations.
Neither observed records nor an application-generated query establishes
the independent facts. The producer must independently obtain actual
observations and make records available at the appropriate handoff.
No application-side record creation or waiting occurs.

Expose noctis resume discover, noctis resume scan and noctis resume
consume as explicit single-phase original selection. These are the
supported one-phase ranges and dispatch through the same existing
independent phase CLI composition, including exact header and run UUID,
current phase authority and original evidence. Discovery resume requires
an exact pending original selection, not --new-run. Scan and consume
use the existing governed selection and verified confirmed-work handling.
Reject a multi-phase range, omitted original run, implicit latest,
unrestricted force, replay or rescan. A running or indeterminate
effect requires independent exact reconciliation under ADR-143 and
related decisions before subsequent phase execution. The console does
not expose a generic effect-reconciliation command with fabricated
provider or former-writer collaborators. Sequential recovery uses separate
independently selected phase invocations, not a guessed phase range.

Emit a guarded version-one result with original UUID, observed header
digest, overall and separate phase statuses, stopped flag and safe
historical summary or null. Support text and JSON with a bounded
64 MiB rendered presentation. Use ADR-038 exit statuses: zero only for
complete required run work, one for incomplete or unavailable execution,
two for invalid syntax and three for invalid required configuration.
Resume retains the selected phase's existing diagnostic contract.

## Alternatives considered

- Precompute downstream authority from discovery inputs: rejected
  because the exact original evidence does not yet exist.
- Invoke an issuer command or wait for a record: rejected because that
  introduces unbounded timing and ambiguous producer trust.
- Expose arbitrary multi-phase resume or force flags: rejected because
  they bypass separately established original work and effect boundaries.
- Duplicate runtime implementations in the CLI: rejected; the existing
  application boundaries govern actual work and recovery.

## Consequences

A complete new-run console invocation and explicit single-phase resume
are available without Jenkins. The external controller and supervisor
must independently produce current exact observations; neither is
implemented or qualified by this change. Native effect reconciliation
remains the explicit application boundary and requires separately
selected provider/current protection collaborators. No durable schema
changes or persisted invocation aggregate are introduced.

## Verification

Use actual protected query-keyed control records for selection,
expiry, permission and mismatch tests. Exercise the actual complete
application orchestration with offline discovery and scanning and the
existing synthetic delivery port; verify success and incomplete exit
status. Exercise actual original scan and native consumer resume
fixtures, confirmed delivery without repetition, missing control and
invalid phase selection. Live full-toolchain qualification remains separate.

## Related decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-158](ADR-158-compose-independently-authorized-complete-application-run.md)
