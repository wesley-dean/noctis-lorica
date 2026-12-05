# ADR-132: Establish Explicit Engagement Intent Reconciliation

Date: 2026-12-05

## Status

Accepted

## Context

Task #344 implements the permanent recurring Engagement recovery portion
of #182. ADR-111 records a separate context intent scoped to a stable
Product; ADR-131 establishes explicit Product recovery. A remote
Engagement may exist even when its local association or final intent
is absent. POC C does not establish an idempotency mechanism or causal
proof from name occupancy.

## Decision Drivers

- Preserve the native Product and recurring Engagement relationships.
- Require independent original-operation correlation and current authority.
- Recover uncertain local publication without another remote mutation.
- Retain submitted dates and parameters without overstating observed behavior.

## Decision

Extend EngagementProvisioner with explicit reconcile. Select the exact
canonical digest of a running or indeterminate context intent and an
independently correlated positive native Engagement ID. Require the
original submitted context plan fields, original source binding,
resolved Product intent, current Product binding and current provision
work. A different request ID may identify the recovery, but the
original request and attempt remain immutable. Require independent
former-owner quiescence and original-effect correlation, not a name
match, HTTP status, existing local association or filtered absence.
Callbacks receive original canonical intent bytes and exact plan;
they must be bounded, local, nonmutating and independently trusted.
Current context authority and separate explicit recovery authority
are both required. The digest is a comparison token, not proof
of evidence authenticity.

Hold the existing destination-project lock throughout. Use short
registry transactions to verify exact current eligibility, parent
ownership, complete native reservations and absence of conflicting
historical context or partial stream associations. Accept an already
published context only if it is precisely the selected current binding
with sole ownership. Never hold registry coordination across HTTP.

Retrieve independently authorized native Product Type, Product and
Engagement details using the established scoped GET boundary. Verify
the original context name, exact native ID, Product parent, In Progress
status and true deduplication_on_engagement policy. The submitted
dates and CI/CD type remain original intent fields; do not assert
independent remote readback of fields not qualified by ADR-111.
Changed unresolved name or policy requires separate resolution.
Resolved native identity retains the existing rename behavior.

Recheck both permanent intent records, current quiescence and causal
evidence before registry publication. Revalidate exact current registry
state and independent authority; append only a missing exact binding,
or retain an already published binding without rewriting it. Reobserve
the expected registry record and authority, original parent and context
intent and independent evidence before writing the original context
intent with confirmed state and exact native ID. Use protected existing
publication and readback. Return only after normal shared lock release.
A local publication or coordination failure requires inspection and
explicit recovery, not automatic retry or rollback.

Missing, contradictory, revoked or ambiguous evidence retains
unresolved intent and fixed safe reasons. Do not persist raw responses
or credentials. No POST, remote update, compensation, reset, no-effect
inference or implicit adoption is introduced.

## Considered Alternatives

- Recreate by name after timeout: rejected because duplicate or
  unrelated remote context may exist.
- Confirm from a local binding or filtered occupancy: rejected because
  neither proves causation or current remote relationship.
- Change original submitted dates to current configuration: rejected
  because this is recovery of exact original intent, not a new context.
- Add a second permanent recovery journal: deferred because existing
  exact intent, independent retained evidence and protected publication
  suffice for the bounded interface.

## Consequences

Conclusive original context associations can be recovered without remote
mutation. Missing independent causal evidence can leave the scope
unresolved indefinitely. The caller retains evidence and verifies
authenticity, current authorization and deadlines. No CLI, production
integration, distributed fencing or live qualification is introduced.

## Compatibility and Migration

The version-one Product and Engagement records and registry shape remain
unchanged. Existing resolved binding behavior is unchanged. Analyzer
checkpoint reconciliation remains separately governed.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-111](ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md)
- [ADR-131](ADR-131-establish-explicit-product-intent-reconciliation.md)
