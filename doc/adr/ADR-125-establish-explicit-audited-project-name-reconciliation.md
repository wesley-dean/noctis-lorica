# ADR-125: Establish Explicit Audited Project Name Reconciliation

Date: 2026-12-04

## Status

Accepted

## Context

Task #126 requires explicit project-name reconciliation. ADR-014 and
ADR-062 distinguish immutable allocation, bootstrap drift and UUID-specific
preferred-name requests. ADR-110 permits an independently authorized
native Product adoption with a remote name different from the local
allocation. ADR-124 serializes new allocations and distinguishes remote
occupancy from ownership. Existing ordinary registry updates protect names
and history; ADR-075 establishes audited source migration. The current
reference consumer verifies a bound Product by native identity, not by
its previously observed name.

## Decision Drivers

- Preserve UUID, native associations, source and former name reservations.
- Require independent current administrative authority and actual native
  verification; reject same-name unrelated Products.
- Coordinate with new allocations and shared destination intent.
- Record the local change and its audit in one durable record.
- Avoid remote mutations, implicit recovery and fabricated historical events.

## Decision

Introduce an explicit NameReconciliationCommand identifying deployment,
project UUID, exact previous and target allocated name, all selected native
project bindings, actor and reason. The target is an exact request, not
an automatic slug or suffix. The application accepts only an active
registered project with at least one current native project binding.
Require exact correspondence with every current project binding and an
independently established complete applicable destination scope; unbound
applicable destinations and unknown or unresolved relevant operation
intent must deny reconciliation. An existing adopted Product can be
reconciled after the separately approved ADR-110 adoption, not by name.
This is a conservative local alignment operation. If a remote rename is
needed, it must be separately authorized and already independently
observed; no provider rename, create, merge, deletion or adoption here.
No unbound-project rename is authorized by this interface.

Require the existing deployment-wide name-allocation lock before
destination-project locks in exact instance-ID order. Acquire the registry
lock only in short scopes inside these locks. Never invoke the use case
while holding any of those locks or another work lock. This extends the
ADR-124 ordering and is compatible with ADR-109's destination-project
before registry ordering. Hold the applicable locks through current
verification, publication and normal release. Do not perform external I/O
or nested coordination inside the registry lock. Require independently
verified shared-storage semantics, trusted collaborators for the same root,
and a caller-owned whole-operation deadline.

Validate the exact expected active record and current unique previous
name and native reservations. Reject any target conflict with all current
and retired names (including the project's own historical reservations)
using ADR-063 ASCII-case-insensitive policy. A case-only change is
therefore rejected rather than reclaiming a reserved name. Preserve
complete pending bootstrap claims for unregistered and historically
unreserved sources, including outside this invocation. A change in
bootstrap declaration alone is not authority to rename; independently
verify the current applicable UUID-specific request or equivalent
explicit administrative authorization. Require a bounded trusted local
authorizer returning exactly True before verification and immediately
before mutation. It establishes current actor, source and destination
authority, complete applicable destination set and claims, sufficient
visibility, name syntax and collation against all relevant reservations,
and reconciliation of other relevant outstanding operation intent.
A supplied actor, configuration value, native ID or successful lookup
alone is not authority. No remote I/O or nested locks in this authorizer.

Outside registry coordination, invoke a trusted read-only verification
collaborator for every exact existing native project association.
Require exactly True; failures, absence, ambiguity or inconsistent
responses stop the operation. For the DefectDojo reference integration,
provide a ProductProvisioner verification method invoked under the
already-held shared project lock. Require current eligibility and a
resolved confirmed/adopted permanent Product intent with matching native
ID, Product Type ID and retained original source/name reservation.
Require separately authorized exact Type detail, bound Product detail
with exact target name, and exhausted name_exact listing corroborating
exactly one matching native ID, parent and spelling. Duplicate,
unrelated, malformed or incomplete results deny; name-only lookup cannot
supply a binding. Recheck current eligibility after observation. The
adapter checks Product intent; other relevant intent, actual collation,
permissions, visibility and complete scope remain independent trusted
composition requirements. No provider mutation, new intent, reset or
retry occurs.

Reenter registry coordination and compare the complete observed
starting records and byte lengths. Reject even unrelated observed
changes rather than retrying with stale evidence. The dedicated mutation
revalidates all local reservations and independent authority and writes
the new exact name, appends the previous name to historical_names, and
appends the audit event. Preserve every other field and all native
associations. Use the ADR-067 single-record publication and readback.
Normal release of all scopes is required before reporting success.
An uncertain publication or release requires inspection and explicit
reconciliation, not automatic retry or rollback.

Use registry record schema version four for this transition. Version four
contains lifecycle_history, source_migration_history (each may be empty
if not previously performed), and nonempty name_reconciliation_history.
Each event contains previous, current, bindings (the verified project
ConsumerBinding array in exact instance order), actor, reason and a
canonical UTC timestamp. The chain ends at the current allocated name;
previous names equal the corresponding suffix of historical_names.
Every audited binding must be retained in current or historical consumer
reservations. Read versions one through three unchanged; never fabricate
audit events for preexisting reservations. Protect the new history from
ordinary updates and preserve schema version four during later lifecycle
and source migrations. Expose the history through existing guarded
registry inspection; no new operational CLI.

## Considered Alternatives

- Rename or adopt remotely by matching the requested name: rejected by
  ADR-014, ADR-027 and ADR-110; identity and local labels are independent.
- Allow ordinary registry update or a separate mutable audit file:
  rejected because this bypasses protected-field authority or creates
  a multi-file consistency problem.
- Perform a remote rename and local publication as one operation:
  rejected because no such remote mutation/recovery contract has been
  qualified, and remote and local state are not atomic.
- Hold the registry lock across verification: rejected by ADR-074.
- Reclaim historical or case-equivalent names: rejected by ADR-016 and
  the conservative ADR-063 comparison policy.
- Trust a single filtered result or prior intent without fresh native
  detail: rejected because identity and actual name can change.

## Consequences

An explicitly adopted or otherwise verified already-bound destination
can align its local reporting label without changing native identity or
rewriting provisioning history. Historical reservations accumulate.
Requiring every applicable destination to be bound and already named
as requested limits this initial reconciliation interface; broader
unbound or remote rename workflows require separately reviewed decisions.
External state can change after verification. Neither locks nor
observations establish a remote transaction, distributed fencing,
provider-wide availability or authorization beyond the observed scope.

## Compatibility and Migration

No existing lock encoding, plugin, configuration or provider schema
changes. Only a successfully reconciled record upgrades to version four.
Deploy compatible readers before writing version-four records. Preserve
old intent names as historical reservations and do not rewrite confirmed
or adopted intent history. Previous source migrations remain readable
and subsequent migrations preserve the new audit. No bulk conversion.

## Verification and Follow-Ups

- Verify native adoption followed by local alignment, exact-name
  collisions, unavailable or contradictory identity, duplicate lists,
  pending claims, unresolved Product intent, revoked authority, stale
  registry, contention, publication rejection and audit preservation.
- Qualify actual provider visibility, collation, permissions, pagination
  and cross-runner locks under separately authorized evidence. No live
  provider mutation is introduced.
- Operational composition must establish complete relevant destination
  and intent state; no missing-intent recovery, remote rename or unbound
  reconciliation is implied. Story acceptance remains separate.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-062](ADR-062-establish-explicit-preferred-name-resolution.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-075](ADR-075-establish-explicit-audited-source-binding-migration.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-110](ADR-110-establish-explicit-native-defectdojo-product-adoption.md)
- [ADR-124](ADR-124-establish-coordinated-project-name-allocation.md)
