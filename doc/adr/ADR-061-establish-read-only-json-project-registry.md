# ADR-061: Establish Read-Only JSON Project Registry

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012, ADR-013 and ADR-016 establish permanent identity, lifecycle and
reservation invariants.  ADR-018 and ADR-021 require explicit initialization,
protected persistent storage and failure on missing or corrupt state.
ADR-055 establishes independent storage identity; ADR-056 establishes
single-record publication under applicable external coordination.
ADR-060 defines the decoded domain representation.  Task #122 introduces
its first read-only persistent adapter; coordinated mutations and
initialization remain separate.

Absence is ambiguous without a trusted expectation.  A lost registry or
wrong mounted filesystem must not be treated as an empty new deployment.
Similarly, a file that parses successfully may still claim the wrong
project identity or conflict with another record.

## Decision Drivers

- Distinguish intentional first initialization from missing existing state.
- Reuse the application-owned UUID record model and storage identity checks.
- Validate all observed records and reservations before exposing any result.
- Bound resource consumption and avoid following links or reading special files.
- Preserve read-only inspection even if current configuration no longer
  references a previously configured installation.

## Decision

### Independent registry expectation

The read port accepts a trusted prior StorageIdentity under ADR-055 and
an explicitly supplied registry UUID, independent of the filesystem.
The UUID uses the same canonical non-nil representation as project UUIDs.
It identifies the expected registry, not a project or storage root.
The trusted composition layer must preserve the expectation outside the
candidate filesystem.  No deployment schema or CLI change is introduced
here; later initialization and composition must supply and persist it.

A registry ID of None explicitly declares that the deployment has never
initialized its registry.  Only verified storage with no registry entry
can yield RegistryUninitializedError.  An existing entry in that mode
is inconsistent and fails.  When a UUID is expected, any missing registry,
identity marker or projects directory is an error.  Neither state permits
this adapter to create, repair or replace anything.

Store registry/identity as exact version-one ASCII marker bytes with four
newline-terminated lines: noctis-registry-v1, deployment ID, storage UUID
and registry UUID.  Compare against independently constructed bytes.
This marker is not a credential, a signature or a project inventory.
It cannot detect deliberate cloning or individual record loss prior to
the read.  Recovery must use protected backups and independent evidence;
do not infer that every historical record survived merely because this
marker and the remaining records validate.

### Read boundary

Use the reserved registry/projects/<project-uuid>.json layout in ADR-055.
Require the root, registry and projects directories to be opened with
descriptor-relative no-follow operations, match the locally observed
device and root inode, and not be world-writable.  Require each marker
and project file to be a single-link regular file on that device without
other-user permissions or special mode bits.  Open nonblocking to avoid
FIFO waits.  Protect the root, ancestors and registry against untrusted
writers; trusted group permissions remain an operator responsibility.

Enumerate at most 10,000 project entries, including tombstones.  Require
canonical lower-case non-nil UUID filenames with the literal .json suffix.
Unexpected entries, including orphan publication staging in the projects
directory, fail rather than being silently ignored or removed.
Other registry-root metadata is not enumerated as project records.
Limit a record to 16 MiB, consistent with ADR-056, and a complete observed
inventory to 64 MiB of project JSON bytes.  These are initial explicit
implementation limits, not measured capacity or retention limits.
Never truncate the inventory or discard old reservations to meet them.

Decode strict UTF-8 JSON with duplicate-member rejection at every object,
and reject all numeric tokens except the integer 1 required by the
version-one schema.  Reject malformed, truncated, unknown-version and
schema-invalid documents with fixed diagnostics.  Require the decoded
project UUID to equal its filename and its deployment to equal the
independent storage observation.  Apply ADR-060 record and complete-
snapshot uniqueness checks across current and retired reservations,
including deleted records.

Recheck root identity, directory and file metadata after reading; reject
detected local changes rather than returning a partial or mixed result.
The caller must establish applicable reader/writer coordination and
stable trusted layout.  Local metadata checks do not prove distributed
snapshot isolation, detect every possible race, or validate same-device
bind mounts.  No file data or directory entries are written by the reader;
filesystem-managed access-time metadata may change.

### Application read interface

Expose RegistryReader.read() returning an immutable RegistrySnapshot
with records in canonical UUID order, UUID lookup and current source
binding lookup.  All three lifecycle states are included.  Historical
reservation queries are a later task; the reader still validates their
global uniqueness now.  Missing lookup results describe the observed
snapshot only; they confer no authority to register or reclaim identities.

Refine ADR-060's read-boundary description: persistent identities remain
inspectable when a referenced installation is disabled or removed.
Current configured-instance references and authorization must be validated
at the operational use-case boundary, not by discarding or hiding durable
registry records.  This adapter neither grants access nor proves that a
record is eligible for processing.

## Considered Alternatives

- Inferring new state from a missing directory would make storage failure
  indistinguishable from first use.
- Reusing the storage UUID alone would not independently identify the
  expected registry within that storage root.
- Returning a partial inventory or resolving one file without checking
  all records could conceal duplicate reservations and corrupt state.
- A separate authoritative project membership inventory could help
  detect prior loss of individual records.  Introducing one now would
  require a coordinated, recoverable multi-record update protocol not
  provided by ADR-056.  This reader does not claim that property.
- Generic recursive searches would risk unexpected files, link traversal
  and unbounded enumeration.

## Consequences

### Positive and expected outcome

Application consumers can inspect validated registry state without
filesystem mutation.  Explicit expectations and fixed errors separate
missing initialized state from intentional first use.

### Costs and risks

Full-inventory validation costs time and memory proportional to bounded
observed records.  The limits may need reviewed revision for larger
deployments; reservations cannot be reclaimed as a workaround.  Stable
configuration, coordination, backups and recovery remain required.
A correctly marked registry containing a missing individual project
file is not independently detectable without membership evidence.

## Compatibility and Migration

No production registry or initializer exists.  This decision adds the
version-one identity marker and read contract without changing the
version-one project record schema.  Future initialization and mutation
must preserve the independent registry expectation and existing identity,
and must not interpret absence as permission to initialize.  Recovery,
migration and shared-storage behavior require separately verified policy.

## Open Questions and Follow-Ups

- Task #123 establishes coordinated mutation and explicit initialization
  semantics, subject to its coordination prerequisite.
- Task #119 composes registry preflight with the independent expected
  registry context; it remains gated by additional connectivity tasks.
- Task #133 exposes registry inspection commands.
- Evaluate membership-loss detection and backup/recovery verification
  before production deployment; do not claim that marker validation
  establishes full historical completeness.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
