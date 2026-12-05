# Managed discovery checkpoint evidence

[ADR-129](adr/ADR-129-establish-version-three-discovery-checkpoint-evidence.md) introduces explicit version-three checkpoints
for the discovery phase aggregate only. Existing version-one checkpoints
are not managed inventory evidence; version-two scan behavior is unchanged.

1. Create the original discovery phase checkpoint with schema_version=3.
   Persist running/started with a fresh attempt UUID and unresolved intent
   before consequential discovery or registry onboarding.
2. Construct the exact ADR-128 inventory from original admitted evidence.
   Persist running/prepared with its independently calculated digest and
   verify the durable transition before attempting inventory publication.
3. Publish the exact prepared immutable inventory. Resolve using
   CheckpointStore.finish_discovery with the exact checkpoint CAS digest,
   current authority and independent quiescence/protection.
4. If local effects or checkpoint publication are uncertain, inspect the
   exact original attempt and checkpoint; do not repeat a transition or
   create a new attempt blindly.

~~~python
from noctis_lorica.checkpoint import CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence

key = CheckpointKey(original_header.deployment_id, original_header.run_id,
                    "discovery", "phase")
store = CheckpointStore(observed_storage,
                        validate_plugin_settings=trusted_schema_validator)
pending = store.create(key, header_sha256=original_header.sha256,
                       timestamp=trusted_utc_timestamp, schema_version=3)
attempt_id = new_attempt_id()
running = store.update(
    key, expected_sha256=pending.sha256,
    event=dict(pending.current, state="running", reason="started",
               timestamp=trusted_utc_timestamp, attempt_id=attempt_id,
               discovery_evidence=unresolved_discovery_evidence()),
)
# After independently authorized discovery and reconciliation:
prepared = store.update(
    key, expected_sha256=running.sha256,
    event=dict(running.current, reason="prepared", timestamp=trusted_utc_timestamp,
               discovery_evidence=unresolved_discovery_evidence(inventory.sha256)),
)
# After publishing exactly that inventory using the ADR-128 store:
terminal = store.finish_discovery(
    key, expected_sha256=prepared.sha256, timestamp=trusted_utc_timestamp,
    publication="published", authorized=independent_scope_authority,
    quiescent=independent_quiescence_verifier,
)
~~~

Published complete inventory yields success; partial or failed inventory
yields failure with the exact verified digest and disposition. The
inventory can retain independent eligible candidates, but neither the
checkpoint nor those references grant scan authority. No-effect is
failed with no actual inventory digest or disposition and requires
independent evidence of no prior publication, retirement or unresolved
consequential effects, in addition to protected observed absence of
target and stage. Running and indeterminate block another attempt.
The store does not reconcile stages, registry mutations or former writers.

Current and historical inventory references must be read again under
independent authority by exact original attempt and digest before use.
No latest alias, silent migration, automatic retry or story acceptance.
Operational composition is #151; actual shared-storage and former-writer
qualification remains separate.

[ADR-130](adr/ADR-130-establish-managed-discovery-and-independent-scan-planning.md) composes these boundaries in
[managed discovery and independent scan planning](managed-discovery.md).
