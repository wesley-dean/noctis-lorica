# Immutable discovery inventories

[ADR-128](adr/ADR-128-establish-immutable-run-specific-discovery-inventory.md) defines version-one historical evidence
for one original discovery attempt. Build the record from the exact original
discovery run header, attempt UUID, independently admitted dispatch and
ADR-127 reconciled inventory. This is not scan authorization.

~~~python
from noctis_lorica.discovery_inventory import build_inventory
from noctis_lorica.discovery_inventory_store import InventoryStore

inventory = build_inventory(original_header, attempt_id, reconciled, dispatch,
                            validate_plugin_settings=trusted_schema_validator)
store = InventoryStore(observed_storage,
                       validate_plugin_settings=trusted_schema_validator)
published = store.create(original_header, inventory,
                         authorize=independent_scope_authority,
                         authorize_retention=independent_exact_retention_authority)
observed = store.load(original_header, attempt_id,
                      authorize=independent_scope_authority,
                      expected_sha256=published.sha256)
~~~

The trusted caller supplies independently correlated inputs and current
authority. The callbacks run under local coordination; do not acquire
nested locks or perform network operations. The store requires existing
protected run and lock directories, exact original durable header and
qualified stable storage. It does not resolve credentials.

The record contains original header digest, deployment/storage/run/attempt
identity, ordered expected coverage, original request IDs, fixed reasons
and page evidence, eligible resolved candidates with scoped credential
references, and observed or unknown registered identities. Both partial
and failed disposition remain incomplete required discovery. No rejected
repository alternatives or credential values are retained.

Each attempt has its own immutable inventory-<attempt-uuid>.json file
under runs/<run-uuid>/. Existing target means collision. Surviving
.noctis-inventory-<attempt-uuid> means unresolved staging. A publication
error after staging is attempted requires explicit reconciliation, even
if no target or stage is visible. Never infer no effect from absence,
clean up automatically or retry blindly. Inspection without a separately
retained expected digest does not establish confirmed work.

The original run header remains unchanged. Exact attempt and digest
binding in checkpoints and later scan-only selection are separate
tasks. This store does not perform scan selection, registry mutation,
checkpoint transitions or distributed storage qualification.

[ADR-129](adr/ADR-129-establish-version-three-discovery-checkpoint-evidence.md) establishes the [managed discovery checkpoint](discovery-checkpoint.md)
that anchors the prepared inventory digest before publication and binds
verified outcomes to exact original attempts. Operational phase composition
and scan-only selection remain separate.
