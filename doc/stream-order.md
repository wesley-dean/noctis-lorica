# Durable destination stream ordering

[ADR-094](adr/ADR-094-establish-durable-generation-and-destination-stream-ordering.md) establishes scan attempt order before execution
and cross-run destination freshness. UUIDs and timestamps are not order
tokens. Reserve a sequence by starting a governed scan checkpoint; the
checkpoint store appends the reservation before publishing running state.
Sequence is attempt-start order, even when completion order differs.
Gaps from interrupted publication are never reused.

Initialize only a genuinely new source scope and destination stream:

~~~python
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.stream_order import StreamOrdering

initialize_generation_order(
    observed_storage, project_id, scanner_instance_id,
    authorize_empty=trusted_new_source_guard,
)
StreamOrdering(observed_storage).initialize(
    consumer_checkpoint_key, authorize_empty=trusted_new_stream_guard,
)
~~~

The guards must establish no historical state exists or is needed;
missing files do not prove emptiness. Never initialize to reset an
existing stream or repair lost state. Protect the order records and
retain referenced checkpoint history. Storage and authority are
independently supplied, not inferred from the record.

The remote wrapper now requires concrete admission after its current
authorization and freshness guards. The generation must have a
pre-scan reservation and matching confirmed scan checkpoint and manifest
digest. Actual published bytes and artifact integrity remain separately
verified by current authorization. Before mutation, admission persists
a stream pointer to the exact remote attempt. A later operation resolves
that pointer using durable checkpoint history; missing, running or
indeterminate outcomes block across runs. Confirmed delivery advances
the high-water mark; definite no-effect does not. Older and equal
completed delivery are rejected even with current authorization.
Historical replay cannot override this rule. Non-delivery operations
reserve ambiguity but do not advance the delivery high-water mark.

Source ledgers and stream records live directly under runs, with
versioned hashed scope filenames. Source reservations use run-allocation;
stream admission uses destination-stream and nests only short
run-allocation transactions. No lock is held across remote calls except
the applicable stream lock. The ledger limit is 100,000 entries and
16 MiB, subject to disclosure traversal limits. Do not truncate or
recycle sequences. No migration of historical unordered evidence,
automatic reset or cross-host durability claim is established.
