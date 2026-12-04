# ADR-067: Establish Coordinated Single-Record Registry Mutation

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012, ADR-013 and ADR-016 require durable immutable project identity,
serialized allocation and preservation of historical reservations.
ADR-060 and ADR-061 establish closed version-one records and complete
observed-inventory validation.  ADR-056 provides atomic single-record
publication; ADR-066 provides the deployment-wide exclusive registry lock.
Task #123 composes these boundaries.  It does not implement the later
authorized onboarding, audited lifecycle, migration, or destination
reconciliation workflows.

A caller must be able to inspect the current registry and make a bounded
decision while holding the same coordination used for publication.
Merely validating a candidate before acquiring a lock is insufficient.

## Decision Drivers

- Prevent duplicate native source identities and name allocations.
- Preserve immutable UUIDs, existing associations and all historical
  reservations across ordinary updates.
- Reject stale expected records and incomplete or invalid inventories.
- Distinguish failed publication from uncertain outcomes.
- Avoid a multi-file transaction claim or implicit registry initialization.

## Decision

### Coordination and mutation port

Expose RegistryWriter.transaction() returning a context containing a
RegistryMutation port.  JsonRegistryWriter composes the filesystem
coordinator, JSON reader and atomic record publisher against one
independently observed storage identity and expected registry UUID.

Acquire the ADR-066 exclusive registry key before reading any records.
Validate the complete observed inventory while holding the lock and expose
its immutable starting snapshot.  The scope permits at most one mutation
attempt, including a no-op or rejected attempt.  Invalidate it before
releasing the lock.  Callers must not transfer the scope or descriptors
between processes or threads.  The scope is a cooperative programming
contract, not an authorization or security capability.

Callers can inspect the starting snapshot to make a decision under
coordination.  A result is successful only after normal context exit.
A later body or release error cannot roll back an already published
record.  This is not a general-purpose transaction manager.

### Registration and protected updates

Register accepts a validated source binding and observed source metadata,
plus an exact caller-selected allocated-name candidate.  If that current
source binding already belongs to a project, return the complete existing
record without changes, including for archived and deleted projects.
A changed proposed name or metadata is not implicit reconciliation or
reactivation.  Historical source reuse is rejected.

For an unregistered source, check current and historical names under
ADR-063's conservative ASCII case comparison and reject conflicts without
suffixing.  Generate a fresh UUIDv4 candidate within the lock, construct
an active version-one record with empty associations and history, and
validate complete proposed snapshot uniqueness before publication.
A UUID collision fails rather than replacing the owner.  No current
authorization, source eligibility, destination occupancy or recoverable
project-configuration initialization is inferred from this operation;
those use cases remain separate.

Update requires the complete expected previous domain record and a
replacement.  Compare the expected value with the current record under
coordination; reject missing or differing values.  Equality is a no-op.
This is value comparison, not a durable revision counter and not proof
against a prior change that has returned to the identical value.

Ordinary updates may replace observed source metadata and append validated
consumer bindings to the existing ordered tuple.  They cannot remove,
reorder or replace existing bindings, change UUID, deployment, source,
allocated name, lifecycle or any historical reservation.  A deleted
record cannot be modified.  Audited lifecycle, name and source/binding
migration workflows must explicitly extend the protected boundary under
their own accepted decisions, not bypass it with direct publication.
The caller remains responsible for authorization and remote association
evidence; append support is not a provisioning workflow.

### Publication and failure

Serialize the closed version-one record to compact sorted-key JSON with
ASCII escapes, after the structural disclosure guard.  This guard cannot
establish that arbitrary opaque metadata is secret-free.  No credential
provider is invoked.

Validate global UUID, native binding and exact name uniqueness on the
complete proposed record tuple.  Retain actual observed per-record byte
lengths in the reader snapshot (in UUID order) to check prospective
aggregate limits without assuming existing files have canonical encoding.
Require the ADR-061 count, per-record and aggregate limits before writing;
never truncate history or discard tombstones to fit.

Read the complete snapshot again immediately before publication and reject
observable value or byte-length changes.  This does not establish atomic
compare-and-swap against noncooperating writers.  Publish only
registry/projects/<project-uuid>.json using ADR-056, with missing-target
permission only for a new registration.  Use the explicitly selected
protected file mode (0600 by default; 0640 and 0660 supported).
Read the complete observed inventory back under the lock and compare
records and lengths with the intended result.

A pre-replacement publication rejection preserves the prior destination
as specified by ADR-056.  An attempted replacement failure or failure of
post-publication verification has an indeterminate outcome.  Release
failures also require reconciliation rather than blind retry.  Reacquire
coordination and inspect actual durable state and any staging before
deciding how to proceed.  No automatic rollback, retry, or deletion of
other invocations' files occurs.

### Explicit initialization boundary

The writer requires an independently expected, already initialized
registry UUID.  It never accepts an uninitialized expectation, creates
a missing registry or marker, or interprets an empty or missing inventory
as permission to recover.  A legitimate initial provisioning operation
must be separately explicit, independently establish a new deployment's
uninitialized expectation, verify the absence of prior durable state and
evidence, and occur under global quiescence and the applicable
coordination.  Retain the expected registry UUID outside candidate
storage.  Partial or interrupted provisioning requires reconciliation.

This decision establishes the boundary for initialization, not an
initialization command or recovery implementation.  Fixtures provision
synthetic empty registries directly.  A reviewed initial provisioning
workflow remains necessary before operational deployment; #136 separately
owns recoverable per-project registration and settings creation.

## Considered Alternatives

- Acquiring coordination only at publication would leave allocation and
  stale-record decisions vulnerable to races.
- Allowing arbitrary replacement of an entire record would permit loss
  of historical identity and unaudited lifecycle or binding changes.
- Rewriting all records would broaden failure scope and would still not
  establish multi-file atomicity.
- Treating duplicate source observations as new registrations would
  duplicate application identities.  Implicitly applying a changed name
  or lifecycle would violate separate reconciliation authority.
- Inferring initialization from a missing marker or directory would risk
  silently replacing lost registry state.
- Assuming canonical re-encoding sizes for existing records could
  underestimate actual reader resource consumption.

## Consequences

A coordinated local persistence port supports one durable project record
registration or update while protecting current and historical identity.
Complete inventory validation and readback incur additional bounded I/O.
The port depends on all participating writers honoring the same lock;
local metadata checks cannot fence a lost shared filesystem lock.

Local multiprocess evidence establishes contention and uniqueness on
the tested filesystem only.  POC D must establish actual cross-runner
locking, visibility and recovery before consequential shared-storage
use.  Prior individual record loss remains undetectable without
independent membership evidence.  Ordinary readers and future operations
must follow applicable coordination policies.

## Compatibility and Migration

No persistent registry schema, plugin contract, CLI or deployment
configuration changes.  The reader's additional observed byte lengths
are local snapshot metadata, not a membership manifest.  Existing record
formats are read without rewriting unrelated records.  Future audited
workflows must preserve UUIDs, current and retired reservations and
review any schema evolution explicitly.

## Verification and Follow-Ups

- Verify local concurrent duplicate-source and name attempts, stale updates,
  immutable fields, lock failure, pre-replacement failure, indeterminate
  readback, reader limits and missing expected state.
- Task #129 establishes audited lifecycle transitions.
- Task #131 establishes historical reservation queries; #132 establishes
  explicitly authorized source binding migration.
- Task #128 establishes coordinated destination occupancy and allocation;
  #136 owns recoverable registration and project configuration creation.
- Establish separately reviewed initial provisioning and recovery, and
  verify shared-storage behavior under POC D.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
