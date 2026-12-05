# ADR-130: Establish Managed Discovery and Independent Scan Planning

Date: 2026-12-05

## Status

Accepted

## Context

Task #151 completes the application integration of repository discovery.
ADR-127 defines admitted registry reconciliation; ADR-128 preserves
immutable run/attempt inventory, and ADR-129 anchors and verifies that
inventory in a managed phase checkpoint. ADR-026 requires useful
independent work to continue through localized failures, while incomplete
required discovery must still fail the invocation. ADR-123 independently
governs bounded single-scanner portfolios. Their application composition
must not replace durable provenance with current enumeration or infer
scan permission from discovery.

## Decision Drivers

- Persist intent before any consequential discovery or onboarding.
- Preserve exact original resolved inputs, revision, access scope and history.
- Permit independently safe work while reporting incomplete required discovery.
- Fail closed on uncertainty, missing provenance and changed shared integrity.
- Separate discovery and scan planning from execution and final CLI wiring.

## Decision

### Managed discovery

Provide ManagedDiscovery for an independently selected storage observation,
original discovery run UUID and exact original header digest. Require
current exact header/attempt authority, shared integrity, former-writer
quiescence/retention exclusion and independent containment of incomplete
effects. The caller owns operation coordination across all lock gaps.
Callbacks under existing locks must be bounded local checks, not external
operations or nested lock acquisitions. The guard does not provide fencing.

Revalidate the durable original header; obtain original resolved forge
configuration without applying current overrides and independently reverify
the original plugin record through ADR-050. Use the actual ADR-080 dispatch
and ADR-127 reconciliation with their existing independently authorized
ports. Current registry/configuration and source authority remain mandatory
during reconciliation; the original snapshot does not grant authority.

An explicit absent-checkpoint selection requests exclusive pending
version-three creation. An exact supplied digest selects only an existing
pending version-three checkpoint. Persist running/started with a new
attempt UUID before dispatch or registry onboarding. Build the exact
immutable inventory from the correlated dispatch and reconciliation, and
require independent containment when incomplete. Persist running/prepared
with its digest before attempting inventory publication. Publish through
ADR-128 under independent exact-record retention authority, then use
finish_discovery to independently verify and record the terminal outcome
under ADR-129. Read the exact terminal evidence again before returning.
Any rejection or uncertain effect after intent leaves durable state for
explicit inspection/reconciliation. No automatic retry, implicit pending,
fabricated empty result or conversion of unknown integrity into local
failure is permitted. This entry point does not perform failed-attempt
retry or resolve an indeterminate checkpoint.

### Recovery and required-work history

Resume selects an exact terminal checkpoint digest, original attempt UUID
and inventory digest, or null digest for previously confirmed no effect.
Reverify every published historical attempt against its independently
anchored exact digest and original disposition. Reobserve absent target
and stage for a recorded no-effect event. Preserve all pending, running,
indeterminate and terminal events in order as ADR-101 WorkHistory. The
single required discovery inventory obligation uses account scope to
represent contained incomplete account/reconciliation work; a partial
disposition contributes LOCAL_PARTIAL and a failed or confirmed
no-effect disposition contributes LOCAL_FAILURE. Complete contributes
COMPLETE. Required failure is independent of whether any candidate is
available. Reject stale checkpoint, missing or corrupted evidence,
unresolved state and changed integrity rather than inventing a history.
A fixed application error indicates failure to establish safe continuation;
the outer orchestration layer must treat it as operational failure.

Resume does not dispatch, reconcile registry records, rerun confirmed
attempts or choose the latest inventory. Current terminal selection
includes the complete earlier history. The original pending header and
all immutable files remain unchanged.

### Independent scan planning and aggregation

For a scan selected in the original header, allow explicit selection of
one originally configured enabled scanner. Plan only from the reverified
published inventory. Use current registry coordination and ADR-074
ProjectWork with optional planning status, exact UUID and source binding.
Require independent current observation, policy and full candidate
authority. The observation's configured instance, installation, account
and namespace must match an original admitted reference and the current
credential reference must still equal that retained reference. Require
a separate independence check for incomplete discovery. The full
authorizer must verify the exact original revision, current authority
and original scoped reference; never substitute a newly observed
revision. No credential value or reusable grant is returned.

Retain every candidate's canonical original bytes and exact eligibility
decision in order. Allowed candidates become required scan project IDs
for separate ADR-123 selection; expected exclusions are optional and
denied candidates contribute failed required work. Current authorization
must be rechecked before actual work, including exact checkout access,
revision, lifecycle, scanner and resource policy. This plan does not
select a generation, resolve credentials, invoke scan, or establish
trusted scan results. It is an in-memory selection boundary, not a new
durable record.

Aggregate the verified discovery history with all candidate obligations
and independently validated scan portfolio histories. Require independent
plan verification and exact original candidate bytes and order. Require
the independent scan-outcome verifier to establish actual original
revision/plan/checkpoint correlation, not only matching UUIDs. Accept
only the exact admitted project obligations and existing portfolio
integrity obligation in the selected deployment/run; validate the
aggregate again through ADR-101. Missing required scans stay missing;
a missing scan plan for an originally selected phase leaves expected
coverage unverified. Empty verified scan selection cannot erase a
discovery failure. Explicitly report combined discovery and selected
single-scanner scope only, not consumer or overall unimplemented phase
completion. The existing operational FAILURE status is the nonzero
outcome contract for later CLI/Jenkins composition, not a new exit-code
mapping.

## Considered Alternatives

- Restart discovery on resume: rejected because current enumeration could
  change revision, source metadata or authorization and repeat onboarding.
- Use an in-memory dispatch result directly for scans: rejected because
  loss or substitution after interruption would be undetectable.
- Treat partial inventory as success when independent scans succeed:
  rejected by ADR-026 and ADR-033.
- Treat every partial discovery as a shared stop: rejected because
  independently contained valid results should remain eligible.
- Treat every failure as local: rejected because unknown shared state
  and uncertain registration/publication could affect independent work.
- Add new durable plan or run-outcome records: deferred; existing exact
  checkpoint/inventory and independently verified aggregation suffice
  for this bounded application boundary.
- Invoke scans in the discovery phase: rejected by ADR-004; downstream
  selection and actual execution are separately governed.

## Consequences

The application can complete and reopen exact managed discovery, preserve
required failure and plan authorized independent work without repeating
discovery. Reverification adds bounded I/O proportional to retained
history, and uncertain effects may prevent otherwise useful work until
explicitly reconciled. Scan outcome provenance and applicable current
authority remain trusted independent obligations. Local synthetic
evidence does not qualify shared storage, live forge behavior or
actual production operation.

## Compatibility and Migration

No new durable schema, checkpoint version, plugin protocol, CLI,
consumer execution or deployment configuration field is introduced.
Legacy discovery checkpoints are not silently migrated. ADR-128 and
ADR-129 retain their existing semantics; scan-only selection and broader
orchestration remain separately governed.

## Verification and Follow-Ups

Exercise real synthetic executable discovery with one failed account
and one independent source, protected registry registration, exact
inventory and checkpoint publication and restart without dispatch.
Exercise empty failure, changed revision/reference or attempt selection,
denied independence, unknown integrity, interrupted publication and
synthetic independently verified scan completion whose combined
required result remains failure. No actual scan or consumer invocation,
live forge or distributed storage experiment occurs.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-123](ADR-123-establish-bounded-managed-scan-portfolio-integration.md)
- [ADR-127](ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-129](ADR-129-establish-version-three-discovery-checkpoint-evidence.md)
