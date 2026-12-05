# DefectDojo Product provisioning

[ADR-109](adr/ADR-109-establish-project-scoped-defectdojo-product-provisioning.md) establishes a shared
destination-project lock and durable first-create intent. Use
ProductProvisioner only through trusted composition with current ADR-074
guards, verified storage/registry identity, installed 3.5.400 evidence,
and a current exact-target scoped client factory.

The caller establishes provider visibility, naming compatibility and
current operation authorization independently. Supply the already
selected native Product Type ID and configured name; the component
verifies that Type but does not create it. Explicitly initialize only
a genuinely new operation scope. The permanent intent record in runs/
is not run-retention data. Missing state must not be reset.

The first create requires an active registered project, unique reserved
name, no conflicting historical/current association, and exhausted
missing occupancy. The operation publishes intent before POST, confirms
the returned Product with a separately authorized native detail GET,
and appends a binding through the existing coordinated registry writer.
The global registry lock is not held during external work.

| Result | Meaning |
| --- | --- |
| bound | Existing Product binding and parent verified; no mutation |
| confirmed | New Product confirmed, registry binding and intent persisted |
| blocked | Current preconditions did not permit creation |
| indeterminate | Prior or current incomplete evidence; reconcile, do not retry |

An exception reports rejected or incomplete local state; inspect the
durable intent and registry before deciding what happened. Neither
HTTP rejection nor an absent binding proves remote no effect. No
automatic retry, implicit adoption, cleanup or remote deletion is provided.
Shared context and adoption workflows must honor the project lock and
unresolved intent. Production composition, shared-storage qualification
and explicit reconciliation remain separate.

## Explicit adoption

[ADR-110](adr/ADR-110-establish-explicit-native-defectdojo-product-adoption.md) defines ProductAdoption and the separate adopt method.
Initialize the genuinely new shared intent scope first. Supply an explicit
native Product ID, expected name, native Type ID and expected Type name,
actor and rationale, and a trusted current relationship authorizer.
The existing eligibility, exact client scope and historical reservations
are independently checked. Only GET requests are made. The reserved local
name is unchanged even if the remote Product has a different name.

A durable adopting intent precedes local publication and becomes adopted
only after verified registry publication and normal release. Interrupted
adoption blocks both creation and adoption pending reconciliation. Adopted
Product bindings can be verified normally by the provisioning interface;
no implicit adoption or audit rewrite is permitted. The permanent record
contains operator provenance, not remote credentials or raw responses.

## Recurring Engagement

[ADR-111](adr/ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md) establishes the
EngagementProvisioner and EngagementPlan interfaces. Compose with the
existing ProductProvisioner and a current independent context authorizer.
Require a confirmed or adopted Product with matching native identity.
Supply the configured recurring name and explicit initial target dates;
there is no automatic date extension or remote lifecycle modification.
Initialize new context intent explicitly, then exhaust occupancy under
the shared lock. Nonempty or incomplete observations block creation.
A single POST and independent native detail verification precede the
registry binding and confirmed outcome. Later runs verify native ID,
parent, In Progress status and deduplication policy, allowing rename.
Retain the permanent context intent. Ambiguous or interrupted work
requires separate reconciliation; no automatic retry or adoption.

[ADR-112](adr/ADR-112-establish-stable-analyzer-stream-identity-and-test-titles.md) defines [analyzer stream identity and title candidates](defectdojo-streams.md) for subsequent native Test binding work.

## Explicit Product reconciliation

[ADR-131](adr/ADR-131-establish-explicit-product-intent-reconciliation.md) defines ProductProvisioner.reconcile for an exact running,
indeterminate or adopting permanent intent. Supply its independently
observed canonical SHA-256, independently correlated native Product ID,
current provision work, and separate trusted local quiescence, original
operation correlation and recovery authorization callbacks. Only exact
GETs are issued. A name, HTTP response status or durable binding alone
cannot prove the original create. Verify the original Type and Product
identity, parent and expected name, preserve original audit and publish
only the missing verified association, or verify the already durable
one. The final intent retains its original contents. Unresolved or
changed evidence stays blocked; inspect fixed reasons or uncertain
local publication before another explicitly authorized reconciliation.
No remote retry, reset or no-effect inference is introduced.

## Explicit Engagement reconciliation

[ADR-132](adr/ADR-132-establish-explicit-engagement-intent-reconciliation.md) defines EngagementProvisioner.reconcile. Supply
current provision work with the original submitted context fields,
independently observed canonical intent SHA-256, independently correlated
native Engagement ID, and separate trusted local quiescence, correlation
and recovery authority callbacks. Require resolved Product intent and its
matching native binding. Only exact Type, Product and Engagement GETs
are issued; verify parent, identity, original name and context policy.
Retain original submitted dates and type without claiming unobserved
remote fields. Publish only a missing exact context association or
verify the already durable one, then confirm original intent with
readback. Unresolved evidence remains blocked; no remote retry, reset,
implicit adoption or no-effect inference is provided.
