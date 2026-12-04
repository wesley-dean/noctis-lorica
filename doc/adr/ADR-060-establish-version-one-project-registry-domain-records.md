# ADR-060: Establish Version-One Project Registry Domain Records

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012, ADR-013 and ADR-016 establish independent application identity,
persistent lifecycle, external associations and indefinite historical
reservations.  Task #121 makes their first concrete domain representation
available.  ADR-044 and ADR-045 already specify the identity vocabulary
exchanged with plugins.  ADR-052 keeps operator settings separate from
registry authority.  No operational or production registry exists yet.

A validated record must preserve identity across observed metadata changes
without granting authority to change it.  In particular, two forge accounts
can observe one source; two installations can return the same native ID;
and names can be recycled by an external service.  Consumer stream identity
must not collapse distinct analyzers into a shared destination object.

## Decision Drivers

- Use immutable application-owned identities and immutable in-memory values.
- Preserve current and retired reservations independently of lifecycle.
- Separate pure domain invariants from storage, coordination and authorization.
- Use the existing opaque native ID, instance and UUID representations.
- Avoid reflecting sensitive values in ordinary failure diagnostics.

## Decision

### Record representation

Use a closed decoded JSON record, schema_version exactly integer 1, with
the fields specified in [the registry domain contract](../project-registry.md).
The application owns project_id, allocated_name, source and consumer
bindings, historical reservations and lifecycle.  Deployment identity is
checked against independently selected deployment context.  UUIDv4 generates
new candidates; coordinated allocation must validate uniqueness against
all existing identities before publication.  Validate canonical lower-case
hyphenated non-nil UUIDs without imposing a UUID version on existing records.

Represent a source binding by the structured forge_instance_id and opaque
native_id pair.  Compare exactly, with no coercion, delimiter concatenation,
case folding or account identity.  Separate observed namespace, name and
upstream archive flag from this binding.  Derive canonical_path from the
two name components; do not persist redundant paths or credential-bearing
access URLs.  Discovery and checkout must use separately authorized current
access information.  This task does not prescribe later availability or
discovery evidence fields.

Represent consumer associations using generic project, context and stream
object kinds from ADR-045, scoped by consumer instance.  A stream slot
additionally requires scanner instance and opaque analyzer ID; other kinds
require null stream fields.  Within a project, one active native binding
may occupy a slot.  A native object reservation is the consumer instance,
kind and native ID triple, irrespective of the stream slot.  Equal IDs
across different kinds or instances are independent; distinct streams
cannot claim the same native object.  Partial association inventories are
permitted; proof of parent-object relationships and remote compatibility
requires separately authorized consumer work.

### Local and snapshot invariants

Represent lifecycle with active, archived or deleted.  Upstream archival
does not change application lifecycle.  Logical deletion retains all
current and historical reservations.  Keep historical source bindings,
consumer bindings and allocated names in explicit arrays.  Reject duplicate
current or retired reservation keys within a record and across the complete
deployment snapshot, including tombstones.  Retired consumer slots can
have multiple distinct retired IDs, but no retired ID may be reused as
an active binding.  Historical installations need not still be configured.
Require exact allocated-name uniqueness; destination-specific validity,
canonicalization and occupancy are later allocation checks.

Use frozen, slotted domain records and tuples; parse finite decoded objects
without mutating caller data.  Unknown fields, wrong types, versions,
ownership and collisions fail closed with fixed RegistryValidationError
diagnostics.  Use the ADR-044 opaque text and name-component limits and
ADR-039 configured identifier grammar.  Avoid automatic value-bearing
representations.  These restrictions do not prove arbitrary metadata is
nonsecret or establish trust in an external observation.

A replacement value can represent changed metadata, but constructing it
does not establish continuity with a prior snapshot.  Mutation must verify
UUID and reservation preservation under writer coordination.  This task
defines reservations, not lifecycle transition audit or migration operations.
Those later tasks must specify durable audit semantics and explicitly review
any record schema evolution before use.

### Boundaries

No raw JSON loading, directory enumeration, initialization, record
publication, remote object association, name allocation, lifecycle
transition, migration or authorization is introduced.  Task #122 owns the
strict file-loading boundary, independent UUID filename checks and registry
read port.  Task #123 owns coordinated mutation and prior-state continuity.
A complete-snapshot validation is neither a filesystem integrity check nor
a transaction.  Do not substitute an empty snapshot when existing registry
state is missing or corrupt.  ADR-055 and ADR-056 remain governing.

## Considered Alternatives

- A slug, path or forge-native ID alone cannot represent stable project
  identity across installations, renames and recreation; ADR-012 rejects it.
- Mutable dictionaries would be convenient for JSON adapters but allow
  unintentional mutation of already validated values and nested collections.
- Consumer IDs scoped only to analyzer slots could allow one destination
  object to be inadvertently assigned to distinct streams.  Independent
  slot and native reservation checks detect that conflict.
- Retiring reservations only in external audit logs would make safe
  allocation depend on unrelated retention and log availability.
- Combining persistence and domain validation now would introduce the
  coordination and recovery responsibilities assigned to later tasks.

## Consequences

### Positive and expected outcome

The read adapter, allocator and later mutation use cases can share a
versioned domain model, validate snapshot uniqueness and reason about
identity without depending on filesystem or product-specific APIs.
Renames can preserve UUID and source binding while changing observed metadata.

### Costs and risks

Historical collections grow; they cannot be truncated merely to satisfy
storage limits.  Operators need protected backups and explicit migration
procedures.  Exact names do not resolve destination collation or remote
occupancy.  Frozen Python values are an ordinary programming contract,
not a security boundary against hostile code.  Validation of a candidate
snapshot does not prove that earlier reservations have not been lost.

## Compatibility and Migration

There is no established production registry to migrate.  The record
representation is distinct from editable project configuration, and does
not change the deployment or plugin protocol schemas.  Future registry
schema changes must be versioned and reviewed with a migration and recovery
policy preserving all prior identities.  No automatic reclamation or
implicit remote object recreation is authorized.

## Open Questions and Follow-Ups

- Establish bounded file reads, initialization distinction and lookup in #122.
- Establish coordination and mutation continuity in #123.
- Define audited lifecycle and migration history in #129 and #132.
- Establish destination occupancy, remote association and shared-storage
  behavior under their respective approved tasks and controlled proofs.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
