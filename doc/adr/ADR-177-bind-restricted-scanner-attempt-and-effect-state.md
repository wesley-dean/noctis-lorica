# ADR-177: Bind Restricted Scanner Attempt and Effect State

Date: 2026-12-08

## Status

Accepted

## Context

ADR-175 and ADR-176 select a typed local mediation boundary. The
wire carries the actual generation, attempt, workspace and scanner
request digest, not the complete independent launch policy. A digest
does not authorize executing a command or reading an arbitrary
candidate-selected path as root. Task #485 separates this bounded
operation core from the independent session lifecycle in #481.

## Decision

For the single-worker operator-assisted MVP, select one protected
root-owned exact scanner request file and independently retained raw
SHA-256. The independent supervisor must obtain the actual complete
bounded request through a controlled handoff and independently
reconstruct/compare the complete expected request against the
installed reviewed deployment, original or derived durable started
checkpoint, source revision, policy, selected image and current
authority before pinning it. The executor's request digest alone
never supplies the selected path or pin. Manual operator-assisted
handoff is acceptable; no general request repository or automated
admission controller is selected. The session lifecycle and actual
handoff composition remain #481/#482.

Reuse the protected root-owned reader with its 64 KiB limit for
the selected request; larger requests are not supported by this
initial profile. Verify raw bytes against the retained pin, current
ADR-173 administrative handoff and ADR-176 session selection,
including exact scope, supervisor, analyzer, identity and image
references. Reconstruct a closed immutable typed attempt plan
without reading executor-owned workspace files as root. The actual
current deployment, durable intent, stable sources, selected input
integrity and effective daemon controls are required independent
measurements, not consequences of parsing the request.

Reuse the existing fixed offline create vector and exact mount role
projection as pure helpers; retain all existing unprivileged checks.
The independently controlled mediator derives arguments internally
from the separately checked plan and actual fixed operation. It never
forwards executor-selected CLI arguments, selectors or endpoints.
The daemon and independent control ports are mandatory trusted
supervisor selections, not wire data, and have no default.

Enforce serial admission and a bounded request-ID replay set within
the selected session. Bind every child operation to exact request
digest, generation, workspace and attempt. Parent image inspection
may omit the attempt binding after this plan is selected. The
session layer must separately handle authorized pre-attempt image
inspection and parent claims. No new wire version or existing
query/record schema change is needed. Require actual image and
volume inspection before preparation, exact independent prepare
observation before create, actual full ID and mount/user inspection
before launch, independent exact launch observation and renewed
controls before start, then wait and exact-ID removal. Repeated
read-only observations and inspections are allowed where applicable;
repeated or reordered mutations are not.

Mark create, start and removal unresolved before their effect.
Do not repeat an uncertain mutation. A lost create response cannot
authorize guessed-ID cleanup. A known actual full container ID may
be removed once with separately bounded independent cleanup
authority even when ordinary authorization is withdrawn. An
uncertain removal remains unresolved. Confirmed removal does not
establish former-writer absence; the exact quiescence claim still
requires actual independent controls.

The core checks a finite monotonic budget, session/authority expiry
and mandatory current control at each normal operation. The
independent controller must enforce current actual intent, effective
identity, input freshness, protected storage, exact mount sources
and stable writers before and through effects; path syntax and
Docker metadata do not establish this. The session must enforce
deadline, revocation and exact stop independently even if the
synchronous dispatcher or client is blocked. Do not use the
dispatcher lock as an independent stop mechanism. No operational
record is published by this core.

## Alternatives considered

- Forward candidate argv or a candidate-selected request path:
  rejected because it grants privileged unbounded input and effects.
- Duplicate the scanner launch policy in a separate privileged
  implementation: rejected; share the existing pure fixed vector
  and role projection to reduce drift.
- Implement generalized admission and automatic request storage:
  deferred; one protected operator-selected request is sufficient
  for the initial bounded attempt.
- Treat process return, pathname validation or an in-memory lock as
  independent enforcement: rejected; these are not proof of actual
  control or writer absence.

## Consequences

The core is testable with inert daemon and independent control
collaborators, but is not a deployable supervisor. The real
independent controls and protected publication remain #481;
managed activation remains #482. No new privileged installation
or environment change is authorized. Retain the existing reference
scanner direct mode and historical evidence semantics unchanged.
Actual qualification is separate and may refuse an unsupported
host. This preserves ADR-169's minimum operator-assisted scope.

## Verification

Exercise independently pinned request bytes and exact binding,
scope and mount roles, fixed offline operations, preparation and
launch gates, volume refusal, replay, reordered and conflicting
effects, actual full ID cleanup, authority withdrawal and uncertain
create/removal with inert daemon operations. Existing scanner
regressions verify unchanged direct vector and mount checks.
Synthetic control fixtures do not establish operational protection.

## Related Decisions

- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
- [ADR-171](ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
- [ADR-173](ADR-173-establish-independent-offline-scanner-executable-handoff.md)
- [ADR-175](ADR-175-select-bounded-local-independent-supervision.md)
- [ADR-176](ADR-176-define-bounded-local-supervision-wire-contract.md)
