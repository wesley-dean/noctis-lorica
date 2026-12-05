# ADR-131: Establish Explicit Product Intent Reconciliation

Date: 2026-12-05

## Status

Accepted

## Context

Task #343 decomposes #182 into separately reviewable shared Product,
Engagement and analyzer-stream recovery boundaries. ADR-109 and ADR-110
retain permanent Product intent across run retention. A remote create
or local adoption may be complete before final intent publication.
ADR-107 did not establish a provider idempotency key or a method to
prove lost create completion from name occupancy.

## Decision Drivers

- Preserve original intent, native identity, and explicit adoption audit.
- Distinguish independent causal evidence from current object existence.
- Recover an already published association without repeating remote work.
- Reject ambiguity, changed authority, historical collisions and unsafe retry.

## Decision

Add ProductProvisioner.reconcile to the existing project-scoped
boundary. Select an exact current provision ProjectWork, independently
observed canonical permanent intent digest and positive native Product ID.
Require running, indeterminate or adopting state, original source and
reserved name, independent former-owner quiescence, and current explicit
recovery authority. Independent correlation must establish that the
candidate ID is the result of this original create, or the exact
original explicitly authorized adoption. For example, a retained exact
operation-correlated create response with native ID can contribute
evidence; HTTP status, name or an existing binding alone cannot.
The original adoption ID, actor and rationale remain unchanged.
Callbacks receive original canonical intent bytes and exact work;
they must be bounded, local, nonmutating and independently trusted.
The digest is a comparison token, not proof of authenticity.

Hold destination-project coordination throughout; never hold registry
coordination across external I/O. Revalidate current ADR-074 eligibility,
unique local name reservation, native reservations including historical
owners and existing associations. Reject partial associations and
conflicting or retired Product bindings. If a Product binding already
exists, require exactly the selected binding and sole current ownership.
Use separately authorized GET of the original Product Type and native
Product detail; verify original Type identity/name, Product ID, parent
and original expected remote name. A renamed unresolved candidate
requires separately governed resolution; the existing resolved-binding
rename behavior is unchanged.

Repeat independent evidence and quiescence checks and reread exact
intent before local publication. Recheck current registry record and
authority under its own coordination. Append only a missing verified
association; if already published, do not rewrite it. Reobserve the
exact expected association and current authority after registry release.
Recheck original intent, quiescence and correlation before publishing
the original intent with confirmed or adopted state and exact native
ID. Use protected existing publication and validated readback. Return
only after normal project lock release. A local publication or release
failure requires inspection, not internal retry or rollback.

Missing, ambiguous, unauthorized or contradictory evidence remains
unresolved with fixed safe reason codes; no raw responses or credentials
are retained. Neither an absent object nor a missing response is proof
of no effect. No reset, retry, no-effect transition, remote POST,
implicit adoption, deletion or compensation is offered. Running intent
may remain running after an unsuccessful recovery; it still blocks
all new creates and adoptions.

## Considered Alternatives

- Name lookup after timeout: rejected because existence is not causal
  correlation and names are not native identity.
- Trust a durable binding alone: rejected because local state cannot
  independently establish the original operation or remote continuity.
- Reset the journal or retry POST: rejected because a prior effect may
  already exist and the provider does not supply verified idempotency.
- Introduce a second permanent journal: deferred; the original exact
  state, external retained evidence and existing protected record
  suffice for the bounded explicit reconciliation interface.

## Consequences

A conclusive original association can be recovered without remote
mutation. Genuine response loss without independent causal evidence
may remain unresolved indefinitely and require operator intervention.
The caller must retain evidence outside this boundary and establish its
authenticity and recovery authority. No new evidence acquisition service,
CLI, cross-host fencing or live qualification is provided.

## Compatibility and Migration

The version-one permanent intent and registry record shapes are unchanged.
Existing readers and resolved binding behavior remain unchanged. No
implicit migration or fresh initialization is permitted. Engagement and
analyzer checkpoint recovery are separately approved work.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-110](ADR-110-establish-explicit-native-defectdojo-product-adoption.md)
