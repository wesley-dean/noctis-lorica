# ADR-138: Establish Live Initial Import Completion Verification

Date: 2026-12-05

## Status

Accepted

## Context

Task #384 provides the independent semantic verification boundary
for the confirmed first-import composition in #176. ADR-137
implements scoped original-byte multipart transport, whose returned
HTTP acceptance is not confirmation. ADR-107 and the additional
ADR-135 POC evidence qualify initial sync for the observed parser
shapes on DefectDojo 3.5.400. ADR-133/134 separately govern
read-only evidence and publication for indeterminate recovery.

## Decision

Add ImportReconciler.observe_initial_locked for an exact durable
running initial consume_sarif checkpoint. The caller holds project
then stream coordination and supplies the actual retained
AcceptedSubmission from the single authorized transport call,
independently selected artifact digest, observed installed version,
instance-specific parser Type ID, exact current authority callback
and independent submission authenticator. Require literal true
from both callbacks. Authentication establishes exact actual
request, original selected bytes/manifest/source, response,
pre-submission empty title occupancy and no competing writer.
A constructed acceptance object, matching digest or candidate ID
does not itself establish any of those facts.

Require HTTP 201 and a decoded object with literal Boolean true
deduplication_complete, sync deduplication_execution_mode, SARIF
scan_type, exact attempt build_id and matching native parent and
Test IDs. Initial async_wait remains unqualified. Select the
candidate numeric Test ID from this response only for independently
authorized verification. It must not already be bound or reserved;
do not adopt by title or trust an ID from acceptance alone.

Reuse the ADR-133 bounded parent, reservation, Test detail, history
and finding validation helpers. Require the exact initial title,
build, native parser ID and name, context and scan type. Require
exactly one history record in this new Test, matching the original
attempt and initial import type, with affected finding IDs observed
within the Test. Do not infer completion from statistics, counts,
history alone or apparent absence of findings. Recheck durable
checkpoint, scope and reservations, response projection and both
independent callbacks before returning confirmed assessment with
native parent/Test and history IDs. Any error or contradiction is
uncertain, including HTTP rejection or absent response. This is
not proof of no-effect, no authorization to repeat a submission.

Keep observe_locked restricted to indeterminate checkpoints and
its existing independent retained completion contract. The new
entry point does not publish a binding, write checkpoint state,
perform any POST, change analyst disposition or retry. The next
approved task composes it with initial occupancy, durable intent,
scoped submission and binding publication before success.
No locks are acquired in reverse order or across untrusted callbacks;
caller owns applicable coordination and independent external fencing.

## Considered Alternatives

- Treat HTTP 201 or the Test ID as sufficient: rejected because
  acceptance alone does not establish completed deduplication.
- Reuse recovery by temporarily declaring a running attempt
  indeterminate: rejected because it would mutate durable state
  and obscure the live response boundary.
- Infer completion from an import history or a count: rejected by
  observed response-loss evidence under ADR-107.
- Allow initial async_wait: rejected pending independent qualification.

## Consequences

The initial-import integration can independently confirm native
effects before publishing the binding. Failure to establish exact
evidence retains uncertainty and requires governed reconciliation.
Mocks exercise actual recorded response shapes with remapped
synthetic native IDs and durable local intent, not live reference
client compatibility.

## Compatibility and Migration

No schema, transport interface or existing recovery behavior changes.
No production API execution is introduced by the verification tests.
Other provider versions, parser shapes and competing external writers
remain outside the qualified baseline.

## Related Decisions

- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
- [ADR-133](ADR-133-establish-read-only-defectdojo-import-reconciliation-evidence.md)
- [ADR-134](ADR-134-establish-explicit-durable-defectdojo-import-recovery.md)
- [ADR-135](ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md)
- [ADR-137](ADR-137-establish-bounded-defectdojo-sarif-multipart-submission.md)
