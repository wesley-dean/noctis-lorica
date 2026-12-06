# ADR-154: Compose Independently Authorized Original-Inventory Scan Runtime

## Status

Accepted

## Date

2026-12-05

## Context

ADR-152 separates protected discovery and scan authority from the
operations that consume it. ADR-120 through ADR-123 already establish
exact-revision checkout and scanning, generation evidence, managed
publication and bounded portfolio execution. Task #410 composes those
boundaries for a separately authorized original inventory. A process
exit, a selected candidate, a static authority document, or a path
that appears absent does not establish actual external protection or
former-writer quiescence.

## Decision

Compose the independently selected original scan phase through
ScanRuntime. Corroborate the pinned original discovery checkpoint and
inventory, exact header, complete candidate coverage, current registry
and effective project settings, installation and scanner identities.
Use ManagedDiscovery's read-only resume and planning operations without
executing discovery. Check the selected disposition against the actual
eligible candidate and prior checkpoint. A complete project requires
verified terminal success and historical generation evidence; it is not
executed again. An expected exclusion cannot erase an attempted
obligation. A blocked project remains a failed obligation.

Only the exact selected generation and original access may execute.
An existing failed checkpoint is eligible only with an explicit
known-no-effect retry audit and corresponding corroborated evidence.
Published failures and unresolved prior effects are not implicitly
retried. Create only separately authorized missing ordering, checkpoint
and report-parent state under the existing coordination boundaries.
Reject unselected sibling generation, staging or quarantine state
rather than assuming that it is unrelated to the selected report run.
This deliberately limits the initial composition to an independently
controlled scanner/report-run namespace.

Inspect the actual pinned image through the selected daemon and recheck
its digest, local identity and configuration before execution. Never
resolve a mutable tag as authority. Preserve actual correlated scanner
version and coverage observations rather than treating an image label
as measured tool output. The application does not infer analyzer
include/exclude policy from opaque YAML. The original independently
selected analyzers are required.

Use a fresh reserved workspace, one-use exact checkout grants and
separate credential-free scanner execution. Extend exact_scan with an
optional last-mile authorization collaborator after inspection and
launch-plan preparation, preserving existing callers. Recheck current
authority and exact scope at execution, and verify published generation
and checkpoint evidence before counting terminal success.

Require a separate current supervision observation port for the actual
operation. Each version-one observation binds the independently pinned
authority digest, phase scope, supervisor, claim, applicable project,
generation, attempt, workspace and related generation to a current
issuer record. Require exact query equality, a valid record identifier,
an affirmative observation and a validity interval of at most five
minutes, ending no later than authority expiry. Absence, invalidity,
expiry or withdrawal denies the observation. The concrete protected
file adapter uses a digest-named record in an independently selected
directory outside the runtime roots. The application never manufactures
these observations. The external supervisor must independently
establish each asserted control, including actual former-writer
quiescence and no-effect or containment where required. A trusted
observer must be bounded, local and safe for concurrent use; missing
observations do not trigger polling or implicit waiting.

Use the existing bounded managed scan portfolio. Continued admission
after a contained failure requires independent evidence for that
specific subsequent work. Shared uncertainty stops further admission.
Account for historical completion, expected exclusions, blocked
obligations, missing results and partial discovery in the combined
operational outcome. No automatic recovery, cleanup, discovery
execution or consumer operation is introduced.

## Alternatives considered

- Treat static authorization or process exit as a quiescence grant:
  rejected because neither measures the absence of former writers.
- Infer complete scope from available scan jobs: rejected because
  missing required projects could incorrectly yield success.
- Retry any failed or missing checkpoint: rejected because absent
  local state does not exclude prior external effects.
- Reimplement checkout, publication and worker orchestration:
  rejected because the existing governed boundaries already enforce
  these contracts.
- Wait automatically for external observations: rejected because this
  would introduce unbounded execution and ambiguous revocation.

## Consequences

The runtime requires independently authenticated issuer evidence and a
separate current supervision observation producer. The protected file
adapter validates the selected observations; it does not implement
distributed fencing, external daemon admission, or producer identity
qualification. Operators must ensure that the selected supervisor
actually enforces its controls and protects the records from the
runtime. Missing observations fail closed. The conservative
report-run namespace restriction may require later explicit
architecture for multiple independent scanners sharing that namespace.

There is no durable checkpoint, manifest or plugin protocol migration.
The supervision record is a new external control-plane observation
contract. Existing standalone exact scan callers remain compatible.
CLI composition is separate work (#187). Synthetic integration evidence
does not qualify a live forge, Docker daemon or scanner.

## Verification

Exercise protected original discovery and scan authority, actual local
Git revision verification, correlated synthetic forge/scanner
subprocesses, pinned synthetic image inspection, durable generation
publication and historical success without repetition. Exercise
partial discovery and contained failure with independent subsequent
work; reject missing or stale supervisor observations, changed settings
or inventory, image mismatch, and unauthorized initialization.

## Related decisions

- [ADR-120](ADR-120-establish-exact-revision-scan-composition.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-122](ADR-122-establish-single-generation-managed-scan-composition.md)
- [ADR-123](ADR-123-establish-bounded-managed-scan-portfolio-integration.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-130](ADR-130-establish-managed-discovery-and-independent-scan-planning.md)
- [ADR-144](ADR-144-select-exact-checkpoint-based-retry-work.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-153](ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
