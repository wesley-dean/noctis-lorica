# Read-only DefectDojo occupancy and binding lookup

[ADR-108](adr/ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md) defines the adapter-local
lookup boundary implemented by DefectDojoLookup. Compose it with the
[scoped HTTP client](defectdojo-client.md), an independently verified
3.5.400 version observation and the corresponding configured consumer
instance ID. Trusted composition independently authorizes the client
destination, credentials, exact GET scope and filters.

| Operation | Exact GET | Result |
| --- | --- | --- |
| product_occupancy | products/ with name_exact | missing, occupied or ambiguous |
| bound_product | products/<native-id>/ | bound or ambiguous |
| bound_engagement | engagements/<native-id>/ | bound or ambiguous |

Use the existing pagination boundary. Missing means the exhausted
filtered query returned zero rows; it does not prove globally free
names. An unrelated matching name is occupied, never a binding.
Duplicate records, unexpected spelling, invalid fields and incomplete
reads remain ambiguous. Provider visibility, collation and syntax
require independent validation before allocation.

For existing bindings, supply the active ConsumerBinding of the correct
instance and kind. The Product lookup requires an independently validated
Product Type ID; the Engagement lookup requires the independently verified
Product binding of the same project. Both verify returned native identity
and parent, allowing observed rename without silently changing the binding.
A missing bound object is ambiguous, not a new-name lookup. Bound returns
only the original scoped binding. Other outcomes do not expose native
IDs or raw remote data.

The caller must establish authority, version, instance correspondence,
whole-attempt deadlines, reservation history and coordination. This
component does not fetch schema, provision, adopt, mutate or persist
anything. Synthetic tests exercise the actual scoped transport with
fake HTTPS responses; multi-page and collision behavior remain unqualified
against a live provider.

[ADR-109](adr/ADR-109-establish-project-scoped-defectdojo-product-provisioning.md) governs the separate [shared Product provisioning boundary](defectdojo-provisioning.md). The destination-project lock and permanent intent do not substitute for analyzer-stream ordering.
