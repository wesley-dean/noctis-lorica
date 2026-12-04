# ADR-055: Establish Persistent Root Identity and Local Preflight

Date: 2026-12-03

## Status

Accepted

## Context

ADR-018 delegates storage provisioning to the operator and requires
expected root identity and filesystem behavior checks. ADR-021 prohibits
silent replacement of missing registry state; ADR-031 establishes
deployment isolation. The first persistent storage adapter must detect
an absent or wrong root before any temporary write. Task #113 establishes
the local check and layout contract, not storage initialization,
distributed coordination or evidence publication.

## Decision Drivers

- Detect a missing mount or accidentally selected storage root before writes.
- Keep transport and provisioning outside the application.
- Verify local permissions and same-filesystem operations without altering
  existing durable state.
- Support local and operator-managed shared filesystems without inferring
  cross-runner correctness from a local probe.
- Preserve deployment isolation, fixed diagnostics and explicit identity.

## Decision

### Independent root identity

The application receives the validated absolute persistent root and
deployment ID, and a separate operator-assigned canonical lower-case,
hyphenated, non-nil storage UUID. The expected UUID must come from
independent trusted configuration, never from the candidate filesystem.
The initial preflight function requires it explicitly. The deployment
schema is unchanged; phase-aware configuration/CLI composition belongs
to #118. Use a distinct identity for each independent storage root.

The operator provisions the existing root and a regular, single-link file
named .noctis-storage-identity directly within it. Its exact ASCII bytes
are three newline-terminated lines: noctis-storage-v1, the deployment
identifier, and the storage UUID. The marker must be readable and not
group- or world-writable. It must be on the observed root device.
Noctis never creates, replaces, repairs, or learns its expected identity
from this marker. Do not place the same marker in an underlying mountpoint
or an unrelated volume. The marker is administrative identity metadata,
not a credential, cryptographic proof or evidence of a particular
mount protocol. A cloned or forged marker can defeat it.

### Local validation and probe

Use Linux directory-relative filesystem operations. Reject relative,
root-only, ambiguous or malformed paths and symlink components, including
ancestors. Open each directory component without following links.
Require a root that is not world-writable. Operators must protect all
ancestors, root and marker against untrusted writers; permission bit
checks are defense in depth rather than a complete ACL or ownership
audit. Shared trusted group write access to the root is supported.
Check the bounded marker against independently expected bytes before any
probe writes. Use nonblocking no-follow marker open and descriptor
metadata to reject unsafe types.

Create an exclusive randomly named private .noctis-probe-* directory
under the verified root. Check its observed device, write a small exclusive
regular file, flush and fsync it, rename within the private directory,
and read back exact bytes. Create and rename an empty staging directory
within the same private directory. Flush the probe directory, remove
known probe entries and directory, and flush the root directory.
Treat write, read, rename, flush, cleanup or identity failures as
preflight failures. Never overwrite any durable record, recursively
remove unknown content, or delete other invocations' probes.
A killed process, ambiguous filesystem error or cleanup failure can
leave a probe; report failure and require operator reconciliation.

Reopen the configured path after the probe and compare local device/inode
and marker against the original expected identity. Return a local
observation with root, deployment ID, storage UUID, device and inode;
omit these fields from automatic diagnostic representation. The
observation is not a lock or capability and does not guarantee the mount
will remain available. Subsequent durable operations must revalidate
their own storage boundary. No automatic root creation, registry
initialization, local fallback or transport operation is permitted.

### Layout

Reserve root-relative config, registry, reports and runs areas.
Operator-owned settings and generated editable project files belong
under config; application-owned registry records belong under registry.
Use project UUIDs, run IDs and distinct generation UUIDs for persistent
records and immutable evidence. Generation manifests sit outside the
verbatim scanner report tree. Final record schemas, initialization,
allocation, locking, publication and retention remain separately governed
tasks. No directories beyond the disposable probe are created here.

## Considered Alternatives

- Path existence or filesystem type checks alone cannot distinguish
  correct storage from an empty underlying mountpoint or another volume.
- Device/inode or NFS-specific mount details alone are not portable
  durable identities across runners.
- Learning or creating a missing marker during preflight would silently
  bless an incorrect root.
- Probing by overwriting real registry or report records would risk
  destroying durable state.
- Automatic mounting, syncing or provisioning violates ADR-018.

## Consequences

The initial adapter can detect wrong/missing marker, unsuitable path,
local operation failures and some identity changes during preflight.
The small probe tests only local behavior at the observation time;
it does not measure adequate production capacity, authenticate storage,
prove atomic visibility to another runner, establish distributed
coordination, or establish crash durability. Filesystem calls can block
on unhealthy remote storage; operational timeout and mount configuration
remain deployment responsibilities. Directory fsync is required by this
initial local probe; deployments that do not support it fail closed
until separately reviewed. The intended shared filesystem must be
verified in a controlled cross-runner proof of concept (POC D).

## Compatibility and Migration

This introduces an explicit initial marker and preflight contract without
changing deployment JSON version 1 or automatically initializing storage.
Operators must provision the marker independently before use. A restored
or migrated root must retain or explicitly reconcile its expected
identity, protect prior records, and be verified under ADR-021.

## Follow-up

Task #114 owns safe atomic record publication. Task #118 owns phase-aware
preflight composition. Feature 4 owns explicit registry initialization
and integrity validation. Shared-storage semantics and recovery must be
demonstrated with authorized deployment evidence before claiming readiness.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
