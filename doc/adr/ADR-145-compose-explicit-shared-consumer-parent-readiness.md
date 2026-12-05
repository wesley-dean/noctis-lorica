# ADR-145: Compose Explicit Shared Consumer Parent Readiness

Date: 2026-12-05

## Status

Accepted

## Context

Task #395 separates shared Product and Engagement provisioning from
individual analyzer delivery in #188. ADR-109 and ADR-111 provide
distinct permanent intent records and share destination-project
coordination. Missing state is not authority to initialize, and a
confirmed Product can remain useful even when context preparation
fails or becomes uncertain.

## Decision

Provide SharedReadiness over the existing EngagementProvisioner and
its same-storage ProductProvisioner. Accept one exact EngagementPlan
and independent current plan authority and shared integrity/ownership
checks. Use the existing current project eligibility, native
association, exact target credential/client and provider verification
boundaries; do not construct a second transport or change existing
provisioning behavior.

Observe both exact protected permanent intents under the existing
destination-project lock using the existing closed record validators.
Verify current registry eligibility, native ownership including retired
reservations, and matching parent identity under a brief registry
transaction. Missing, conflicting, malformed, or unresolved records
do not authorize creation. Require independent local authority
throughout; caller owns protection and ownership across lock gaps.
No registry lock spans HTTP. Release the project lock before invoking
the existing coordinated public provisioner methods; never nest it
or acquire it while holding a stream lock.

Provide separate explicit new-scope selections and independent
no-prior-intent proof callbacks for Product and Engagement. Only
initialize an observed missing record with its own explicit selection
and existing initialize boundary. An existing record paired with
initialization selection is stale, not permission to reset or
reinterpret scope. Existing initialize independently rechecks absence,
eligibility, reservations and authority under its lock. Never infer
a new scope from absence of a binding or record.

Call ProductProvisioner.provision once for ready or resolved intent;
existing resolved parents are verified by exact native GET. Retain
verified Product binding and outcome after normal release and
protected local reobservation. Only then prepare the Engagement
through its own existing initialize and provision boundaries.
No-effect blocks further work, and unresolved effects remain
indeterminate. No automatic retry, adoption, reconciliation or
compensation. Return fixed structured readiness status, individual
parent statuses and exact verified bindings; preserve a previously
verified Product if Engagement work is blocked or uncertain.
Final ready requires both confirmed/adopted Product and confirmed
Engagement permanent intents and exact matching active native
bindings after normal release. Recheck current authority and
integrity. A result is an observation, not an authorization grant,
a transaction or a guarantee of current remote state.

## Considered Alternatives

- Initialize automatically on missing intent: rejected because lost
  history could authorize duplicate remote creation.
- Implement a combined transaction or nested project locks: rejected
  because existing coordinated provisioners already own their lock
  lifetimes and remote/local effects are not atomic.
- Roll back a confirmed Product after context failure: rejected
  because it destroys verified prior work and introduces remote
  compensation risks.
- Select or deliver analyzer work during parent preparation: rejected
  because stream selection, exact artifact verification and ordering
  have separate responsibilities.

## Consequences

Later consumer composition can use verified shared parents without
duplicating provisioner logic. A missing or uncertain intent blocks
the corresponding scope until separately governed resolution.
The extra local observations and repeated parent verification incur
bounded I/O and preserve explicit partial outcomes. Each operation
retains existing independent credential and provider authority.
Synthetic fixtures exercise protected local state and fake HTTPS,
not production qualification, fencing or live interoperability.

## Compatibility and Migration

No persisted schema change, remote recovery, implicit initialization,
scanner or checkout invocation, import, or provider policy expansion.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-111](ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md)
- [ADR-131](ADR-131-establish-explicit-product-intent-reconciliation.md)
- [ADR-132](ADR-132-establish-explicit-engagement-intent-reconciliation.md)
- [ADR-144](ADR-144-select-exact-checkpoint-based-retry-work.md)
