# ADR-148: Establish Independent Consumer Evidence and Current Authority

Date: 2026-12-05

## Status

Accepted

## Context

ADR-147 defines the plan and independent claim verifier interface.
Task #401 supplies a concrete, offline, read-only operator control
plane and corroboration boundary. A candidate plan cannot authorize
itself; preflight's read-only probe policy is not a mutation grant.
Native receipt authentication and per-attempt transport authority
remain #402; full runtime composition remains #399.

## Decision

Require a separately selected absolute protected authority file,
independently retained raw file SHA-256, and separately selected
absolute evidence directory. Authority version one pins the entire
plan SHA-256 and exact deployment/storage/registry/run/header/named
consumer scope, exact issuer per required claim class, external
supervisor identity and explicit validity interval. Operator
authenticates issuer and supervisor administrative roles out of band
and protects all file ancestry, ownership, selection and publication.
Use existing bounded strict JSON and protected file checks, disclosure
guard, and exact raw digest comparisons. Neither owner/mode nor a
digest alone authenticates a malicious trusted owner.

Each evidence reference selects the exact protected digest-named JSON
record in that directory, never a candidate-supplied filesystem path.
It records exact scope and claim path, independently authorized issuer,
claim-specific observation method, observation and expiry UTC seconds,
source-system and record identity, and structured observed payload.
Compare canonical typed observation to the exact relevant plan
projection, omitting digest-reference maps to avoid circular hashes.
For expected coverage the independently produced observation lists
the ordered full project/stream obligations. Current source evidence
includes the exact normalized observation and forge scope. Native
scope and retained inventory include selected IDs and observations.
Installation evidence identifies selected installed content; provider
qualification includes exact version and effective settings.
Freshness evidence selects the stream and original artifact references.
Operation/stream authority selects exact configured settings and
work. Require supervisor records for ownership, retention, egress,
deadline and installation controls; containment policy identifies
external isolation and stop policies. Initialization evidence
requires independently reviewed complete-history and no-prior-intent
records from the designated supervisor, separately scoped to the
exact initialization selection. These are authenticated
administrative records only within the independently trusted
operator control plane, not remotely or cryptographically verified
source-system signatures. The issuer is responsible for obtaining
and verifying the actual source record; an echo from the candidate
plan is not independent evidence.

Require all intervals to be currently valid on trusted local UTC
time, at most 24 hours, with evidence expiry no later than authority
expiry. Use shorter intervals appropriate to current observations
and external controls. Reread the pinned authority and evidence,
and current resolved deployment digest on each current check.
Withdrawal, replacement, missing files, stale/expired observations,
wrong issuer, scope, method, payload or digest fail closed. Supervisor
must withdraw authority when conditions change, including current
source authorization or ownership; authority is not an uninterruptible
lease and file reads do not establish continuous external fencing.
Replacement requires a separately selected new digest; no automatic
renewal or fallback. No credential or environment lookup.

At initial selection, corroborate installed consumer content through
existing inert plugin discovery and identity capture, current
registry source and native associations and retained stream subset,
exact current checkpoint digest/absence, original successful managed
scan checkpoint and actual generation/individual artifact evidence.
For explicit initialization, corroborate absence of exact permanent
intent/order/checkpoint record and prior applicable native reservation.
Absence cannot prove no prior effect; independently reviewed
history evidence and actual runtime checks remain necessary. For
protected initial observation require independently enforced stable
storage and exclusive writer/retention control; no new locks,
storage writes, network requests or initialization. Runtime must
revalidate actual local state under applicable locks. The separate
current guard rereads authority/evidence and resolved deployment
without acquiring storage locks; it is not a replacement for current
eligibility, native relationships, exact target authorization,
ordering, effect containment, or authentic receipt verification.

## Alternatives

- Let candidate configuration or the plan select its own issuer:
  rejected as self-authorization.
- Treat a single confirmation flag or hash as actual evidence:
  rejected; require scoped structured independently sourced records,
  and corroborate actual local state where possible.
- Claim a protected file proves current external fencing or a future
  provider outcome: rejected; operator supervision is an explicit
  deployment assumption, with revocation and runtime checks.
- Acquire coordination locks or initialize missing records during
  evidence selection: rejected to preserve read-only scope and
  existing lock ordering.

## Consequences

A standalone CLI can select explicit independent control-plane
records without arbitrary callback injection from command arguments.
The operator must establish trustworthy issuers, clock, external
controls, record provenance and current validity. Local checks
corroborate observable state only; actual remote source observations,
provider qualification, complete independently planned coverage and
external supervision remain external administrative evidence.
Fail closed on missing or inconsistent evidence. This is not live
provider qualification, continuous fencing or an operational grant
by itself. Native transport and runtime integration are separate.

## Compatibility

No existing persistent state or plan schema changes. The separate
authority and evidence record contracts are version one.

## Related Decisions

- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
- [ADR-145](ADR-145-compose-explicit-shared-consumer-parent-readiness.md)
- [ADR-146](ADR-146-compose-independent-named-consumer-delivery.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
