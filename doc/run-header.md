# Durable run headers, version 1

[ADR-091](adr/ADR-091-establish-immutable-durable-run-headers.md) establishes original run identity and inputs.
Use trusted composition to allocate a UUID candidate, capture the
original configuration and plugin snapshots, and reserve the header once.

| Field | Meaning |
| --- | --- |
| schema_version | Exact integer 1 |
| deployment_id, storage_id, run_id | Expected deployment, storage UUID and run UUID |
| created_at | UTC time with six fractional digits |
| phases | Nonempty ordered subset of discovery, scan, consume |
| inventory | Explicit inventory run UUID and digest or pending discovery |
| configuration | Original ADR-054 snapshot and its SHA-256 |
| plugins | Original ADR-050 snapshot and its SHA-256 |

The configuration snapshot must be deployment-level and retain its
original base directory, resolved settings and reference IDs. Plugin
bindings match all original configured instances, in lexical instance
order. Nested snapshots each have exactly snapshot and sha256; the
canonical bytes of snapshot must reproduce the original digest.
The full canonical header also has a digest. Neither a UUID nor a
timestamp establishes destination stream order.

For discovery use the new run UUID as the inventory run_id and null as
its sha256. This means pending, not empty. A subsequent inventory
publisher must associate the immutable inventory with that run and
digest before use; do not rewrite the header. Without discovery,
supply an explicit inventory run UUID and exact digest. The header does
not independently verify that inventory exists or authorize its use.

~~~python
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore

run_id = new_run_id()
plugins = capture_run_identity(
    trusted_registry, deployment_id=observed_storage.deployment_id, run_id=run_id
)
header = build_run_header(
    storage_id=observed_storage.storage_id,
    configuration=original_configuration_snapshot,
    plugins=plugins,
    created_at=trusted_utc_timestamp,
    phases=("discovery", "scan", "consume"),
    inventory_run_id=run_id,
    inventory_sha256=None,
    validate_plugin_settings=trusted_schema_validator,
)
store = RunStore(observed_storage, validate_plugin_settings=trusted_schema_validator)
original = store.create(header)
loaded = store.load(run_id, expected_sha256=original.sha256)
configuration = loaded.configuration_snapshot()
plugin_record = loaded.plugin_record()
~~~

Provision protected runs and locks directories in advance. Creation
reserves runs/<run-uuid>/ under the run-allocation lock and publishes
header.json once. A repeated create is rejected, even with identical
inputs. Missing, unsafe or incomplete state fails load. If creation
reports an indeterminate reservation, reconcile the specific UUID
under coordination; do not reuse it or remove unknown staging.
The header is not a mutable checkpoint.

The protected record limit is 16 MiB. Canonical bytes are compact,
sorted-key ASCII-escaped JSON without newline. Revalidation uses the
original inputs and a trusted schema validator. Neither credential
lookup nor live plugin observation occurs. Use ADR-050 resume verification
against the recovered plugin record and separately recheck current
authorization, lifecycle and inventory before executing work.

Local tests exercise concurrent lock acquisition and interrupted header
creation. They do not prove cross-host visibility, distributed locking,
shared-storage crash durability or trusted origin. Keep evidence and
metadata protected and complete POC D before consequential use.
