# ADR-134: Establish Explicit Durable DefectDojo Import Recovery

Date: 2026-12-05

## Status

Accepted

## Context

Task #182 completes the application recovery boundary for indeterminate
DefectDojo work. ADR-131 and ADR-132 address permanent shared intent;
ADR-133 observes exact native import evidence without publication.
ADR-092 and ADR-094 already define terminal reconciliation transitions
and retained destination ordering. ADR-107 rejects inference of
deduplication completion from import history alone.

## Decision Drivers

- Preserve exact original attempt, generation, artifact and native scope.
- Confirm initial Test association before publishing checkpoint success.
- Require independent conclusive absence of relevant effects for no-effect.
- Never retry, reset history, bypass ordering or issue a remote mutation.

## Decision

Compose ImportRecovery with same-storage TestBindings and RemoteOperation.
Select an exact indeterminate consume_sarif checkpoint and digest,
original analyzer artifact path, current exact stream and independent
authority for the original immutable artifact, destination and scope.
Require independent former-owner quiescence. Running intent must first
be explicitly classified through the existing abandonment boundary
with applicable project coordination. No implicit abandonment is added.

Acquire destination-project then destination-stream coordination. Reread
the original checkpoint through both stores, verify the original scan
reservation and successful manifest evidence using existing ordering,
and require the exact retained pointer to this checkpoint, attempt and
sequence strictly above the confirmed high-water mark. Missing or
contradictory pointer remains unresolved, including interrupted intent
before admission; no reconstruction or bypass is introduced. Keep the
pointer unchanged throughout. Callbacks are independently trusted,
bounded, local and nonmutating; they do not provide fencing or proof
of authenticity merely by returning true.

For completion, invoke ADR-133's read-only observer under both locks.
Require independently authenticated explicit completion with exact
original native and artifact correlation and complete history. Uncertain
returns the original checkpoint and fixed safe reason. Validate the
proposed reconciled_success event before any binding publication.
Recheck exact record, current scope, parent and native reservations,
authority and quiescence under short registry coordination. Append only
the exact missing initial Test binding; if already durable or recurring,
require and retain the exact sole existing binding. Verify the expected
registry record, shared intent, original checkpoint, pointer, current
authority, quiescence and retained completion again before publishing
checkpoint success. No registry lock spans external I/O.

An explicitly selected separate no-effect verifier must establish
conclusive independent absence of every relevant original effect and
future completion of that attempt, not infer it from missing history,
HTTP rejection or lack of local confirmation. No completion projection
may be supplied with this path. Require resolved parent intent, exact
original native scope and current authority. Initial no-effect requires
no existing or historical matching Test binding and complete empty
candidate occupancy; select no native Test or parser Type. Recurring
no-effect requires original bound native Test, independently selected
parser Type and complete exact scoped history without matching attempt.
A known original remote operation ID blocks no-effect. These GET checks
only corroborate the independent proof and reject contradictions; they
do not themselves prove absence. Recheck independent proof, authority,
quiescence, registry, shared intent, checkpoint and pointer before
publishing reconciled_no_effect. Never change native bindings here.

Use the original attempt and immutable generation in the existing
append-only checkpoint transition. Retain any known operation identity;
confirmed completion adds the exact history ID. Use compare-and-swap
and verified readback. A failed or uncertain local publication or lock
release requires explicit inspection; do not retry or compensate.
If a binding is already durable and the checkpoint is still unresolved,
later explicit recovery can verify it without rewriting it.

Return the actual terminal checkpoint after normal lock release.
The next ordinary ADR-094 admission resolves the retained pointer from
the original terminal checkpoint and advances the confirmed mark only
on successful delivery. Failed no-effect permits a separately explicit
retry subject to all existing guards. No retry or fresh admission is
performed by recovery itself. No raw evidence or exception detail is
persisted. No live integration, CLI, remote mutation or exactly-once
guarantee is introduced.

## Considered Alternatives

- Treat visible history as completion: rejected by ADR-107 and ADR-133.
- Clear the stream pointer independently of checkpoint publication:
  rejected because the pointer is deliberately resolved from original
  durable history and a second write creates an unnecessary ambiguity.
- Publish checkpoint success before binding: rejected because it could
  release stream ordering without a durable native association.
- Infer no-effect from an empty remote query: rejected because absence
  of evidence does not establish absence of mutation.
- Automatically repair missing ordering or retry: rejected because it
  would bypass original durable provenance and current freshness.

## Consequences

Exact conclusive evidence supports durable recovery without remote
mutation. Unresolved effects can remain blocked indefinitely, including
lost response without completion evidence or missing pointer. Recovery
of no-effect depends on separately established substantive proof; no
provider-wide proof mechanism has been qualified. Current external
authority, evidence authenticity, deadlines, external coordination and
distributed fencing remain independent obligations. Synthetic tests
do not establish live compatibility.

## Compatibility and Migration

No checkpoint, registry, intent or ordering schema changes. Existing
successful and failed transition semantics and retry restrictions remain
unchanged. No historical delivery override or remote closure policy.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
- [ADR-131](ADR-131-establish-explicit-product-intent-reconciliation.md)
- [ADR-132](ADR-132-establish-explicit-engagement-intent-reconciliation.md)
- [ADR-133](ADR-133-establish-read-only-defectdojo-import-reconciliation-evidence.md)
