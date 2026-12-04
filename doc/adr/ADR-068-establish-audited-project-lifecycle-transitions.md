# ADR-068: Establish Audited Project Lifecycle Transitions

Date: 2026-12-03

## Status

Accepted

## Context

ADR-013 separates operator-controlled lifecycle from source observations;
ADR-016 requires indefinite preservation of lifecycle history, identity
reservations and logical tombstones.  ADR-067 establishes a coordinated
single-record writer that prohibits ordinary updates to lifecycle.
Task #129 needs a narrow, explicitly authorized transition interface
and durable audit history, without introducing a multi-file transaction,
remote deletion or a CLI authorization bypass.

The version-one project record has a lifecycle field but no durable
transition history.  A separate audit file would require recoverable
coordination between two publications.  Keeping the event in the same
record as the state change preserves their correspondence through the
existing publication primitive.

## Decision Drivers

- Require explicit, currently authorized administrative requests.
- Retain project identity and historical reservations across transitions.
- Store state and corresponding audit evidence in one publication.
- Distinguish internal lifecycle from observed upstream archival.
- Preserve existing records and reject unsupported or inconsistent history.
- Avoid claiming remote rollback, distributed durability or tamper evidence.

## Decision

### Lifecycle policy

Use the following transition table.  The action is explicit and scoped to
the selected deployment and project UUID.

| Current state | archive | restore | delete |
| --- | --- | --- | --- |
| active | archived | reject | deleted |
| archived | unchanged | active | deleted |
| deleted | reject | reject | unchanged |

Authorize all requests, including no-ops.  Repeated archive of an archived
project and repeated delete of a deleted project return the existing value
without appending fictitious events.  Restore is only valid from archived;
deleted is terminal under ordinary administration.  No implicit restore,
physical removal, source operation, destination deletion, or change to
source availability or upstream archival occurs.

### Request and authorization

Expose LifecycleCommand and a dedicated transition method on the
RegistryMutation port.  A request contains the validated deployment ID,
canonical project UUID, explicit action, actor and nonempty reason.
Actor and reason are bounded opaque nonsecret text under ADR-060
(1–1,024 characters each).  They are supplied by a trusted composition
boundary; they are not credentials or proof of identity.

Require the full expected previous record.  Under the ADR-066 registry
lock, compare it with the current selected record, check both target
identities, and invoke a required trusted LifecycleAuthorizer collaborator
with the current record and command.  Only an exact Boolean True permits
the operation.  An exception or other result fails closed with fixed
diagnostics.  There is no default allow, permission derived from the
actor string, or unscoped Boolean shortcut.

The collaborator is a policy boundary, not a sandbox.  It must be wired
to an independently trusted current authorization decision, must not
perform mutation or reenter registry coordination, and must not disclose
credentials.  This task supplies the interface and tests with synthetic
policy collaborators.  Real administrative identity/authorization and
deletion confirmation are the responsibility of the later CLI
composition in #135; operational eligibility remains #130.

### Durable audit representation

Extend the closed project record with schema_version 2 and one required
lifecycle_history array.  All existing fields and meanings remain.
Each immutable event has exactly action, previous, current, actor,
reason and timestamp fields.  Require an actual valid state change
from the transition table.  Generate the timestamp from the local UTC
clock after authorization, using the canonical YYYY-MM-DDTHH:MM:SS.ffffffZ
form.  The reader checks both syntax and calendar validity.

A version-two history must be nonempty, contiguous (each previous state
matches the preceding current state), and end at the record's lifecycle.
Array order is authoritative; timestamps describe observations of the
wall clock and need not increase when it is adjusted.  Do not infer
historical completeness, authenticated actor identity or tamper evidence
from the record structure.

Retain version-one records unchanged and readable.  Their in-memory
history is empty; a persisted version-one record must not include the
new field.  New registrations still use version one until their first
audited state change.  A real transition upgrades only the affected
record to version two, appending the event to any existing history.
The initial previous state can be active or archived, reflecting the
observed legacy state without inventing earlier events.  A legacy
deleted record remains a tombstone.  Version-two history cannot be
cleared, reordered or rewritten through the ordinary update operation.

### Publication and inspection boundary

Use the existing single-attempt transaction scope, prospective full
inventory checks, guarded serialization, atomic project record publication
and readback under coordination.  Serialize state and audit event together;
no separate audit file or second write is required.  Pre-publication
rejection preserves prior bytes; indeterminate publication, readback or
release requires reconciliation rather than blind retry.  Reject excess
record or inventory size rather than truncate history.

The read adapter accepts only the exact integer version tokens 1 and 2
and validates each version's closed shape.  Unknown versions and invalid
event fields, chain or final state fail closed.  Ordinary updates preserve
the schema version and all existing audit entries.  Structural disclosure
checks reject recognized credential-shaped audit metadata before publishing;
they cannot identify every arbitrary secret.  Protect the record and
backups accordingly.

The existing read-only CLI projection remains unchanged in this task.
The lifecycle CLI task #135 must expose guarded audit history.  No
remote services, CLI transition commands, or in-flight work cancellation
are implemented here.

## Considered Alternatives

- Updating lifecycle via a generic record replacement would bypass
  transition rules, authorization and audit construction.
- Publishing a separate event file would create a multi-file failure
  window between state and history.
- Adding optional fields to version one would weaken its established
  closed schema; explicit version two makes compatibility visible.
- Inventing audit events for legacy records would misrepresent history.
- Restoring a deleted project as an ordinary transition would contradict
  ADR-016's tombstone policy.
- Treating upstream archival or a failed discovery as a lifecycle command
  would give external observations administrative authority.

## Consequences

The state change and its event share one atomic record publication.
Audit history grows indefinitely within the existing resource limits;
if those limits are reached, require a reviewed storage evolution rather
than dropping history.  Local clock accuracy, trusted actor provenance,
actual authorization and storage protection remain external preconditions.
Local testing is not evidence of shared-storage locking, crash durability
or protection against malicious file modification.

## Compatibility and Migration

Version-one and version-two records may coexist.  Older readers that
understand only version one will reject version two, so quiesce older
participants and upgrade all readers/writers before enabling audited
transitions.  Do not downgrade by deleting events.  No bulk rewrite or
migration is needed for version-one records.  Backups and recovery must
preserve both versions, all identities, reservations and audit history.

## Verification and Follow-Ups

- Verify every allowed transition, terminal tombstones, no-op repetition,
  stale or mismatched requests, authorization denial and failure, malformed
  history, protected fields, disclosure rejection and publication failures.
- Task #130 establishes current lifecycle and authorization eligibility
  checks before consequential operational actions.
- Task #135 composes explicit CLI administrative authorization,
  confirmation and guarded audit inspection.
- Actual shared-storage coordination and recovery remain POC D work.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
