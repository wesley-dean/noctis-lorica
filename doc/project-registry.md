# Project registry domain contract, version 1

[ADR-060](adr/ADR-060-establish-version-one-project-registry-domain-records.md) defines the first pure domain record.
The registry is application-owned; editable
[project settings](project-configuration.md) cannot assign its identities.
This contract does not create or read persistent state.

## Decoded record

Every listed field is required and unknown fields are rejected.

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
in global uniqueness validation; historical lookup is separate work.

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
