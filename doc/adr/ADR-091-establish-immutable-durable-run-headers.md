# ADR-091: Establish Immutable Durable Run Headers

Date: 2026-12-04

## Status

Accepted

## Context

Task #184 establishes original run identity and resolved inputs before
checkpoint storage (#185), recovery, or destination ordering. ADR-022
requires durable original inputs and independent phase recovery. ADR-054
and ADR-050 already define exact configuration and plugin snapshot
representations. ADR-090 establishes canonical run UUIDs for generations.
ADR-055, ADR-056 and ADR-066 govern protected storage and coordination.

Discovery produces the resolved inventory after the run starts; requiring
its digest before discovery would introduce a dependency cycle. Recovery
must still identify the exact original inventory, never current latest
output. A run header alone cannot authorize work.

## Decision Drivers

- Preserve original configuration and plugin bytes without re-resolution.
- Reserve a unique durable run identity without overwriting prior state.
- Make interruption and identity conflicts explicit.
- Support future inventory and checkpoints without a multi-record transaction.
- Maintain credential separation and honest storage verification boundaries.

## Decision

Use UUIDv4 candidates for new runs, canonical non-nil UUID representation
consistent with ADR-090. The caller allocates a candidate before capturing
the original ADR-050 plugin identity for that run. Allocation in memory is
not durable uniqueness; the filesystem store reserves it exclusively.
Neither UUID nor creation time is an ordering token. Preserve a fixed
six-fractional-digit UTC creation timestamp as provenance only.

The version-one header is one canonical JSON record with exact fields:
schema_version, deployment_id, storage_id, run_id, created_at, phases,
inventory, configuration and plugins. The deployment and storage UUID
must match independent storage observations, and the original resolved
storage.root must equal the selected local root. Original intent is the
nonempty ordered subset of discovery, scan, consume in that order.
Do not infer intent from existing files or silently change it on resume.

Retain the exact deployment-level ADR-054 configuration snapshot and
ADR-050 plugin identity as nested JSON objects, each wrapped with the
SHA-256 of its original canonical bytes. Both snapshots share the
same canonical serialization, so extracting and encoding either nested
object reproduces its original bytes. Check their hashes, strict closed
shapes, deployment/run identities and exact configured instance bindings
(including disabled declarations, in sorted instance ID order). Revalidate
the original configuration with the trusted integration validator, without
consulting current environment overrides. Validate stored plugin provenance,
not current installation contents; the existing ADR-050 resume verification
remains mandatory. Do not substitute new plugin capture for original bytes.
Project-specific effective settings, inventory construction and authorization
are later operation-specific responsibilities.

Inventory reference contains run_id and sha256. A run beginning with
discovery declares its own run UUID and a null digest, meaning not yet
published, not an empty or verified inventory. The original header remains
unchanged when discovery subsequently publishes the inventory. Later
inventory publication must establish immutable digest and association
under applicable coordination before a downstream phase may use it.
A new run without discovery requires an explicit inventory run UUID and
exact non-null digest; it cannot infer latest inventory. Actual inventory
lookup, provenance verification, source resolution and replay selection
are outside this task. This representation does not grant cross-run or
cross-deployment authority.

Require strict bounded UTF-8 decoding, duplicate-member rejection and
exact sorted-key compact ASCII-escaped canonical bytes without newline.
Reject noncanonical stored bytes rather than rewrite them. Header limit
is 16 MiB, inclusive. The existing disclosure guard applies to the
whole decoded header and already-known credentials; no provider or
ambient environment lookup is performed. Store administrative metadata
as protected provenance; unknown or transformed secrets cannot be
reliably detected. The full header digest may be retained independently
to detect changes; internal snapshot hashes cannot detect replacement
of both data and checksums.

Use the existing storage and lock directories, and require the operator
to provision runs under the independently verified storage root. Store
header.json in runs/<run-uuid>/, beside the reserved inventory and phase
directories. Serialize creation and header reads under the ADR-066
run-allocation lock; do not hold it across remote work. Verify the root,
marker, device and protected parent via existing descriptor-relative
checks. Reject any existing run directory or other entry at the UUID,
even if its header is identical or absent. Reserve a new directory by
exclusive mkdir (requested 0770 subject to umask and inherited group
policy), fsync its parent, and verify the reserved directory and absent
header. Use ADR-056 publication only to create the missing header in
this newly reserved directory while still holding the lock. Never call
it to replace an existing header. All participating writers must honor
this lock and trusted layout; ADR-056 is not a no-clobber primitive by
itself. Read back exact bytes and recheck directory identity before
reporting success after normal lock release. Header mode defaults to
0600; explicitly allow 0640 or 0660 for trusted group access.

A failure before reservation is a rejected creation; an existing entry
is a collision. Once mkdir is attempted, any later ordinary failure
including lock release or publication failure leaves an indeterminate
reservation that requires explicit reconciliation under coordination.
Do not remove, reuse or repair reserved IDs automatically. A missing
header in a reserved directory fails load; absence cannot imply a new
or successful run. Preserve any staging for reviewed recovery under
ADR-056. An operator can inspect a specific UUID and compare independently
retained digest; no automatic completion, rollback or retry is established.

Load only an explicit UUID, through bounded protected single-link regular
file reads and no-follow directory traversal. Compare read metadata and
reopened parent identity and validate header scope and canonical bytes.
An optional independently expected header digest must match. No latest
lookup or mutable header API is introduced. Reader and writer use the
same allocation lock, not a registry or stream lock. This does not
authorize work, allocate checkpoints or establish distributed fencing.

## Considered Alternatives

- Allocate using timestamps or source SHA: rejected because concurrent
  runners and unchanged revisions require independent identities.
- Store configuration, plugin identity and header as independent mutable
  files: rejected because interruption can expose inconsistent snapshots.
- Require inventory digest before allocating a discovery run: rejected
  because discovery produces that inventory after original intent exists.
- Reuse existing run IDs when inputs match: rejected because interrupted
  creation and resume require distinct explicit semantics.
- Assume atomic replacement or local flock proves cross-runner safety:
  rejected because the deployed shared filesystem remains unverified.

## Consequences

The original inputs can be recovered by specific run UUID and compared
without reading current settings or credentials. Incomplete reservation
is visible as a failed load and never silently overwritten. The initial
header size bound can reject large inputs; report failure rather than
truncate provenance. Independent group permissions and stable filesystem
layout remain prerequisites. Local concurrent tests exercise actual lock
descriptors, not cross-host NFS locking or crash durability.

## Compatibility and Migration

The existing reserved runs layout gains header.json. Original snapshot
formats and generation manifest remain unchanged. No new dependency,
deployment JSON field or existing state migration is required. The
reserved configuration.json path is not separately written by this
task: the header embeds its original canonical snapshot to avoid partial
multi-record publication.

## Open Questions and Follow-Ups

- #185 defines durable checkpoint state, attempts and mutation semantics.
- #186 verifies current authorization, lifecycle and resume prerequisites.
- Inventory publication must bind resolved bytes to the declared run and
  independently verified digest. #183 defines durable stream ordering.
- POC D remains necessary before consequential shared-storage operation.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-050](ADR-050-establish-run-scoped-plugin-content-identity.md)
- [ADR-054](ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
