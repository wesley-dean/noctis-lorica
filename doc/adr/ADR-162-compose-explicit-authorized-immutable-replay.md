# ADR-162: Compose Explicit Authorized Immutable Replay

Date: 2026-12-06

## Status

Accepted

## Context

ADR-024 distinguishes replay from resume and rescan. ADR-161 reserves an
immutable version-two header containing independently selected original
evidence and current replay intent, but provides no execution authority.
ADR-147 through ADR-151 provide an independently authorized named-consumer
runtime, issuer evidence and native delivery boundaries. Task #192 must
compose these without introducing an alternative mutation path or a generic
historical override.

## Decision

Expose a distinct ReplayRuntime and noctis replay command. The operator
first prepares an exact version-two replay header through ADR-161. The
execution command requires its distinct run UUID and independently retained
header digest, named consumer, protected plan and independent authority
and issuer evidence. The normal consume and resume paths continue to
reject derived headers. Replay accepts one required individual stream and
exact project, scanner, consumer, source checkpoint, generation, manifest
and artifact pins. Require an independently selected absent replay
checkpoint and explicit new checkpoint initialization proof. No retry or
automatic repetition of an existing replay is introduced.

Define replay_selection_sha256 as the canonical version-one projection of
the named-consumer plan: mode replay, exact scope except header_sha256,
consumer, current_deployment_sha256, ordered projects and streams with
their exact substantive fields. Remove evidence maps and replace each
initialization proof digest with its non-null Boolean intent. This
projection can be selected before the header is built and avoids a
recursive digest. It pins source context, observation, native parent and
Test IDs, parser Type, stream inventory, consumer settings and credentials
by reference, source evidence and initialization selection. The actual
plan and independent issuer records remain separately selected after
header publication. A mismatch or changed selection requires a new
authorized preparation, never an overwrite.

Reopen the exact protected original discovery header, checkpoint and
inventory attempt, requiring the exact current terminal discovery when
the original scan shares its run; for an original scan referencing a
different discovery run, require its exact historical inventory pin.
Verify the retained inventory's original eligible source and revision
against the selected scan manifest. Reuse original scan and artifact
verification, installation checks and the existing independently selected
consumer evidence. Reobserve exact current deployment and UUID project
configuration snapshots, actual configured plugin identity, lifecycle
and source policy. Keep current independent evidence checks throughout
native admission. External administrative supervision and original
retention remain operator obligations; local checks are not distributed
fencing or live provider qualification.

Use explicit replay ProjectWork for the selected stream, with the same
native adapter and scoped transport; provision only the independently
selected native parent mapping through existing boundaries. Reuse the
existing pre-delivery and actual stream ordering admission. Equal
confirmed and stale scan sequences remain rejected; there is no force
switch. The new consume-only checkpoint records the original generation,
not a new scan generation. Preserve all original report, inventory and
checkpoint bytes. No source checkout, discovery, scanning, or unrelated
credential lookup occurs. Output uses the existing safe consumer result
projection with explicit mode replay and established exit semantics.

## Alternatives

- Reuse ordinary consume without explicit intent: rejected because
  it obscures the distinct durable operation.
- Hash the complete later authority record into the header: rejected
  because it creates a circular dependency on the header digest.
- Reimplement native delivery or allow historical force: rejected
  because it risks bypassing current authorization, ordering and
  receipt verification.
- Automatically retry a prepared replay after a failure: rejected
  because a process failure is not evidence of no effect.

## Consequences

A mapping change requires fresh independent selection, not mutation of
prior provenance. Current project configuration and all configured
installation identities must remain consistent with preparation.
The initial replay command only executes a prepared unused run.
Recovery of uncertain effects remains explicit and separately governed.
No new persisted schema or provider qualification is established.

## Related decisions

- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-150](ADR-150-compose-independently-authorized-named-consumer-runtime.md)
- [ADR-161](ADR-161-establish-immutable-derived-run-provenance-and-publication.md)
