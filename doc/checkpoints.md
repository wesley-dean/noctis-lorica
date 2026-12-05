# Durable operation checkpoints, version 1

[ADR-092](adr/ADR-092-establish-durable-operation-checkpoint-transitions.md) defines operation identity, transition history
and coordinated persistence. A checkpoint binds to an original immutable
run header and is not a current authorization grant.

The key contains deployment_id, run_id, phase and operation, plus explicit
nullable project_id, instance_id, scanner_instance_id, analyzer_id and
account_id. Operation phase is reserved for aggregate local bookkeeping.
Discovery units select forge instance/account; scan units select
project/scanner; consume units select destination/project/originating
scanner/native analyzer. All nonaggregate consume units are remote.
The file name is checkpoint- followed by the SHA-256 of the canonical
versioned key and .json, directly under the existing run directory.

Each event carries state, timestamp, reason, attempt_id, generation,
bindings and remote_operation_id. Initial pending and expected skip
have no attempt or evidence. Every start allocates a distinct attempt UUID.
Scan starts allocate a new generation UUID; successful scan requires
actual manifest digest. Consumer starts require the exact generation
run UUID, generation UUID, manifest digest, original artifact path and
artifact digest. Consumer retries cannot change that evidence or replace
known native IDs. A generation object has run_id, generation_id,
manifest_sha256, artifact_path and artifact_sha256. Scan artifact fields
are null. Remote bindings have project, context and stream, with
nullable native IDs and the existing hierarchy.

| From | To | Reason |
| --- | --- | --- |
| pending / failed | running | started |
| pending | skipped | not_required |
| running | success | confirmed |
| running | failed | definite_failure |
| local running | failed | abandoned_local |
| remote running | indeterminate | uncertain_remote_effect / abandoned_remote |
| indeterminate | success | reconciled_success |
| indeterminate | failed | reconciled_no_effect |

Confirmed success and expected skip are terminal. Indeterminate cannot
retry until independently reconciled. A caller must establish actual
remote completion or absence of effects, not infer it from an error.
Only classify abandonment after confirming quiescence under applicable
operation ownership. Timestamps are not transition ordering tokens;
history array order is authoritative.

~~~python
from noctis_lorica.checkpoint import CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore

key = CheckpointKey(header.deployment_id, header.run_id, "discovery", "phase")
store = CheckpointStore(observed_storage, validate_plugin_settings=trusted_schema_validator)
pending = store.create(key, header_sha256=header.sha256, timestamp=trusted_utc_timestamp)
running = store.update(
    key, expected_sha256=pending.sha256,
    event=dict(pending.current, state="running", reason="started",
               attempt_id=new_attempt_id(), timestamp=trusted_utc_timestamp),
)
~~~

Load by explicit key; missing is not implicitly pending. A create conflict
or stale digest requires inspection of the existing record. Updates append
one event under the run-allocation lock and use atomic record publication.
An indeterminate publication requires explicit readback/reconciliation,
never blind retry or rollback. Hold applicable operation/stream
coordination externally; do not hold run-allocation during remote work.
No actual remote operations are performed by the store.

Canonical protected records are limited to 16 MiB and 10,000 events,
subject to the existing disclosure guard. Only independently validated
nonsecret metadata belongs in history; the guard cannot detect arbitrary
unknown secrets. No raw tool or HTTP responses belong here. Local tests
do not establish distributed locking, storage durability, remote completion
or exactly-once delivery. Complete POC D before consequential shared use.

## Remote operation composition

[ADR-093](adr/ADR-093-establish-durable-remote-operation-intent.md) composes the
[remote operation wrapper](remote-operation.md) with the exact stream lock.
It persists running intent before mutation and refuses blind retries.

## Managed discovery checkpoint evidence

[ADR-129](adr/ADR-129-establish-version-three-discovery-checkpoint-evidence.md) defines version-three managed discovery
checkpoints and guarded actual inventory verification. See the
[managed discovery checkpoint contract](discovery-checkpoint.md).
Version-one and version-two records retain their established behavior.
