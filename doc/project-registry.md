# Project registry domain contract

[ADR-060](adr/ADR-060-establish-version-one-project-registry-domain-records.md) defines the first pure domain record.
The registry is application-owned; editable
[project settings](project-configuration.md) cannot assign its identities.
This contract does not create or read persistent state.

## Decoded record, version 1

Every listed field is required and unknown fields are rejected.
Version two extends this shape as described in audited lifecycle transitions
below; version-one records must not include the new history field.

| Field | Representation |
| --- | --- |
| schema_version | Integer 1, not Boolean |
| deployment_id | Configured deployment identifier |
| project_id | Canonical lower-case hyphenated non-nil UUID |
| source | Source binding object |
| metadata | Observed source metadata object |
| allocated_name | Exact allocated opaque name |
| lifecycle | active, archived or deleted |
| consumer_bindings | Array of current consumer binding objects |
| historical_sources | Array of retired source binding objects |
| historical_consumers | Array of retired consumer binding objects |
| historical_names | Array of retired exact allocated names |

A source binding has exactly forge_instance_id and native_id.  Compare the
structured pair; account identity does not participate.

Source metadata has exactly namespace, name and archived.  The namespace
is slash-separated, name is a single component and archived is Boolean.
The canonical path is derived as namespace/name.  Neither the path nor
the archive flag changes application identity or lifecycle.

A consumer binding has exactly the following fields:

| Field | Representation |
| --- | --- |
| consumer_instance_id | Configured consumer instance identifier |
| kind | project, context or stream |
| native_id | Opaque consumer-native object identity |
| scanner_instance_id | Configured scanner identifier for stream; otherwise null |
| analyzer_id | Opaque native analyzer ID for stream; otherwise null |

Compare native reservations by consumer instance, object kind and native ID.
Compare active slots within a project by consumer instance, kind, scanner
instance and analyzer ID.  Different slots must not claim the same native
object.  The domain model allows partial association inventories but does not
prove actual remote parent-object relationships.

Configured identifiers follow ADR-039: 1–128 lower-case ASCII characters
with the established alphanumeric and separated-token grammar.
Opaque text is 1–1,024 characters without leading or trailing whitespace
or Unicode category C characters.  Source namespace/name components are
at most 255 characters each, neither dot nor parent, and contain neither
slash nor backslash.  Names are not filesystem paths or proof of valid
destination names.  Preserve case and spelling exactly.

## Synthetic record

~~~json
{
  "schema_version": 1,
  "deployment_id": "deployment",
  "project_id": "11111111-1111-4111-8111-111111111111",
  "source": {
    "forge_instance_id": "forge-a",
    "native_id": "007"
  },
  "metadata": {
    "namespace": "org/sub",
    "name": "repo",
    "archived": false
  },
  "allocated_name": "repo",
  "lifecycle": "active",
  "consumer_bindings": [
    {
      "consumer_instance_id": "dd",
      "kind": "project",
      "native_id": "7",
      "scanner_instance_id": null,
      "analyzer_id": null
    }
  ],
  "historical_sources": [
    {
      "forge_instance_id": "forge-old",
      "native_id": "4"
    }
  ],
  "historical_consumers": [],
  "historical_names": ["former"]
}
~~~

## Pure Python interface

- new_project_id() returns an unallocated UUIDv4 candidate.
- parse_project_record(value, deployment_id=...) checks closed decoded
  shape, deployment ownership and local invariants; returns a frozen
  ProjectRecord with immutable collections.
- validate_registry_records(records, deployment_id=...) checks a complete
  tuple of records for duplicate UUIDs, source bindings, consumer-native
  reservations and exact names, including retired reservations and deleted
  records.

Malformed records raise RegistryValidationError with fixed diagnostics.
Duplicate source observations must be reconciled to one project rather than
published as duplicate records.  No function here reads JSON bytes, checks
a filename or current authorization, allocates a name, establishes durable
continuity, or writes a registry.  A later adapter must independently
validate storage identity and file boundaries.  Later coordinated mutations
must preserve historical reservations and enforce authorized transitions.

## Persistent read adapter

[ADR-061](adr/ADR-061-establish-read-only-json-project-registry.md) specifies the read-only JSON adapter
and the independent expected registry identity.  The caller supplies a
verified StorageIdentity and either an independently retained registry
UUID or an explicit declaration of uninitialized state (None).

The layout is:

~~~text
registry/
    identity
    projects/<project-uuid>.json
~~~

The identity file has four exact ASCII newline-terminated lines:

~~~text
noctis-registry-v1
deployment
aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa
bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb
~~~

The example values are synthetic.  They represent the independently
expected deployment, storage and registry identities, respectively.
The file is application-owned and must be protected.  No initialization
command is introduced by the reader.

~~~python
from noctis_lorica.registry_reader import JsonRegistryReader

snapshot = JsonRegistryReader(
    observed_storage, registry_id=independently_expected_registry_uuid
).read()

project = snapshot.by_id(expected_project_uuid)
~~~

The immutable snapshot exposes all records in UUID order, including
archived and deleted projects.  Lookup by source uses the current
installation-scoped SourceBinding.  Historical reservations participate
in global uniqueness validation and are exposed by the reservation queries
below.

The reader rejects missing expected state, unsafe entries, inconsistent
identity, malformed JSON, duplicate reservations and detectable changes.
Explicit None plus verified absence raises RegistryUninitializedError;
all other read failures raise RegistryReadError.  No result is partially
returned and no registry data is created, overwritten or repaired.

Bounds: 10,000 project entries, 16 MiB per project record, 64 MiB aggregate
project JSON.  Do not delete historical records or tombstones to meet
these limits.  Symlinks, hard links, special files, unsafe permissions
and unexpected entries in the projects directory are rejected.

A valid observed inventory does not prove that every historical record
still exists.  The marker is not an independent membership manifest.
Protected backups, recovery evidence, and stable coordinated access are
required.  Local checks do not establish distributed snapshot isolation,
NFS compatibility or crash durability.  A registry read is not an
authorization or current-configuration eligibility check.

## Deterministic name candidates

[ADR-063](adr/ADR-063-establish-deterministic-project-name-candidates.md) establishes pure automatic and explicit candidate
selection.  Automatic names use the repository basename: lowercase ASCII
letters and digits, with other character runs replaced by a hyphen.
Trim separators; use project if no ASCII alphanumerics remain.  Maximum
automatic length is 128 characters, including suffixes.

For example, Example becomes example.  If example and example-1 are
occupied, the first available candidate is example-2.  Existing names
are never regenerated.  Compare occupied names with ASCII-case-insensitive
equality, preserving punctuation and other characters exactly.

~~~python
from noctis_lorica.name_allocation import select_automatic_name

candidate = select_automatic_name(
    "Example", occupied=("example", "example-1")
)
# candidate == "example-2"
~~~

The occupied collection must include current and historical reservations,
applicable pending claims and destination occupancy.  The separate
select_explicit_name helper preserves exact requests and rejects
conflicts instead of suffixing them.  Destination-specific validation
and coordination remain required; these helpers do not allocate or
persist a name.

## Registry inspection commands

[ADR-064](adr/ADR-064-establish-read-only-project-inspection-commands.md) defines read-only list and show operations.
Supply the expected identities from independent trusted configuration;
do not obtain them from the candidate storage markers.

~~~bash
noctis projects list --storage-root /srv/noctis \
  --deployment-id deployment --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --state active --format json

noctis projects show example --storage-root /srv/noctis \
  --deployment-id deployment --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID"
~~~

The example path and deployment are illustrative, not defaults.
Both commands require all four explicit storage/identity options.
List defaults to all lifecycle states and UUID ordering; use --state
active, archived or deleted to filter.  Show matches an exact project
UUID or a current allocated name using ASCII-case-insensitive name
comparison.  Ambiguous or missing projects fail.  Historical names are
displayed as reservations, not lookup aliases.

Text is the default; JSON uses schema_version 1 and a projects array
(list) or a project object (show).  Both formats include the UUID,
allocated name, lifecycle, source metadata and current and historical
bindings and names.  The version-one registry stores upstream archival,
but not an availability observation; observed_availability is unknown.
No live source check is performed.

The reader validates the entire observed registry before selection.
It does not initialize or repair storage, perform write preflight,
resolve credentials, or load deployment or project configuration.
Arrange stable trusted access and applicable coordination externally.
Inspect only in a trusted administrative context: the output contains
sensitive metadata, despite structural credential-disclosure checking.
Missing expected storage or corrupt registry state never becomes an
empty successful result.

Status zero means inspection completed; status one covers missing or
ambiguous projects, invalid registry state and application errors.
Status two covers invalid arguments; status three covers invalid or
unavailable expected storage configuration.  Errors do not reflect
raw selectors or record data.  Configured path lookup and effective project configuration are described below.

## Project paths and effective settings

[ADR-065](adr/ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md) adds configured-root inspection:

~~~bash
noctis projects locate org/repo --config /etc/noctis/settings.json \
  --storage-id "$STORAGE_ID" --registry-id "$REGISTRY_ID" --format json

noctis projects config org/repo --config /etc/noctis/settings.json \
  --storage-id "$STORAGE_ID" --registry-id "$REGISTRY_ID" --workers 3
~~~

Both commands resolve a UUID, current allocated name or exact current
namespace/name source path.  A selector matching multiple projects fails.
The validated deployment supplies the persistent root and deployment ID;
supply storage and registry UUIDs independently of candidate markers.

Locate reports the UUID-keyed registry record, project settings and
report directory with their observed presence.  Absent settings or
report paths are not created.  Unsafe or missing required state fails.
Text is the default; JSON contains schema_version, project_id and paths.
Treat the returned paths as sensitive administrative information.

Config reads the selected UUID-keyed project settings document and uses
the same resolution options and redacted JSON projection as config show.
Missing settings fail; a valid empty overrides object inherits defaults.
The standalone command still rejects nonempty integration settings
without trusted schema collaborators.  Neither command performs write
preflight, accesses credentials or contacts a service.

## Coordinated registry record mutation

[ADR-067](adr/ADR-067-establish-coordinated-single-record-registry-mutation.md) defines a lock-scoped single-record persistence
boundary.  Use only with independently expected initialized storage and
registry identities and verified coordination semantics.

~~~python
from noctis_lorica.registry_mutation import JsonRegistryWriter

writer = JsonRegistryWriter(
    observed_storage,
    registry_id=independently_expected_registry_uuid,
    timeout_seconds=10,
)
with writer.transaction() as mutation:
    starting_inventory = mutation.snapshot
    project = mutation.register(source_binding, source_metadata, selected_name)
# Only normal context exit establishes a successful local result.
~~~

The caller must authorize the operation and validate destination naming.
Duplicate current source bindings return the existing project, including
tombstones; no existing assignment or metadata changes implicitly.
Historical source reuse and current/historical name conflicts fail.

An update uses mutation.update(expected_record, replacement_record)
under a new transaction scope.  Full prior-value comparison detects
stale input.  Ordinary updates preserve identity, source, lifecycle,
allocated name, historical reservations, lifecycle history and existing
consumer bindings.
Only observed metadata and appended consumer bindings can change;
deleted records cannot be modified.

Each scope permits one mutation attempt, validates the complete proposed
inventory, checks actual reader byte/count limits, publishes one record,
and verifies the resulting observed inventory under the lock.
No registry initializer or project settings creation is provided.
Missing expected state fails; initial provisioning and recovery require
separate explicit operations.  An uncertain publication or release
requires reconciliation, not blind retry or presumed rollback.
Local success does not prove shared-storage durability or fencing;
POC D remains necessary.

## Audited lifecycle transitions

[ADR-068](adr/ADR-068-establish-audited-project-lifecycle-transitions.md) defines explicit archive, restore and logical
delete operations.  Active projects can be archived or deleted;
archived projects can be restored or deleted.  Repeated archive and
delete requests in their respective destination states are authorized
no-ops.  Deleted projects cannot be restored or archived.

~~~python
from noctis_lorica.registry_mutation import LifecycleCommand

with writer.transaction() as mutation:
    current = mutation.snapshot.by_id(selected_project_uuid)
    command = LifecycleCommand(
        current.deployment_id, current.project_id,
        "archive", authenticated_actor, operator_reason,
    )
    result = mutation.transition(
        current, command, authorize=trusted_current_authorizer
    )
~~~

The example assumes a uniquely resolved current project and independently
trusted administrative identity and policy.  The required authorizer
receives the selected record and scoped request under coordination and
must return exactly True to permit it.  A supplied actor string alone
does not establish authorization.

A real state change upgrades the affected project to schema_version 2.
Version two contains every version-one field and a required nonempty
lifecycle_history array.  Each event has exactly these fields:

| Field | Meaning |
| --- | --- |
| action | archive, restore or delete |
| previous | State before the transition |
| current | State after the transition |
| actor | Bounded nonsecret administrative identity |
| reason | Bounded nonsecret justification |
| timestamp | UTC YYYY-MM-DDTHH:MM:SS.ffffffZ |

Events are retained in order, must form a contiguous chain and must end
at the persisted lifecycle.  State and event are published in the same
record.  Version-one records have no persisted lifecycle_history field;
they remain readable and are upgraded only upon an actual transition,
without fabricating older events.  Older readers must be retired before
version-two writes are enabled.  No history is truncated or discarded.

Ordinary updates cannot change history or lifecycle.  Upstream archival,
other metadata, UUID and all reservations survive lifecycle changes.
No source or destination service is called.  CLI administrative
composition and audit display remain #135; current operational
eligibility remains #130.  Local success does not establish distributed
durability or authenticated historical provenance.

## Historical reservation queries

[ADR-069](adr/ADR-069-establish-historical-reservation-queries.md) exposes current and retired reservations on
the complete validated registry snapshot, including archived and deleted
projects.

~~~python
snapshot = reader.read()
source_matches = snapshot.source_reservations(source_binding)
consumer_matches = snapshot.consumer_reservations("dd", "project", "42")
name_matches = snapshot.name_reservations("example")
occupied = snapshot.occupied_names
~~~

Each matching value includes its owning record, exact value and
historical flag.  Native source and consumer keys compare exactly within
their installation or instance and object kind.  Name lookup compares
ASCII case variants and returns every match, preserving stored spelling.
A retired source is not a current-source lookup alias; a tombstone's
current bindings remain reserved.

The occupied-name tuple includes all current and historical names and
can be supplied to the local allocator.  Registration checks the same
inventory under coordination.  These queries do not confer allocation
authority or establish destination occupancy.  Use a complete current
snapshot under the applicable coordination boundary.

Report retention must never remove or modify registry identities, names,
bindings, tombstones or audit history.  A synthetic evidence-expiry
fixture verifies that these queries and persisted registry bytes are
independent of report presence.  Operational retention and recovery
remain separate implementation and validation work.

## Local lifecycle administration

[ADR-070](adr/ADR-070-establish-local-project-lifecycle-administration.md) composes the coordinated, audited lifecycle
operation with an explicit local administrative policy.  The invoking
process's real and effective UID must agree and own both the independently
identified storage root and the protected registry identity marker.  The
marker must not be group- or other-writable.  No caller-supplied actor
name establishes authority; the audit actor is the observed numeric
POSIX UID (for example, posix-uid:1000).

~~~bash
noctis projects archive "$PROJECT_UUID" --storage-root /srv/noctis \
  --deployment-id deployment --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --reason "Maintenance"

noctis projects restore "$PROJECT_UUID" --storage-root /srv/noctis \
  --deployment-id deployment --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --reason "Maintenance completed"

noctis projects delete "$PROJECT_UUID" --storage-root /srv/noctis \
  --deployment-id deployment --storage-id "$STORAGE_ID" \
  --registry-id "$REGISTRY_ID" --reason "Project retired" \
  --confirm-delete "$PROJECT_UUID"
~~~

All three commands require the explicit expected identities and a
nonsecret reason.  A UUID, allocated name or exact current source path
can select a project; ambiguous matches fail.  Deletion requires the
exact selected canonical UUID as confirmation, even if the selector was
a name or path.  This is logical deletion only; the tombstone and its
reservations remain.  Existing list and show output includes the ordered
lifecycle_history array (empty for legacy records without history).

The default lock timeout is ten seconds; --lock-timeout accepts an
explicit bounded number of seconds.  The default record mode is 0600;
--record-mode accepts 0600, 0640 or 0660 and must match the selected
record's existing mode.  No owner or permission migration is attempted.
The replacement takes the staged file's ownership and ACL behavior under
ADR-056.  Provision and protect group/ACL access separately.

The policy depends on trusted local filesystem and OS identity.  It
does not authenticate individual humans sharing one service UID or
replace actual deployment-specific access control and shared-storage
validation.  Do not place credentials in reasons or other arguments.
No remote operation, evidence expiry or operational eligibility decision
is performed by these commands.

## Authorized source metadata reconciliation

[ADR-073](adr/ADR-073-establish-authorized-source-metadata-reconciliation.md)
defines the `reconcile_source` use case. A trusted normalized discovery
observation is matched to its existing owner using the exact installation
and native ID pair. Current effective source policy and independent
authorization are checked under registry coordination. Only active owners
can be refreshed. An unknown unreserved identity returns no match; a
historical reservation or denied scope fails.

Only namespace, name and upstream archive metadata may change. The
project UUID, allocated name, consumer bindings, lifecycle and reservations
remain unchanged. The current clone URL and branch accompany the result
in memory, never in the persisted registry. No implicit registration,
migration, reactivation, checkout or remote mutation occurs. Current
observation provenance, endpoint authority, and shared-storage behavior
remain independently verified requirements.

## Current project work eligibility

[ADR-074](adr/ADR-074-establish-current-project-work-eligibility-guard.md)
defines the `run_guarded_work` use case. Supply an explicit project UUID,
original source binding, operation, selected instance and attempt identity,
and whether the work is outstanding required work. The guard reads current
registry state under coordination and checks active lifecycle, current
effective configuration, independently current source evidence and an
independent exact-operation authorizer. An optional candidate excluded by
policy is distinct from required work denied by the same policy.

The execution callback runs only on an allowed decision after successful
registry scope release. No external operation is performed under the
registry lock. Recheck for every consequential operation and retry;
current authority can change during the check-to-use window or while work
is in flight. Preserve completed history. The guard does not provide
remote fencing, rollback, checkpoint integration or distributed durability.

## Explicit audited source binding migration

[ADR-075](adr/ADR-075-establish-explicit-audited-source-binding-migration.md)
defines an explicit source migration use case and coordinated persistence
operation. Require the exact project UUID, previous and new bindings,
current verified target observation, target source policy, actor, reason,
and independent administrative authority. Reject inactive projects and
any already reserved target. No automatic matching by source path.

A successful migration writes schema_version 3, preserves all previous
record fields other than source and observed metadata, appends the former
binding to historical_sources, and adds source_migration_history. Each
event contains previous and current SourceBinding objects, actor, reason
and canonical UTC timestamp. The event chain ends at the current binding;
previous bindings match the suffix of historical_sources. Version three
also contains lifecycle_history, possibly empty for a legacy record.
Existing version-one and version-two documents retain their original
closed shape. Later lifecycle transitions retain version three and its
migration history. Guarded inspection exposes the new event array.

No remote mutation or migration CLI is introduced. Definite staging
failure preserves the original record; post-publication uncertainty
requires reconciliation, not assumed rollback. Deploy compatible readers
before using version-three writes.

## Explicit first-use initialization

[ADR-104](adr/ADR-104-establish-explicit-first-use-registry-initialization.md) establishes a separate library operation:

~~~python
from noctis_lorica.registry_initialization import initialize_registry

initialize_registry(
    observed_storage,
    independently_retained_registry_uuid,
    authorize_empty=trusted_first_use_guard,
)
~~~

The guard independently establishes genuine first use and quiescence for
the exact storage observation and chosen registry UUID. Retain the expected
UUID outside the candidate root before creation. The operator provisions
the root identity and locks directory; config, reports and runs must be
absent or empty. Keep initial settings outside the root until initialization.
Other entries, other lock files and any existing registry cause rejection.

The registry lock spans exclusive creation, flushing and empty readback.
An interrupted or uncertain creation is not safe to retry. Inspect actual
state and independent identity and backup evidence under maintenance
coordination; do not remove partial state or regenerate an identity.
Restoration of an established registry is a separate operation. No CLI or
shared-storage qualification is introduced.

## Registry and backup validation

[ADR-105](adr/ADR-105-establish-read-only-registry-and-backup-validation.md) provides read-only validation without adoption:

~~~sh
noctis projects validate --backup-root /protected/backup \
    --deployment-id example --storage-id "$STORAGE_ID" \
    --registry-id "$REGISTRY_ID" --expected-project-id "$PROJECT_ID" \
    --format json
~~~

Supply identities and the exact expected membership from independent
trusted records for the intended backup snapshot. Repeat the UUID
option for every project, including archived and deleted records.
Use --expect-empty only for independently established empty membership.
A backup root must contain the original storage identity marker and
registry layout. No unpacking, migration or restoration occurs.

For live inspection use --storage-root instead. Live inspection can
explicitly select --observed-only to validate the observed structure
without claiming complete membership. This mode is rejected for backup
validation. Output includes target kind, structural and membership
results and observed project count; errors omit paths and record values.
Keep the root stable and protected while reading. A successful comparison
does not authenticate the backup or establish that historical record
contents match a previous snapshot. Restoration is separate.

## Coordinated destination-aware name allocation

[ADR-124](adr/ADR-124-establish-coordinated-project-name-allocation.md)
composes the existing registry writer and pure allocator with explicitly
selected consumer occupancy ports. Supply a complete validated bootstrap
claim inventory, including claims outside the submitted batch, and an
independent current local authorizer for each new reservation. A claim
comes from the exact forge-scoped declaration, not a source path or a
destination name. Existing and retired source identities do not make
fresh bootstrap claims.

~~~python
from noctis_lorica.coordinated_names import (
    AllocationRequest, NameClaim, NameDestination, allocate_project_names,
)

# All collaborators and identities are independently validated and authorized.
records = allocate_project_names(
    (
        AllocationRequest(
            source_binding, source_metadata,
            (NameDestination("dd", scoped_product_occupancy),),
        ),
    ),
    claims=(NameClaim(other_source_binding, "preferred"),),
    writer=writer,
    coordinator=coordinator,
    timeout_seconds=10,
    authorize=current_local_name_authorizer,
)
~~~

The example assumes the complete current bootstrap declarations contain
only the illustrated claim. Use the ADR-108 Product occupancy method or
an exactly scoped per-query wrapper. The local authorizer receives the
registry snapshot, request, exact candidate and complete claims; it must
establish current source admission, complete destination selection,
sufficient provider visibility, name syntax and destination equivalence
against local and pending reservations. It performs no remote work or
nested lock acquisition. A missing filtered query is not proof of those
preconditions. Bound or ambiguous observations cannot become a name
reservation; occupied unrelated names never become bindings.

The deployment-wide name-allocation lock serializes cooperating batches;
the registry lock is released during destination reads. Within a batch,
process exact installation and native IDs in lexicographic order. Existing
owners remain unchanged, including tombstones, and require no new name
lookup. New automatic names skip historical reservations, other pending
explicit claims and positively occupied candidates. Explicit conflicts
fail without suffixing. Reobserve the selected missing candidate, then
reenter registry coordination and reject changed local inventory or
revoked authority before the existing single-record publication.

The operation bounds candidate observations to 128 distinct candidates
per source plus the selected-name reobservation, and at most 128 consumer
instances per request. Supply a separate whole-operation deadline and
bounded per-query transport. A changed remote result, ambiguous lookup
or local snapshot change stops the batch for reconciliation. Earlier
records can already be durable; this is not a batch transaction.
A local reservation does not reserve a remote name. ADR-109 still
requires fresh occupancy and independent authority before Product creation.
Actual provider collation, visibility and shared-storage locking remain
unqualified. No settings initialization, rename, remote mutation or
automatic recovery is introduced.

## Explicit audited project name reconciliation

[ADR-125](adr/ADR-125-establish-explicit-audited-project-name-reconciliation.md)
aligns a local allocation with an independently verified already-bound
native destination. It is not a remote rename or adoption. Existing
bootstrap drift does not execute this operation. Supply an exact explicit
request, complete current bootstrap claims and independently authorized
current UUID-specific naming intent or equivalent administrative request.

~~~python
from noctis_lorica.name_reconciliation import (
    ReconciliationDestination, reconcile_project_name,
)
from noctis_lorica.registry_mutation import NameReconciliationCommand

command = NameReconciliationCommand(
    project.deployment_id, project.project_id, project.allocated_name,
    requested_name, (verified_project_binding,), actor, reason,
)
updated = reconcile_project_name(
    command,
    destinations=(ReconciliationDestination(verified_project_binding, verify_native_name),),
    claims=complete_bootstrap_claims, writer=writer, coordinator=coordinator,
    timeout_seconds=10, authorize=current_local_reconciliation_authority,
)
~~~

This example assumes one applicable consumer and independently established
complete current authority and resolved relevant intent. The verifier can
compose ProductProvisioner.verify_name_reconciliation with a current
explicit ProjectWork and independently selected Product Type. It checks
resolved Product intent, native detail and unique exhausted exact-name
occupancy outside registry coordination. Other related intent and actual
destination equivalence, visibility and syntax remain independent
preconditions. Multiple applicable consumers require all native project
bindings and verifiers; unbound applicable consumers are denied.

Acquire name-allocation, then destination-project locks in instance order,
then short registry scopes. Reject stale local state, inactive owner,
unrelated/ambiguous destination, denied authority and any occupied
local or pending explicit reservation, including former names and
case-equivalent spellings. The successful local publication preserves
all UUIDs and associations and appends the former name and audit event.
No implicit retry or rollback follows uncertain publication.

Version-four records retain both prior history arrays and add nonempty
name_reconciliation_history. Events contain previous, current, bindings
(array of exact verified project associations), actor, reason and UTC
timestamp. The previous-name chain and association reservations must be
retained. Older records remain readable unchanged. Compatible readers
must be deployed before version-four writes. Ordinary updates and later
source/lifecycle transitions preserve this history. Existing inspection
exposes the guarded audit; no new command, remote mutation or empirical
qualification is provided.

## Recoverable project registration and settings initialization

[ADR-126](adr/ADR-126-establish-recoverable-project-registration-and-settings-initialization.md)
composes destination-aware allocation and exclusive UUID-keyed settings
creation. Provision protected config/projects directories before use.
Supply independently validated current deployment, admitted exact
source, complete bootstrap claims, scoped occupancy and separate
initialization authority. The latter receives snapshot, request, owner,
phase and observed validated settings (or None). The phases are reserve,
create, recover_missing, recover_existing, existing and complete.
Recovery requires independent provenance, former-writer quiescence
and current permission; a missing file alone is not evidence of no
prior effect.

~~~python
from noctis_lorica.project_registration import register_project

result = register_project(
    observed_storage, registry_id=expected_registry_uuid,
    request=admitted_source, claims=complete_bootstrap_claims,
    current_deployment=validated_current_deployment,
    authorize_allocation=current_allocation_authority,
    authorize_initialization=current_initialization_authority,
)
~~~

The allocation lock spans the use case. New version-five records
publish pending together with immutable UUID and name; the exact
config/projects/<uuid>.json file is then created with empty overrides
using protected same-parent exclusive publication. Existing validated
settings are never overwritten. A current pending record with valid
settings may complete after independent recovery authority; a pending
record with absent settings may create only when independently
established safe. A surviving private stage, corrupt file, missing
established settings or orphaned configuration is unresolved; do
not delete it or infer a fresh identity. Inactive owners are returned
unchanged. Pending active projects are denied consequential work.

Version-five readers preserve earlier versions and all prior history
arrays; deploy compatible readers before writing v5. The initialization
state is exposed by registry inspection and cannot be changed through
ordinary updates. Settings schema remains v1. Actual shared-storage
qualification, independently authorized recovery and the zero-touch
discovery scenario remain separate.
