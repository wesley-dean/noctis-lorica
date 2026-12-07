# Operator-controlled registry restoration

Task #217 implements the bounded restoration drill required by
[ADR-021](adr/ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
and [ADR-105](adr/ADR-105-establish-read-only-registry-and-backup-validation.md).
Noctis does not provide backup transport, automatic restore or destructive
in-place repair. The operator owns snapshot custody, authenticity, storage
provisioning, recovery approval and exclusive maintenance.

## Establish a recoverable snapshot

Stop and exclude every scheduled and manual writer, consumer, reader and
retention operation. Independently establish quiescence, including any
former scanner containers and unresolved remote operations. Hold the
operator maintenance exclusion throughout capture or restore; the
registry lock alone does not exclude other phase work. Never remove a
lock file to break ownership.

While the selected deployment is stable, capture the entire persistent
root using a reviewed operator-managed snapshot or backup tool. Preserve
the original storage and registry marker bytes, all registry records
(including tombstones and historical bindings), configuration, runs,
checkpoints, original manifests and complete retained reports. Protect
separately stored operator configuration, selected installation identities
and credential references; do not put secret values into a backup manifest
or repository. Preserve trusted permissions, ACLs, ownership, and backup
encryption and custody. Keep an independently protected snapshot record
outside the candidate, with the exact deployment/storage/registry IDs,
complete project UUID membership, file membership and cryptographic
digests, original run header digests and expected checkpoints and evidence.
Record the snapshot time and reviewed compatible software revision.

## Inspect before adoption

Restore the selected snapshot with the approved backup tool into a new,
protected staging root disconnected from all active runners. Do not
extract untrusted archives or overwrite the existing root. Confirm the
staged path and its permissions, filesystem and original identities;
do not regenerate either marker. Compare the complete staged file
inventory and bytes to the independently retained snapshot manifest.
Missing, unexpected or changed entries require investigation, including
configuration, checkpoints and evidence even if the registry passes.

For the registry itself, use the real read-only validation command:

~~~sh
noctis projects validate --backup-root "$STAGING_ROOT" \
    --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
    --registry-id "$REGISTRY_ID" \
    --expected-project-id "$PROJECT_ONE" \
    --expected-project-id "$PROJECT_TWO" --format json
~~~

Supply every UUID from the independently retained snapshot membership,
including deleted and archived projects; the two inputs are illustrative.
Only for independently confirmed empty membership use --expect-empty.
Expected identities and membership must not be derived from the candidate.
A nonzero status blocks adoption. Even success verifies only structural
integrity and membership, not all historical bytes or snapshot freshness.
Inspect selected original names and bindings, including historical
reservations and tombstones, under the same stable read conditions.

Original run headers also bind to the original absolute storage root.
Read-only staging validation at a different path does not make original
runs executable there. Compare original header and checkpoint bytes and
digests without rewriting them; the actual run and checkpoint stores
reject a header whose recorded storage root differs. Preserve this
boundary. Recovery into a different operational root is not a supported
migration of original runs.

## Adopt only under separate operator authority

Keep the old root and backup intact. Before any cutover, independently
reconcile the selected snapshot with the latest known registry, remote
native associations, run/checkpoint histories, original evidence and
outstanding intents. A stale but valid snapshot can resurrect work or
lose evidence of a remote mutation; do not retry on that basis. Stop on
missing evidence or indeterminate effect. Restore the original trusted
absolute storage path through a separately reviewed maintenance change
using the operator's filesystem and mount procedures. Verify that no
other root with cloned identities is active. Do not rewrite run headers
or use first-use initialization to repair established state.

Revalidate identity, full snapshot membership, expected original
digests, registry and phase-specific preflight after cutover. Validate
current configuration, installed plugins, credential scopes, independent
authority and current recovery requirements before enabling any phase.
Keep automatic invocation disabled until independently authorized.
If validation fails, retain both roots, stop all operations and reconcile
under maintenance; returning to the former root requires separate
review of any intervening writes or remote effects. No automatic rollback
or remote deletion is authorized.

## Deterministic regression boundary

The isolated local fixture in
[test_registry_cli.py](../tests/unit/test_registry_cli.py)
copies protected synthetic storage into separate backup and restoration
roots. It checks exact UUID membership, current and retired source,
consumer and name reservations, tombstones, original header and
checkpoint bytes, and an independently retained fixture digest inventory.
The fixture deliberately uses a synthetic retained evidence file, not an
actual scanner generation. It demonstrates that missing checkpoint and
evidence files are not detected by registry-only validation, and that
original-run access from a different root fails closed. Missing members,
corrupt records and mismatched storage identity are rejected. No live
root is modified. This is a local deterministic restore drill, not
qualification of the operator's backup product, shared storage, actual
scanner evidence, production cutover or remote recovery.
