# ADR-121: Establish Version-Two Scan Checkpoint Evidence

Date: 2026-12-04

## Status

Accepted

## Context

Task #328, decomposed from #165, requires durable per-analyzer evidence
and conservative recovery after uncertain local generation publication.
ADR-092 permits only project/scanner keys for scan operations and treats
abandoned local execution as failed. ADR-094 reserves order before every
new running scan attempt. ADR-117 permits a rename to have occurred even
when publication raises an exception. Treating that uncertainty as
definite failure can incorrectly authorize another scan. A separate
analyzer checkpoint with a running state would incorrectly reserve a
new generation or duplicate a reservation for the original attempt.

## Decision Drivers

- Keep every analyzer observation subordinate to one exact scan attempt.
- Anchor expected manifest bytes independently before exclusive rename.
- Preserve history, confirmed state, order reservations and current CAS.
- Block retry until independently observed reconciliation resolves doubt.
- Distinguish retained references from current delivery authorization.

## Decision

Refine ADR-092 with a version-two checkpoint only for phase scan and
operation scan. Keep the complete version-one key and filename derivation,
original run header binding and append-only history. Every version-two
event adds the closed scan_evidence field. Other operation types and
existing version-one records retain their original schemas, transitions
and bytes. Explicitly select schema_version=2 on new managed scan
checkpoint creation; do not implicitly migrate existing version-one
records, change their keys, or create alternate operation aliases.
The future managed scan use case must require version two and stop on
legacy records requiring a separately approved migration/recovery path.
Old readers reject version two rather than incorrectly interpreting it.

Pending/skipped events have null scan_evidence. A new running/started
event records the independently selected ordered unique expected analyzer
IDs; no prepared digest, outcome, execution or analyzer observation yet.
The scan evidence object contains expected_analyzers,
prepared_manifest_sha256, publication, execution, outcome and analyzers.
Publication is unresolved, published or no_effect. Unresolved events
have null outcome and execution, empty analyzer list and null actual
manifest digest. Expected analyzers are bounded under ADR-090 and cannot
change within the attempt. Attempt UUID is distinct from the run, project
and generation UUIDs.

Before attempting final generation publication, append one running/prepared
event with the exact independently constructed canonical manifest digest.
Preparation cannot change the attempt, generation or scope and cannot be
repeated or replaced. The prepared digest is not a published digest or
proof of coverage. Reserve generation order only on a new running/started
attempt, never on preparation, reconciliation, or individual analyzer
evidence. The future composition must ensure the prepared transition is
durably observed before allowing rename, including the ADR-119 incomplete
preservation route, with no report-run lock held during checkpoint CAS.

Add the following version-two transitions, refining the local-only portion
of ADR-092:

| Previous | Next | Reason |
| --- | --- | --- |
| running | running | prepared |
| running | indeterminate | uncertain_local_publication or abandoned_local_unknown |
| indeterminate | success | reconciled_success |
| indeterminate | failed | reconciled_failure or reconciled_no_effect |

Ordinary running-to-success/failed transitions keep confirmed or
definite_failure reasons, but require verified final evidence. Do not use
abandoned_local for version-two work. A durable running state remains
an unresolved barrier even if an indeterminate transition could not be
persisted. Indeterminate retains the original attempt, exact generation
and any prepared digest; no next preparation, retry or claim of coverage
is allowed. Abandonment helper proposes indeterminate for version two.
After verified failed resolution, a separately authorized retry may
allocate distinct new attempt/generation UUIDs and original history
remains intact. Confirmed success and skip stay terminal.

Only CheckpointStore.finish_scan may publish a managed terminal outcome.
Require independently retained prior checkpoint digest, exact current
authority, stable protected storage, applicable operation ownership,
former-writer quiescence and retention exclusion across verification
and checkpoint publication. Observe the report-run under its own lock
then release before acquiring run-allocation for the CAS. Do not nest
report-run under run-allocation. Recheck guards around observation and
checkpoint publication; guard callbacks use bounded local evidence.
Caller must ensure protection remains true between locks; observations
are not fencing or distributed transactions.

For published resolution require the previously anchored prepared digest.
Use ADR-118 exact sibling layout and manifest comparison and ADR-115
complete inventory verification under the report-run lock. Match exact
deployment/project/run/generation/scanner and expected analyzers; match
plugin provenance against the independently loaded original run header
and apply known disclosure values. Project the manifest's execution/outcome and
normalized analyzer rows including unknown counts and intelligence
metadata. For a complete analyzer with individual SARIF support retain
the exact original report-relative individual artifact path and SHA-256
from verified inventory; other analyzers have null artifact. No aggregate
or incomplete analyzer reference is promoted to an individual artifact.
Coverage rules are ADR-090. Positive findings do not prevent success.
Only a complete successful manifest produces checkpoint success;
partial or failed publication records failed with actual manifest digest
and independent analyzer evidence. These references are not SARIF parser
qualification, acceptance, or current consumption permission.

For no-effect resolution require a separate caller-owned verifier that
establishes no publication occurred or was retired, beyond current path
absence, plus independently observe the exact final directory absent
beneath an existing safe report-run parent. Reopen and compare metadata
and absence; missing parent, unsafe object, existing destination or
unknown proof rejects. The integration must provision the exact protected
report-run parent before attempting work. Retain the prepared digest if
present but no actual manifest digest; all expected analyzers remain
unknown with null counts, support and artifact. No synthetic manifest
or report. Retain original private stages; no deletion or rollback.
No-effect is absence of publication, not evidence of successful analysis.

The pure parser checks version, canonical bytes, exact shape, all
transition identities, coverage and artifact consistency. It cannot
establish actual publication. Generic store update cannot accept
version-two terminal success/failure; finish_scan derives the event
from verified evidence and applies the same existing CAS, publication
and readback mechanism. Stale digests, invalid evidence or changed
guards reject. A possibly published checkpoint requires explicit
inspection and reconciliation; never retry based on an exception
alone. If confirmed publication is already durably recorded, do not
rewrite it. No new lock kind, separate record, analyzer reservation,
remote operation, or automatic retry is introduced.

## Considered Alternatives

- Separate per-analyzer operation checkpoints: rejected because these
  would imply independent scan attempts and conflict with order reservation.
- Separate subordinate outcome records: viable but rejected for this
  bounded change because atomically correlating outcome and checkpoint
  across two record replacements adds interruption and recovery complexity.
- Add fields without a schema version: rejected because existing strict
  parsers would misinterpret or reject altered version-one semantics.
- Infer the expected digest from the final manifest: rejected because
  simultaneous replacement of manifest and evidence could pass.
- Convert an ambiguous local publication into ordinary failed work:
  rejected because an observed rename may already have occurred.

## Consequences

Analyzer outcomes are atomic with each checkpoint transition and original
attempt history. Checkpoint size grows with analyzer count and retry
history; existing 16 MiB, 10,000-event and disclosure traversal bounds
remain enforced without truncation. Prepared intent precedes rename;
the scan composition must handle the additional durable transition.
A partial generation retains independently verified references but
the existing ADR-094 consumer admission still requires confirmed scan
success. Subsequent consumer work must deliberately govern independent
partial-analyzer admission rather than infer delivery authority here.
Unresolved state requires independently authorized recovery. Local
fixture verification does not qualify shared storage or establish actual
daemon quiescence, distributed durability or trusted evidence origin.

## Compatibility and Migration

Version-one checkpoint, header, manifest, generation-order and consumer
stream record representations are unchanged. The version-two record
uses the existing exact checkpoint key and filename; no in-place
migration or downgrade. New managed scan composition selects version
two. Older readers fail closed on version two. New readers accept both;
no consumer invocation or operational CLI changes occur in this task.

## Related Decisions

- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
- [ADR-118](ADR-118-establish-read-only-historical-generation-inspection.md)
- [ADR-119](ADR-119-establish-incomplete-scan-diagnostic-preservation.md)
