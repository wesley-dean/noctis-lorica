# ADR-139: Compose Confirmed Initial DefectDojo Import

Date: 2026-12-05

## Status

Accepted

## Context

Task #176 composes the approved first-import path from the original
individual SARIF selector and policy (ADR-116/136), native parent
and Test bindings (ADR-113), durable operation and stream ordering
(ADR-093/094), multipart submission (ADR-137), and read-only
initial semantic verification (ADR-138). None alone establishes
a confirmed initial delivery.

## Decision

Provide InitialImporter, composed with the same-storage TestBindings
and RemoteOperation. The caller independently selects current vendor
settings, exact TestPlan, CheckpointKey and checkpoint digest, original
published generation and its trusted SelectedSarif, installed version
and instance-specific parser Type ID. The caller must independently
establish current artifact/source integrity, authority, external
fencing, exact destination visibility and complete title inventory,
freshness and authenticity of the actual submission. Callbacks are
trusted, bounded and nonmutating. No caller-supplied remote mutation
or arbitrary wire fields are accepted. This component does not
provision missing parents or select evidence by a path.

Check exact scope and qualified policy before admission. Hold the
destination-project lock outside RemoteOperation.execute, which
holds the destination-stream lock through intent, submission,
verification and terminal outcome. Derive initial native parent
bindings from the verified current local intent and registry;
require sole active reservations and no existing or historical
stream binding. Under the running intent recheck exact parents
and complete remote empty title occupancy using resolve_locked,
local scope and independent authorization. The freshness guard
and existing ordering admission remain mandatory. A denied guard
before invocation means no mutation occurred.

Derive exact request fields from the selected policy, parent,
title and durable attempt UUID; obtain a fresh exact-target client
from the existing independent factory. Require its parsed settings
to equal the independently selected current settings. Recheck
current local scope, running intent and authority immediately
before one submit_sarif call. Keep the actual returned response
in this attempt's local composition and authenticate it against
the exact request, selected original evidence and observed prior
empty occupancy. Do not log or persist raw response or SARIF.

Invoke observe_initial_locked with independent candidate authority
and submission authentication; never substitute a caller-provided
assessment. On confirmation, publish the native binding via
persist_confirmed_locked before returning the confirmed assessment
to RemoteOperation. Verify the exact local binding and reservation
after publication, with unchanged parent intents, parent identities
and original running checkpoint. No success checkpoint is published
by this component itself. A publication or verification failure
remains uncertain, even if a remote Test or local binding exists.

Do not interpret an HTTP rejection as conclusive no-effect.
After invocation, any exception or incomplete confirmation is
indeterminate under the existing wrapper. Never automatically retry.
Explicit retry selection uses the existing failed checkpoint rule
and original generation, including ordering and fresh authority;
running, indeterminate, successful or stale attempts cannot submit
again. Recovery remains governed by ADR-133/134. Source revision
is correlated locally; do not introduce unqualified wire metadata
or automated triage mutations.

## Considered Alternatives

- Let the caller supply an arbitrary mutation or confirmed assessment:
  rejected because it would bypass the scoped transport and verifier.
- Bind from a returned Test ID or title: rejected because neither
  establishes native identity, deduplication or application ownership.
- Persist checkpoint success before binding: rejected because an
  interrupted publication would lose the native association.
- Retry HTTP rejection or lost response: rejected because absence
  of remote effect has not been established.

## Consequences

Initial import is a bounded reusable reference adapter operation.
The caller remains responsible for selecting the original artifact
and current configuration, establishing authority and external
quiescence, and the outer invocation deadline. Local coordination
does not fence unrelated remote writers. The existing wrapper
retains unresolved intent if local outcome publication fails.
Recurring import and the managed consumer phase remain separate
approved tasks.

## Compatibility and Migration

No registry, checkpoint, configuration or plugin protocol change.
No provider upload limit, live reference-client compatibility,
positive Semgrep, other version or production permission claim.
Offline integration tests use original fixture bytes, actual
local registry/checkpoint state and synthetic HTTPS observations.

## Related Decisions

- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-113](ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md)
- [ADR-116](ADR-116-establish-bounded-individual-sarif-selection.md)
- [ADR-134](ADR-134-establish-explicit-durable-defectdojo-import-recovery.md)
- [ADR-136](ADR-136-establish-conservative-defectdojo-import-policy-mapping.md)
- [ADR-137](ADR-137-establish-bounded-defectdojo-sarif-multipart-submission.md)
- [ADR-138](ADR-138-establish-live-initial-import-completion-verification.md)
