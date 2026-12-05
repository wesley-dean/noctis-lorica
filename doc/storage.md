# Operator-managed persistent storage

[ADR-055](adr/ADR-055-establish-persistent-root-identity-and-local-preflight.md) refines ADR-018's storage identity and
local preflight requirements. The persistent root is the explicit
deployment storage.root; the operator provisions and protects it.
Noctis does not provision mounts, create replacement roots, or transfer
persistent data using NFS, SCP or SFTP.

## Expected identity

Choose a distinct storage UUID for each independent storage root and
retain it in trusted operator configuration outside the candidate
filesystem. Provision the marker .noctis-storage-identity in the
intended root only, with the following exact ASCII format (including
the final newline):

```text
noctis-storage-v1
example-deployment
7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51
```

The example UUID is synthetic, not a default. The deployment ID must
match the independently selected deployment. Protect the marker from
group and other writes; it must be a readable, regular single-link
file on the root filesystem. The root must not be world-writable.
Trusted group write access to the root is supported. The operator must
protect the root and all ancestors against untrusted writers. Do not
copy the marker to the underlying local mountpoint or another volume.

## Reserved storage layout

```text
<storage.root>/
    .noctis-storage-identity
    locks/
        <key-digest>.lock
    config/
        settings.json
        megalinter.yml
        repositories.json
        projects/<project-uuid>.json
    registry/
        identity
        projects/<project-uuid>.json
    reports/
        <project-uuid>/<run-id>/<generation-uuid>/
            manifest.json
            megalinter-reports/
    runs/
        <run-id>/
            inventory.json  # reserved, not a mutable latest pointer
            inventory-<attempt-uuid>.json
            header.json
            checkpoint-<key-digest>.json
            discovery/
            scan/
            consumption/<consumer-instance>/
```

The areas and identity hierarchy reserve a stable layout.
[ADR-061](adr/ADR-061-establish-read-only-json-project-registry.md) specifies the registry identity marker and read boundary; explicit
initialization and coordinated mutation are separately governed. [ADR-104](adr/ADR-104-establish-explicit-first-use-registry-initialization.md) adds explicit first-use registry creation; restoration remains separate. Configuration is operator-owned, registry and checkpoints are
application-owned, and evidence generations are immutable. Deployment
settings and native scanner YAML may also be selected from explicit
operator paths outside this illustrative config directory. There is
no required NAS location. The workspace root remains separate.

## Local preflight interface

```python
from noctis_lorica.storage_preflight import preflight_storage

observed = preflight_storage(
    validated_deployment["storage"]["root"],
    deployment_id=validated_deployment["deployment_id"],
    storage_id=independently_configured_storage_uuid,
)
```

The expected UUID is a required independent application input, not
a value read from the marker. [ADR-059](adr/ADR-059-establish-phase-aware-local-preflight.md) composes the local preflight use case.
The standalone preflight command remains #120.

The adapter opens directory components without following symlinks,
verifies the marker before writes, tests local exclusive creation,
flush, same-parent rename of a file and directory, readback and
cleanup in a private disposable directory, and rechecks root and
marker identity. Failures raise a fixed StoragePreflightError.
It creates no registry or report state. A crash or cleanup failure
can leave a .noctis-probe-* directory. Reconcile such directories
only after confirming no invocation owns them; do not indiscriminately
delete them.

## Verification boundary

Passing the local probe does not establish adequate capacity, future
availability, cross-runner visibility, locking, crash durability, ACL
safety, or actual NFS compatibility. Directory fsync is required.
The marker cannot distinguish a cloned or deliberately forged identity.
Controlled shared-storage testing under POC D remains necessary.
Missing or wrong storage must never trigger fallback or automatic
initialization.

## Mutable record publication

[ADR-056](adr/ADR-056-establish-atomic-mutable-filesystem-record-publication.md) defines the bounded local record primitive.

```python
from noctis_lorica.record_publication import publish_record

publish_record(observed, "registry/projects/example.json", validated_record_bytes)
```

Use only while holding the applicable external writer coordination. The
path must be a literal relative name beneath registry or runs, with
existing parents and no hidden, empty or traversal components. Records
must be nonempty bytes of at most 16 MiB. The destination must already
exist unless the caller explicitly permits an absent filename through
allow_missing=True. That option does not provide exclusive creation.
Do not use this helper for operator settings or immutable evidence.
The replacement takes the new file's ownership and chosen mode (0600 by
default, or explicitly 0640 or 0660); provision trusted group ownership
and ACLs separately.

Publication rechecks root and marker identity, stages privately in the
same directory, flushes the file, replaces the destination, flushes the
parent and rechecks identity. RecordPublicationError means replacement
was not attempted. IndeterminatePublicationError means replacement was
attempted but the final durable outcome is uncertain. Reconcile before
retrying. The helper attempts to clean only its own staging filename;
do not sweep orphan staging without coordination.

The primitive does not establish distributed locking, registry integrity,
immutable generation publication, or shared-storage crash durability.
Same-device bind mounts are not detected. Trusted stable filesystem
layout remains a precondition. Controlled cross-runner evidence remains
required for Story 3.3 acceptance.

## Shared coordination

[ADR-066](adr/ADR-066-establish-descriptor-owned-filesystem-coordination.md) defines the application coordination port
and Linux descriptor-owned filesystem adapter.

Provision a protected locks directory under the verified storage root.
For group access, arrange the correct ownership, setgid directory,
umask and ACLs independently. Every participating process must access
the same underlying directory and lock files. Files are empty stable
rendezvous objects, created when needed with requested mode 0660
subject to umask. Never remove or replace them during ordinary
operation or retention.

~~~python
from noctis_lorica.coordination import FilesystemCoordinator, LockKey

coordinator = FilesystemCoordinator(observed_storage)

with coordinator.acquire(LockKey("registry"), timeout_seconds=30):
    # Read and validate current state, perform authorized mutation,
    # and complete applicable publication while holding the lock.
    pass
~~~

The other initial keys are run-allocation and destination-stream.
The latter takes a tuple of consumer instance, project UUID, scanner
instance and opaque analyzer ID. These scopes do not implicitly lock
each other. Later use cases define the required scope and lock order.

Zero timeout permits one attempt; positive budgets bound observed
contention, not blocked filesystem calls. On the locally tested
filesystem a killed owner releases its descriptor-held lock without
unlinking the file. Reacquire before reconciling interrupted work;
lock recovery does not establish transaction recovery.

Never break a lock by age or PID, and never replace an apparently stale
lock file. Stop affected operations following suspected storage or lock
service failure. Quiesce all former owners, reconcile durable state and
revalidate before resuming. The lock is advisory, not fencing.

Cross-runner semantics on the actual shared filesystem remain
unverified. Complete POC D before enabling consequential operations
on that storage. Local preflight alone is not sufficient.

## Scan generation manifest

[ADR-090](adr/ADR-090-establish-version-one-scan-generation-manifest.md) defines the
[version-one manifest](scan-manifest.md) stored outside the original report
tree. The pure validator checks identity and declared inventory consistency;
actual file verification, collision handling and publication remain separate.

## Durable run headers

[ADR-091](adr/ADR-091-establish-immutable-durable-run-headers.md) reserves runs/<run-uuid>/ under the
run-allocation lock and publishes one immutable [header](run-header.md).
The header embeds the original configuration and plugin snapshots rather
than writing a separate configuration.json. Missing or incomplete headers
fail closed; never reuse reserved run IDs or infer latest state.

## Operation checkpoints

[ADR-092](adr/ADR-092-establish-durable-operation-checkpoint-transitions.md) defines
[checkpoint records](checkpoints.md) in the existing run directory.
Use the run-allocation lock for short compare-and-swap transactions, not
external execution. Missing and ambiguous state require explicit handling.

## Generation and stream order

[ADR-094](adr/ADR-094-establish-durable-generation-and-destination-stream-ordering.md) establishes protected
[order records](stream-order.md) directly under runs, independent of run
retention. Preserve referenced checkpoint history; never reset missing order.

## Verbatim report staging

[ADR-098](adr/ADR-098-establish-descriptor-relative-verbatim-report-staging.md) reserves private
[staging directories](report-staging.md) beside the future generation.
Never treat incomplete staging as published evidence.

[ADR-109](adr/ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
adds a destination-project lock and permanent product-provision intent
records directly in runs/. Preserve these records across run retention,
backup and recovery; their lifetimes are independent of individual runs.
Missing or unresolved intent must not be automatically reset.

[ADR-111](adr/ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md) adds permanent
engagement-provision intent directly in runs/. Preserve it with the
Product intent independently of individual run retention. Missing or
unresolved state must not be reset.

[ADR-117](adr/ADR-117-establish-exclusive-atomic-generation-publication.md) defines [exclusive generation publication](generation-publication.md), report-run coordination and explicit non-destructive abandoned stage quarantine. No-replace directory rename support must be qualified on the actual filesystem.

## Immutable discovery inventories

[ADR-128](adr/ADR-128-establish-immutable-run-specific-discovery-inventory.md) uses one exclusive immutable record per
original discovery attempt under the run-allocation lock. A surviving
attempt stage requires explicit reconciliation; absence is not no-effect
evidence. See the [inventory contract](discovery-inventory.md).
