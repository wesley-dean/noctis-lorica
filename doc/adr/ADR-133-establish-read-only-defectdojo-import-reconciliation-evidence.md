# ADR-133: Establish Read-Only DefectDojo Import Reconciliation Evidence

Date: 2026-12-05

## Status

Accepted

## Context

Task #345 implements the read-only evidence portion of #182. ADR-107
establishes the installed 3.5.400 candidate contract: POC C observed
a unique matching history record after response loss while the Test
still reported the preceding build and selected findings were unchanged.
Deduplication completion was not observed. ADR-113 defines native Test
identity and local publication separately; ADR-093 and ADR-094 govern
durable remote intent and stream ordering.

## Decision Drivers

- Distinguish observed activity from independently established completion.
- Preserve exact original attempt, native Test, generation and artifact.
- Require complete bounded read evidence and current independent authority.
- Never infer no effect from missing history or change analyst disposition.

## Decision

Provide ImportReconciler over the existing TestBindings composition.
The caller holds the exact destination-project then destination-stream
locks throughout observation and any separate publication. Require an
exact independently observed indeterminate consume_sarif checkpoint,
reread from the existing protected store. Require original deployment,
run, consumer, project, scanner and analyzer scope, original attempt UUID
as build_id and exact individual SARIF artifact path and digests.
A separate current local authority must establish actual immutable
artifact integrity, exact native candidate Test and independently
selected parser Type ID, current permission and provider visibility.
These are independent trusted obligations, not implied by a digest
or by the observed remote object. Use the existing current stream
authority and registry association checks; verify sole native parent
and candidate reservations, historical exclusions and collision-free
initial stream inventory.

Use separately authorized scoped GETs for Product Type, Product,
Engagement and Test detail. Verify exact numeric identity, parent,
parser Type ID and observed analyzer-specific parser label and SARIF
scan type. Initial import (original stream ID null) requires exact
original title and build_id, whether the candidate binding is absent
or already durable. Recurring import requires the original native
Test ID and permits observed title rename and preceding build_id;
the latter does not identify or disprove the original attempt.

Exhaust bounded test_imports and findings listings with the exact
native Test filter. Reject duplicate native history or finding IDs,
wrong Test, malformed affected IDs or disposition fields, ambiguous
matching build_id, wrong matching operation, and incomplete reads.
Require the matching history's affected finding IDs to be observed in
the same Test and retain any known original remote operation ID.
These conservative checks do not assert provider snapshot isolation
or cross-Test deduplication semantics. Finding flags are validated as
observed Boolean fields, not interpreted as remediation or forced to
match earlier analyst disposition. No flags or remote objects are changed.

A unique matching history record remains uncertain without independently
retained explicit completion evidence. Require ImportCompletion, a
selected non-persisted projection of an independently retained response
and pre-submission history. Verify exact selected checkpoint digest,
original artifact digest, build_id, explicit Boolean true completion,
observed sync or async_wait mode, SARIF type, all native response IDs,
and unique matching native history ID. Require complete independently
retained pre-submission history IDs and exactly one new matching ID;
initial history baseline must be empty. Extra or missing IDs fail
closed. The independent local verifier authenticates the actual retained
response and baseline and their correlation to the exact original
request, artifact, attempt and instance; constructing the projection
does not establish authenticity. No new completion signal is invented.
Recheck exact checkpoint, resolved shared intent, registry state,
current authority and retained evidence before returning confirmed.

Return only an in-memory RemoteAssessment with exact native IDs and
history ID on confirmation. Unresolved observations return uncertain
and fixed safe reasons, without raw data or candidate bindings.
Missing history is not no-effect; no no-effect assessment is returned
here. No registry or checkpoint mutation, stream admission, retry,
POST, closure or other remote operation is performed. Task #182 owns
durable checkpoint/binding publication and exact ordering resolution.

## Considered Alternatives

- Confirm on matching history or unchanged findings: rejected by POC C;
  neither independently establishes completed deduplication.
- Require the Test build_id for all operations: rejected because the
  disconnected recurring operation retained a prior Test build_id.
- Infer no effect from absent history: rejected because visibility,
  delayed completion and missing response remain possible.
- Accept an arbitrary trusted Boolean without validating explicit
  completion projection: rejected because it obscures required
  attempt, artifact, context, response and history correlation.
- Persist raw responses or add another journal: deferred; the caller
  retains authentic evidence separately and this boundary only observes.

## Consequences

Conclusive retained evidence and consistent current observations can
support later explicit checkpoint reconciliation. A genuinely lost
response may remain unresolved indefinitely, even with visible remote
activity. Conservative finding/history checks may reject unsupported
cross-Test or changed history scenarios. Current artifact integrity,
whole-attempt deadlines, evidence authenticity and external writer
coordination remain independent obligations. Synthetic regression
fixtures are not live qualification. Initial async_wait behavior and
multi-page provider behavior remain unqualified as under ADR-107.

## Compatibility and Migration

No persistence format, transport, registry or checkpoint schema changes.
Existing resolved Test semantics remain unchanged. No CLI or actual
import/reimport execution is introduced.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
