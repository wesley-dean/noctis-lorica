# ADR-157: Expose Read-Only Run Summary Inspection CLI

Date: 2026-12-05

## Status

Accepted

## Context

ADR-156 establishes a safe historical execution summary over independently
verified original evidence and expected obligations. Task #197 exposes
that application boundary to operators. ADR-118 establishes the precedent
of explicit historical identity and independent administrative quiescence
assertions. ADR-038 distinguishes successful requested information
from successful processing. A successful historical inspection may
describe a failed run.

## Decision

Expose noctis summary with explicitly selected storage root, deployment,
storage identity, run UUID and independently retained original header
SHA-256. Require a protected independent version-one summary selection
file and its independently retained raw digest. Require an explicit
operator assertion of current shared integrity, trusted ancestry and
writer/retention quiescence throughout inspection. These assertions are
administrative prerequisites, not measured fencing or authorization to
execute processing.

The selection supplies the exact scope, current bounded administrative
validity, exact historical header selections, exact selected original
inventory reference or null, independently established expected-coverage
assertion and complete expected checkpoint declarations. Reuse existing
bounded protected file loading, digest validation, disclosure checks,
canonical UTC validity, exact scope matching and read-only storage
identity observation. The selection must be outside runtime storage.
The independently authenticated issuer establishes complete expected work,
not the application by enumerating observed records. Explicitly selected
original headers permit inspection of the retained references verified
by ADR-142. Recheck the protected selection throughout observation
and immediately before output. Corroborate its exact selected inventory
and expectation set; a mismatch fails closed. An assertion of unknown
coverage permits a diagnostic result, never a successful historical
operational status. Nonempty original integration settings require
explicit compatible reference schema mappings, not current configuration
or installed plugin execution.

Compose ADR-156's inspect_run_summary without modifying its version-one
application projection. A version-one console envelope adds inspection
completion, presentation filter flags, original invocation status,
observed recovered-operation count and displayed/total operation counts.
Text and JSON preserve the whole-run summary status and counts.
Optional exact project UUID and analyzer filters affect displayed
operation rows only, after full independent verification. An analyzer
filter matches a delivery identity or any retained scan analyzer
observation; the selected row retains its entire safe history.
Do not echo arbitrary filter values, paths or exception messages.
No matching displayed rows is not evidence of no original work.
Bound the escaped rendered presentation to 64 MiB, in addition to
existing selection and application evidence bounds.

Expose the first observed success, failure, indeterminate or skipped
state per displayed operation and whether an earlier failed or
indeterminate observation precedes current success. This describes
observed recovery or successful later work, not an independently
persisted original invocation aggregate. Original invocation status
is null because the present schemas do not establish it. Retain all
original and subsequent attempt events. Fixed retry-context guidance
and actual phase help commands describe further review; do not generate
an executable recovery command without separately authorized exact
recovery selectors. The recovery console itself remains #199.

Use ADR-038: zero for completed requested inspection, including an
accurately reported partial, failed or incomplete historical run; one
for unavailable, corrupt or inconsistent run evidence; two for invalid
syntax; three for invalid required administrative selection or
configuration. Consumers of the summary must inspect its historical
operational status separately from inspection exit status.
No plugin invocation, credential resolution, remote access, application
record publication, recovery, repair or implicit initialization.
As in ADR-141/142, existing coordination may create empty rendezvous
lock files, and filesystem access timestamps may change.

## Alternatives

- Infer latest run, original header digest or obligations from observed
  files: rejected because missing or replaced state would disappear.
- Filter before evidence verification: rejected because it could conceal
  corrupt or incomplete required work outside the display selection.
- Use historical failure as the inspection command's exit status:
  rejected because it conflates successful observation with processing.
- Generate recovery commands or original invocation status from current
  checkpoint history: rejected for insufficient authority and provenance.

## Consequences

Read-only inspection is independently callable without a prior workspace
or current installed plugin execution. The selection is a trusted
administrative input and must be independently protected and authenticated.
Local validation cannot establish distributed writer exclusion, retention
protection, issuer authenticity, or live provider qualification.
No persistent schema changes. Exact registration/provisioning attribution
and original invocation aggregate remain unavailable under current
retained schemas. Execution and recovery CLI composition are separate.

## Verification

Exercise protected original complete and partial discovery, successful
later scan after failed observation, exact filters, whole-run status,
corrupt checkpoint outside the filtered display, unknown run, changed
or expired selection, unsafe permissions, safe fixed diagnostics,
and unchanged original application records using offline fixtures.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-118](ADR-118-establish-read-only-historical-generation-inspection.md)
- [ADR-141](ADR-141-establish-bounded-run-checkpoint-inventory.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
- [ADR-144](ADR-144-select-exact-checkpoint-based-retry-work.md)
- [ADR-156](ADR-156-establish-structured-historical-run-summaries.md)
