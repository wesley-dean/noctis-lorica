# ADR-176: Define Bounded Local Supervision Wire Contract

Date: 2026-12-08

## Status

Accepted

## Context

ADR-175 selects a local operator-started, independently enforced
session, not a generic daemon proxy. The existing immediate file
reader cannot supply timely observations of newly allocated attempts
and actual container identities. Task #480 establishes the unprivileged
client and the shared closed wire representation. Actual privileged
mediation, live composition and empirical qualification remain separate.

## Decision

Use the explicitly pinned canonical session document and the exact
[local wire contract](../local-supervision.md). Bind the session to
one independently authorized scan phase, scanner instance, pinned
image, executor identity, root-controlled observation directory and
filesystem Unix socket. Root is the independent trusted supervisor
principal for this initial Linux profile. The executor is non-root.
The trusted parent must corroborate the selection against original or
derived authority and actual runtime intent before enabling the profile.

Use one connection per synchronous exchange, with Linux SO_PEERCRED
authentication before sending bytes, a four-byte network-order
length prefix, bounded canonical ASCII JSON and EOF after the
single frame in each direction. Cap each frame at 1 MiB and each
selection or observation record at 64 KiB. No ambient socket discovery,
retry, fallback, network listener or credentials. Use one monotonic
deadline across the exchange, bounded by current session validity and
the caller's operation deadline; observation exchanges have a 30
second maximum. Session validity may not exceed 24 hours. The producer
must separately enforce actual authority, operation and cleanup
deadlines; a timed-out client does not prove that a mutation stopped.

Retain exact existing ADR-154/173 observation queries and records.
Correlate request IDs, session ID, pinned session digest and complete
wire request digest. On an affirmative observation response return
only the digest of the separately published exact record. The
client reads and validates the root-owned canonical record at the
existing digest-keyed path. The parent corroborates the retained
record without a new observation request; existing administrative
authority and historical-stage interval checks remain mandatory.

Use eight typed scanner operations: image_identity, image_volumes,
create, inspect_identity, inspect_mounts, start, wait and remove.
Select image from the independent session; never transmit CLI
arguments, arbitrary endpoints, or arbitrary commands. Bind the
actual started generation, attempt, workspace and exact scanner
request digest to child operations. Only the parent image identity
inspection may omit that attempt binding; the independently
selected phase and image remain mandatory. Return operation-specific
data, not arbitrary process output. The future mediator derives
the exact fixed vector from separately authorized actual state,
validates all claim applicability, enforces transitions and rejects
replay or out-of-scope operations. The client is not enforcement.

The existing protected-file reader, wire request and historical
manifest/checkpoint contracts are unchanged. No managed path is
activated by this task. Future explicit managed composition must
select the same independently pinned session for parent and child,
preserve historical reading and use the existing claim-specific
validators rather than treating wire acknowledgement as authority.

## Alternatives considered

- Arbitrary Docker CLI forwarding: rejected; the privileged boundary
  would expose unrestricted or unexpected effects.
- Returning an affirmative record only through the socket: rejected;
  independent retained evidence must remain available to the parent.
- Long-lived multiplexed connection: unnecessary for the initial
  single-worker profile; complicates correlation, lifecycle and replay.
- Polling files or retrying failed exchanges: rejected; obscures
  uncertainty about effects and independent deadlines.
- Generic network transport and service discovery: deferred.

## Consequences

The wire representation is a new version-one local-only contract.
Existing phase, scanner and checkpoint evidence remains unchanged.
The selection and peer authentication do not prove actual daemon
isolation, stable mounts, independent producer enforcement or
quiescence. The supervisor is part of the trusted computing base.
Root-owned filesystem and peer checks are limited to the selected
local Linux profile; actual host ACL, mount and lifecycle protection
must be separately demonstrated. No privileged server or installation
is included in #480.

## Verification

Exercise real unprivileged Unix socket framing and peer-UID rejection,
bounded and malformed responses, exact session/operation correlation,
parent and child query shapes, protected-record digest mismatch,
denial, expiry and historical file-mode compatibility. Synthetic
tests do not establish the operational producer or scanner behavior.

## Related Decisions

- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
- [ADR-173](ADR-173-establish-independent-offline-scanner-executable-handoff.md)
- [ADR-174](ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md)
- [ADR-175](ADR-175-select-bounded-local-independent-supervision.md)
