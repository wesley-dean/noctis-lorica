# ADR-108: Establish Read-Only DefectDojo Occupancy and Binding Lookup

Date: 2026-12-04

## Status

Accepted

## Context

Task #169 follows the scoped transport and POC C characterization.
ADR-014 and ADR-063 distinguish name candidates from ownership. ADR-060
stores native identities as opaque strings scoped by instance and kind.
ADR-027 requires explicit adoption and stable Product and Engagement
bindings. ADR-107 qualifies candidate API behavior for 3.5.400 only.

## Decision Drivers

- Preserve the distinction between empty, occupied, bound and uncertain
  observations without creating or adopting destination objects.
- Verify exact native identities and independent parent associations.
- Retain conservative pagination, authorization and version boundaries.

## Decision

Implement an adapter-local read-only lookup component over the ADR-087
client. Trusted composition supplies the independently selected consumer
instance, authorized GET scope and independently established installed
API version. Accept only version 3.5.400. The version argument is a
caller precondition; this component does not fetch or qualify the schema.
The caller owns the relationship between the client, instance, installed
version, provider authority, query, and whole-attempt deadline.

For an independently authorized name, exhaust the existing bounded
pagination iterator on products/ using name_exact. Check each returned
name against the requested spelling and validate its native Product and
Product Type IDs. A single matching row is occupied irrespective of its
parent Product Type. Do not return its ID as a binding. Zero rows after
normal exhaustion means missing from the filtered observation, not
provider-wide availability. Multiple records, repeated rows, unexpected
names (including case variants), malformed data or incomplete traversal
are ambiguous. Once an invalid row is detected, stop with ambiguity.
Do not infer provider collation or equivalence from local name policy.
Before consequential allocation, independently establish sufficient
visibility, destination collation and syntax, complete reservations,
and coordination. A filtered absence alone cannot satisfy those checks.

For an existing Product binding, use products/<native-id>/ and verify
the returned ID, a valid current name, and the independently supplied
expected Product Type ID. For an existing Engagement, use
engagements/<native-id>/ and verify its ID, valid name and native
Product parent against the independently verified project binding.
The caller must verify that both bindings belong to the same project
and selected consumer. The Product check is not repeated by the
Engagement lookup. Do not compare current names to old allocated
names as an identity requirement; an observed rename may retain identity.
Missing, unreadable, malformed or inconsistent bound objects are
ambiguous, never an unbound-name absence or authority to recreate.

Require positive integer IDs up to signed 64-bit maximum, excluding
Boolean, and canonical decimal registry-native strings for this adapter.
This is a conservative interface bound, not a measured provider limit.
Reject invalid local scope before I/O. Return a frozen result with one
of missing, occupied, bound or ambiguous, fixed reason when ambiguous,
and the original scoped ConsumerBinding only after successful bound
verification. No raw response or unrelated native ID escapes the lookup.
A bound observation confirms only the selected identity and relationship
at observation time, not historic continuity, durable registry state or
authorization.

No POST, PATCH, adoption, provisioning, implicit context creation,
local publication, retry or transport modification is introduced.
Read failures, including HTTP 404 on a bound object, remain ambiguous.

## Considered Alternatives

- Treat a matching name as a binding: rejected by ADR-027.
- Treat HTTP 404 as proof that a prior binding can be replaced:
  rejected because permissions and provider state can be ambiguous.
- Treat filtered absence as global availability or stop after the first
  match: rejected because visibility, collation and pagination can differ.
- Return arbitrary provider records to callers: rejected to preserve
  the bounded identity and disclosure contract.

## Consequences

Subsequent approved allocation and provisioning tasks can use the
lookup observations as one input to independently authorized decisions.
Strict validation may reject provider response shapes not observed
in POC C. Synthetic tests exercise duplicate, rename, missing, failure,
scope and multi-page behavior without contacting the provider.
Actual multi-page behavior and case collation remain unqualified.

## Compatibility and Migration

No core, wire, registry, transport or configuration schema change.
The new adapter-local interface does not establish production
compatibility or change the ADR-107 limitations.

## Open Questions and Follow-Ups

- Qualify provider visibility, name collation, multi-page behavior,
  and the independently supplied version observation in the intended
  deployment before allocation or mutation.
- Provision, persist and explicitly adopt only through later approved
  tasks with durable intent and reconciliation.

## Related Decisions

- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
