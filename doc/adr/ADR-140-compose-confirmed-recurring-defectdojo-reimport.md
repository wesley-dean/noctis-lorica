# ADR-140: Compose Confirmed Recurring DefectDojo Reimport

Date: 2026-12-05

## Status

Accepted

## Context

Task #178 completes the reference adapter's recurring delivery
boundary. ADR-139 established first import and durable Test
association. ADR-107, ADR-135 and ADR-137 qualify the observed
DefectDojo 3.5.400 conservative reimport request and async_wait
completion mode for the observed parser shapes.

## Decision

Provide RecurringImporter, composed with the same-storage
TestBindings and RemoteOperation. Select independently the exact
current settings, TestPlan, checkpoint key/digest, original
immutable generation and individual SelectedSarif, installed
version, parser Type ID and trusted nonmutating authorization,
freshness and actual-submission authentication collaborators.
Require the existing exclusively reserved current native Product,
Engagement and Test bindings. Never fall back to initial import,
title occupancy, implicit creation or adoption.

Hold the project lock before the wrapper's stream lock. Under
durable running intent, independently verify parents and bound
Test detail, exact instance-specific parser Type ID and name,
SARIF type and complete Test-scoped history. Require nonempty
history and no matching current attempt before admission. Retain
the complete prior native history ID set. Native Test title and
previous build_id may differ from the current attempt. Recheck
current authority, original evidence, freshness, binding and
history baseline before one scoped multipart submission. Use
the exact authorized configured client settings, native Test ID,
attempt UUID build_id, fixed ADR-136 policy including
do_not_reactivate=true, and async_wait. No caller-supplied
mutation, override or arbitrary wire fields.

Add a read-only live recurring verifier alongside the initial
and indeterminate recovery entry points. Require actual HTTP 201
acceptance, literal true deduplication_complete, exact async_wait
mode, native parent/Test IDs, attempt and SARIF scan type.
Authenticate the actual retained response and original request,
artifact and complete prior history under independently established
external fencing. Independently reread native parent, Test, full
history and scoped findings. Require the exact prior history IDs
plus one new reimport history for this attempt and observed affected
finding IDs. Recheck authority, response, durable intent and
exclusive binding before returning confirmation. No registry
publication or analyst mutation is required or permitted.

Preserve all existing binding and checkpoint ordering rules.
An exact already-successful checkpoint may be returned unchanged
without remote submission, provided its original generation,
bindings and current local authority agree. It is historical
success evidence, not a new remote observation. Other terminal
or unresolved states follow the wrapper's existing admission
rules; only explicitly selected failed checkpoints are retryable.
Stale/equal delivered generations and unresolved previous attempts
cannot submit. HTTP rejection, incomplete response, lost response,
contradictory native identity or failed publication of outcome
never imply conclusive no-effect. No automatic retries.

## Considered Alternatives

- Recreate or adopt on a missing native Test: rejected because it
  violates stable association and explicit recovery.
- Treat a successful HTTP response or changed counts as completion:
  rejected because they cannot establish actual deduplication.
- Compare current Test title or build_id to the new attempt:
  rejected because the Test can be renamed or retain prior metadata;
  exact import history supplies the attempt correlation.
- Automatically repair analyst dispositions or infer remediation:
  rejected under ADR-135/136.

## Consequences

The managed consumer phase can choose initial or recurring
delivery through the verified current binding, without relaxing
authorization or generation ordering. Complete prior history
and external fencing are required; unrelated or ambiguous activity
blocks confirmation. Keep source revision correlated locally
rather than add unqualified wire metadata. No live reference
client, production permission or additional parser compatibility
is established by offline synthetic tests.

## Related Decisions

- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
- [ADR-133](ADR-133-establish-read-only-defectdojo-import-reconciliation-evidence.md)
- [ADR-134](ADR-134-establish-explicit-durable-defectdojo-import-recovery.md)
- [ADR-135](ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md)
- [ADR-136](ADR-136-establish-conservative-defectdojo-import-policy-mapping.md)
- [ADR-137](ADR-137-establish-bounded-defectdojo-sarif-multipart-submission.md)
- [ADR-138](ADR-138-establish-live-initial-import-completion-verification.md)
- [ADR-139](ADR-139-compose-confirmed-initial-defectdojo-import.md)
