# ADR-126: Establish Recoverable Project Registration and Settings Initialization

Date: 2026-12-04

## Status

Accepted

## Context

Task #136 composes ADR-015 automatic registration, ADR-052 minimal
inherited settings, ADR-067 coordinated single-record mutation, ADR-065
UUID-keyed settings and ADR-124 destination-aware name allocation.
ADR-056 expressly prohibits using mutable record replacement for
operator configuration. A crash between identity reservation and
settings creation must not cause duplicate UUIDs, lost reservations,
fabricated inherited settings, or overwritten operator edits.

## Decision Drivers

- Publish the durable obligation together with the allocated identity.
- Never overwrite operator settings, including competing creation.
- Deny consequential work until a managed registration is complete.
- Recover distinguishable partial states using independent current evidence.
- Preserve legacy records, lifecycle, prior audits and historical identity.

## Decision

Expose a single-source register_project use case with independently
selected initialized storage and registry IDs, admitted source
observation, complete current bootstrap claims, existing ADR-124
destination occupancy and allocation authority, current validated
deployment settings and separate initialization authority. The trusted
caller owns provenance, current source policy, complete destination
scope, actual naming visibility and collation, independent absence of
lost prior identity, and a whole-operation deadline. Authorization
callbacks consume bounded local evidence under coordination; they do
not acquire nested locks or issue remote calls.

Hold the deployment-wide name-allocation lock through both reservation
and settings completion. Reuse ADR-124's exact first-free selection,
historical reservations and independent remote observations outside the
registry lock. Extend its internal candidate publication collaborator
to invoke a dedicated pending registration operation. The existing
low-level legacy reservation remains available for governed callers
and fixtures, not an operational initialization shortcut. A new UUID
is generated only in the coordinated mutation. Before publishing, check
the complete registry for that UUID, protected config/projects parents,
absence of both exact settings and private stage, and independent current
first-use authority for the proposed identity. An existing orphan file
at the proposed UUID is not evidence of ownership. Publish the UUID,
allocated name, source, empty associations and pending state in a single
verified registry record. No separate mutable pending index is needed.

Use version-five records with initialization_state pending or complete.
Retain lifecycle, source migration and name reconciliation arrays;
they may be empty where no corresponding events occurred. Continue
to read versions one through four without inventing an initialization
history or upgrading legacy records. The existing strict JSON numeric
decoder accepts only exact supported version tokens one through five.
Pending records cannot contain consumer bindings or historical
source/name/consumer reservations. Lifecycle administration remains
explicit; pending state cannot itself reactivate a tombstone. Deny
source binding migration and name reconciliation while pending.
Ordinary updates cannot change initialization state. Current ADR-074
work eligibility denies an active pending project before invoking
configuration, source or operation collaborators. Later source,
name and lifecycle transitions preserve a completed v5 state.

After reservation, enter a fresh registry transaction and verify the
exact expected record. Retain inactive current owners unchanged,
without settings reads or creation. For an active legacy or complete
owner, read and validate the existing UUID-keyed settings; absence,
malformation, unsafe layout or ambiguous stage is an error, not
permission to recreate. Independent current authority is still
required. Do not change the settings, registry name or source metadata.

For a pending active owner, observe the protected UUID-keyed settings
and fixed private stage under coordination, requiring existing
operator-provisioned config/projects directories. Reject unsafe,
malformed, mismatched, ambiguous or changed observations. New
pending records require observed absence and separate create authority.
A previously pending record requires explicit current recovery authority
for the observed present or missing state. This must independently
establish former-writer quiescence and initialization provenance;
missing settings alone cannot establish they were never published or
subsequently lost. No generic default allow or automatic retry after
uncertainty is introduced. A valid existing file with proven provenance
is preserved byte-for-byte, including operator edits.

For authorized absent settings, generate only schema_version 1,
deployment_id, project_id and empty overrides. Validate against current
deployment and UUID. Create the exact project-specific private stage
exclusively in config/projects, initially mode 0600, write and flush
the complete bytes, set the selected 0600/0640/0660 mode and fsync.
Recheck storage and parent identity, stage and absent target, and
publish with the existing Linux renameat2 RENAME_NOREPLACE primitive;
no weaker replacement fallback. Flush the parent and verify published
identity and contents. No operator file is ever replaced or truncated.
A stage left by a failed or interrupted attempt remains evidence; do
not delete it, infer former owner death or automatically resume around
it. A racing target remains unchanged and any stage requires separately
authorized reconciliation. Existing parent directories and trusted
stable layout/ACLs are operator prerequisites.

Re-read the exact valid settings under current deployment, then invoke
the dedicated coordinated completion mutation only after independent
current authority. Publish initialization_state complete without
changing any other field. A settings or completion failure can leave
the pending record with absent or present settings; a later expressly
authorized recovery uses the same durable UUID and name. If a prior
publication or lock release is indeterminate, inspect and independently
reconcile the actual durable record and any stage before reentry.
A complete record with missing settings, a file without its registry
identity, or an unsafe/corrupt stage is not automatic recovery.
No rollback, destructive cleanup, bulk registry/config transaction,
provider mutation or remote retry occurs. Successful return requires
normal release of all coordination.

## Considered Alternatives

- Registry first without durable pending state: rejected because
  missing settings on an established owner cannot distinguish incomplete
  onboarding from lost operator configuration.
- Separate journal followed by a registry write: rejected because it
  adds an independent durable identity-reservation consistency problem.
- Config first: rejected because it publishes operator configuration
  without a durable authoritative UUID owner.
- Mutable replacement or direct write into the destination: rejected
  because it can overwrite edits or leave a partially visible document.
- Automatically regenerate missing settings or remove staging:
  rejected because absence and interruption do not prove safe recovery.
- Mark a pending project active for ordinary work: rejected because
  even a valid settings file does not establish completed initialization.

## Consequences

The registry is authoritative for a recoverable initialization
obligation and prevents duplicate allocation after an observed committed
reservation. Protected local creation and independent recovery can
require operator action when prior effects cannot be established.
The deployment-wide allocation lock trades concurrency for a bounded,
inspectable initial protocol. Neither local observation nor lock
ownership establishes distributed fencing or actual NAS durability.
The application does not detect all possible prior individual record
loss; independent registry history remains a prerequisite.

## Compatibility and Migration

Read legacy v1-v4 records unchanged. Only a newly managed registration
uses v5; do not bulk upgrade or infer prior completion. Existing readers
that reject v5 must be replaced before deployment. The editable settings
schema remains v1; no new CLI, plugin contract, remote integration or
configuration migration is introduced. Existing completed records and
all current/historical reservations retain their semantics.

## Verification and Follow-Ups

- Exercise interruption before and after settings publication, exclusive
  create race, pending eligibility denial, prior edits, revoked authority,
  missing established settings, unsafe/corrupt evidence, retained inactive
  owner and exact UUID collision in local fixtures.
- Integrate discovery inventory and metadata reconciliation under #148.
  The zero-touch scenario #137 remains separate.
- Qualify shared-storage locking, no-replace publication, flush behavior,
  former-writer quiescence and recovery under POC D. Actual provider
  visibility and operational integration remain separate.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-015](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-065](ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-104](ADR-104-establish-explicit-first-use-registry-initialization.md)
- [ADR-117](ADR-117-establish-exclusive-atomic-generation-publication.md)
- [ADR-124](ADR-124-establish-coordinated-project-name-allocation.md)
- [ADR-125](ADR-125-establish-explicit-audited-project-name-reconciliation.md)
