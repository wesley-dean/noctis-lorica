# ADR-110: Establish Explicit Native DefectDojo Product Adoption

Date: 2026-12-04

## Status

Accepted

## Context

Task #171 implements explicit association with an existing Product.
ADR-012 and ADR-016 preserve scoped native identity and historical
reservations; ADR-014 and ADR-027 prohibit implicit name-match adoption.
ADR-031 requires independent current deployment and destination authority.
ADR-109 establishes shared project coordination and durable first-create
intent. Adoption is a consequential local association, not a remote
mutation or a substitute for reconciliation of uncertain creation.

## Decision Drivers

- Require explicit operator authority for the exact native association.
- Preserve existing local associations and historical reservations.
- Coordinate adoption and creation without a global lock across HTTP.
- Record provenance and preserve uncertainty across interrupted writes.

## Decision

Expose a ProductAdoption command and explicit adopt method on the existing
ProductProvisioner. Require a current provision ProjectWork, independently
selected positive native Product and Product Type IDs, exact expected
remote Product and Type names, and bounded actor and rationale. Names
are corroborating evidence, not lookup keys or ownership assertions.
The remote Product name may differ from the reserved local name.
Do not rename either. A trusted local authorizer must independently
establish current operator identity, exact relationship and authority
for the command, including the deployment, consumer instance, source,
project UUID, native IDs and selected remote context. Caller-supplied
actor or reason does not itself establish permission. The ADR-074
eligibility and exact request/client authority checks remain required.

Acquire the same ADR-109 destination-project lock and require a
validated, explicitly initialized ready intent record. No adoption
around running, indeterminate, no_effect, confirmed or adopting
state; adopted is terminal for the explicit adoption command.
A missing record cannot prove a genuinely new scope. The existing
explicit initialization remains necessary before first adoption.
A current Product binding, partial current association in the selected
instance, any retired Product binding for that project in the instance,
or any current or historical reservation of the requested native
identity across the deployment blocks adoption. Include tombstones.
The complete registry is revalidated under its existing coordination.
No remote call occurs under registry coordination.

Independently retrieve the exact authorized Product Type and Product
detail endpoints, validating positive numeric IDs, parent and exact
expected names under the observed 3.5.400 candidate contract.
Do not search by name, implicitly adopt a collision, create a Product,
merge objects, or modify existing remote findings. Unavailable or
contradictory observations block the operation. Recheck the exact
current registry record and independent approval after retrieval.

Extend the existing version-one project intent vocabulary with
adopting and adopted states, using a distinct exact adoption intent
shape. Preserve a fresh attempt UUID, request ID, source binding,
reserved name, selected native Product and Type IDs and observed
names, actor and rationale. Publish adopting with null outcome ID
and verify readback before local binding publication. Under registry
coordination recheck the exact record, current eligibility,
all reservations and explicit approval once more. Append only the
validated ConsumerBinding through the protected registry writer.
Do not change existing associations, history, allocated name or UUID.
After successful readback and registry lock release, publish adopted
with the confirmed native ID. Retain the intent as audit history
independent of run retention.

An interruption or publication failure after the adopting record
may leave the association absent or already durable. Do not infer
rollback, clear intent or automatically retry. Both creation and
adoption must block on adopting until separately reconciled.
Only after normal completion and lock release return adopted.
Ordinary provisioning can verify an adopted Product by native ID
and parent as an existing binding; mismatched recorded and actual
bindings remain indeterminate. Repeating adoption itself does not
rewrite the audit or create another binding.

## Considered Alternatives

- Adopt an exact-name match without independent approval: rejected
  because visibility and name equality do not establish ownership.
- Append a binding without audit provenance: rejected because a
  local publication or interruption can obscure the authorized decision.
- Bypass unresolved creation intent: rejected because an unknown
  remote effect may already exist.
- Add a remote write or automatic rename: rejected as unnecessary
  and outside the explicit association contract.

## Consequences

An operator can associate an existing, verified native Product without
modifying its remote state. The shared intent prevents another
participating create or adoption while local outcome is uncertain.
Authorization callbacks must remain bounded and local under registry
coordination. Synthetic tests verify these boundaries; production
authority, provider continuity and cross-runner storage behavior
remain unqualified.

## Compatibility and Migration

The registry schema and existing creation-intent shapes remain unchanged.
The permanent project intent record admits two additional states with
a distinct closed payload. Older code fails closed on these states;
do not downgrade by rewriting them. No existing record migration,
new remote API, CLI or automatic recovery is introduced.

## Open Questions and Follow-Ups

- Establish explicit reconciliation of interrupted shared Product intent.
- Compose recurring Engagement provisioning with the same lock and
  confirmed/adopted Product verification.
- Qualify production authorization and shared storage under the
  separately governed integration and operational POCs.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
