# ADR-069: Establish Historical Reservation Queries

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012 establishes application-owned project identity and scoped external
bindings.  ADR-014 and ADR-016 require allocated names and former bindings
to remain reserved, including for archived and deleted projects.  ADR-021
separates evidence expiry from retention of registry identities.  ADR-060
and ADR-061 establish the persistent record and validated snapshot;
ADR-063 defines conservative local name collision comparison.  Task #131
exposes the existing reservations for consistent queries and allocation
without introducing a second persistence authority or a reclamation policy.

## Decision Drivers

- Preserve every current and retired reservation across all lifecycle states.
- Distinguish current ownership from historical reservation.
- Keep native object identities independent of mutable paths and analyzer slots.
- Use the same local name comparison for queries and new allocations.
- Preserve the existing registry schema and evidence-retention boundary.

## Decision

### Query contract

Expose immutable ReservationMatch values containing the owning project
record, exact reserved value and a historical flag.  Historical indicates
a retired binding or name, not the project lifecycle.  A deleted project's
current source, consumer bindings and allocated name remain reserved.

Provide the following read-only methods on RegistrySnapshot:

- source_reservations(source) matches the complete installation/native-ID
  pair against the current source and all historical sources.
- consumer_reservations(consumer_instance_id, kind, native_id) matches the
  exact consumer-native reservation triple across current and historical
  consumer bindings.  Scanner and analyzer slots do not redefine native
  object ownership.
- name_reservations(name) matches current and retired names using
  ADR-063's ASCII-case-insensitive comparison, preserving exact stored
  spelling and punctuation.  Do not slugify or Unicode-normalize names.
- occupied_names returns an immutable tuple of all current and retired
  allocated names for the local name allocation policy.

Each query returns a tuple ordered by the validated snapshot's project UUID
order, then current and historical collection order.  An empty tuple means
no matching reservation was observed in that snapshot.  Source and
consumer native identities have exact global uniqueness under ADR-060.
Names can have multiple matching legacy case variants because the
persisted uniqueness invariant is exact; return every match rather than
arbitrarily choosing an owner or silently discarding existing reservations.
Malformed lookup identities fail with fixed validation diagnostics.

The existing by_id and by_source methods retain their behavior.  A retired
source is not a current source lookup alias.  A reservation result does not
establish authorization, availability, remote ownership or destination
compatibility.  Queries assume the complete validated snapshot supplied by
the reader and applicable coordination; they cannot detect unobserved
loss of an individual record.

### Allocation and retention

Use source reservation queries and the occupied-name inventory inside
the existing coordinated registration scope.  Existing current sources
continue to resolve to their existing record, including tombstones.
Reject reuse of retired source bindings and occupied names.  Keep the
complete proposed snapshot uniqueness validation for consumer reservations.
No historical entry becomes available because an owning project is inactive,
a source or consumer object is absent, or its scan evidence has expired.

Persist reservations in the project records already governed by ADR-060
and ADR-068, not in report directories or a separate mutable index.
The queries do not access or modify reports, registry files or remote
services.  Ordinary updates and lifecycle transitions continue to protect
historical fields.  Source binding migration and audited retirement remain
separate reviewed workflows.

Under ADR-021, operational report retention must not remove or modify any
registry record or history.  The offline fixture removes synthetic report
evidence only and checks that the registry bytes and query results are
unchanged.  This verifies independence from evidence presence, not an
operational expiry algorithm, retention authorization, coordination or
shared-storage recovery.  Those require the later retention implementation
and controlled tests.

## Considered Alternatives

- A separate persistent reservation index would require coordinated
  multi-record publication and recovery without adding a new authority.
- Current-only queries would conceal retired bindings and permit unsafe
  reuse after migration or deletion.
- Filtering out inactive records would treat lifecycle as permission to
  reclaim identities, contrary to ADR-016.
- Returning one case-insensitive name match would hide legacy ambiguity.
- Reconstructing reservations from reports or live remote objects would
  lose identity history when evidence expires or objects disappear.

## Consequences

Later allocation and migration workflows can inspect the same immutable
reservation inventory without inventing additional storage state.  Queries
scan the bounded snapshot and require no persistent index.  Case-variant
legacy reservations remain visible; destination-specific comparison and
occupancy still require the appropriate integration.  No retention,
reclamation or remote deletion operation is authorized by these methods.

## Compatibility and Migration

No persistent schema, CLI or plugin changes.  Both existing record
versions remain readable; no records are rewritten merely to expose
reservations.  Continue to retain all UUIDs, native bindings, names and
lifecycle audit history in backups and recovery.  Do not normalize legacy
values in place.

## Verification and Follow-Ups

- Verify current and retired lookups across all lifecycle states,
  installation and object-kind distinctions, case-variant names, invalid
  queries, conflicting allocation, and unchanged registry bytes after
  synthetic report evidence expiry.
- Task #132 implements explicitly authorized source binding migration.
- Task #128 integrates destination occupancy and coordinated allocation.
- Later retention and POC D must establish actual expiry, coordination
  and recovery behavior independently of this fixture.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-068](ADR-068-establish-audited-project-lifecycle-transitions.md)
