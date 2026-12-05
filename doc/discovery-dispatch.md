# Multi-forge discovery dispatch

[ADR-080](adr/ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
defines the application-level discovery dispatcher. Compose
`dispatch_discovery` with current effective ForgeConfiguration, a trusted
runtime plugin registry, a previously resolved run identity, an explicit
control directory and nonsecret environment, a scoped credential provider,
an independent exact-request authorization collaborator, and a mandatory
independent authorize_observation retention collaborator.

The dispatcher visits each declared forge instance, account and namespace
in document order. Each enabled attempt receives a distinct request ID,
the exact configured implementation and only its independently granted
credential. Disabled declarations yield exclusions without plugin or
credential access. The authorizer must verify current full request,
endpoint, account and namespace authority before issuing the exact grant;
the existing runner validates request identity, protected executable
identity, child environment and correlated responses.

Results retain the exact operation context and only admitted normalized
rows under [ADR-081](adr/ADR-081-enforce-discovery-restrictions-before-inventory-admission.md).
An empty include list or an exclusion of star or literal namespace/slash-star
skips that scope before selection, grants or remote invocation. Other patterns
and observed flags are checked after the authorized namespace read. The
request authorizer must permit the actual namespace metadata and revision
reads; adapter-side repository filter pushdown is not available. Each allowed
row must also receive exactly True from authorize_observation, which
independently verifies current provenance and retention authority. Rejected
rows are discarded; fixed reason/count records omit their identifiers and
metadata. Expected policy exclusions preserve successful enumeration;
invalid evidence and retention denial make the scope incomplete. Partial and failed attempts are not complete; subsequent
independent accounts continue after localized application failures.
Shared identity, configuration mismatch or process cleanup failures stop
dispatch. No automatic retry or vendor-specific fallback occurs.

The result is in memory, not a durable inventory. It does not prove
remote coverage, authorize later retention or export, choose checkout
credentials or reconcile registry identity. Recheck current authority
before consequential work. Coverage accounting and durable run outcomes
belong to later tasks.
Sequential execution is intentional. No CLI or live integration is
introduced. Run offline tests with `python -I -B tests/run_tests.py`.

## Consolidating admitted observations

[ADR-082](adr/ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
defines `consolidate_discovery`, a pure operation over one trusted admitted
dispatch and current validated forge settings. Group exact installation/native
ID pairs, retain admitted access contexts, and require equality of every
normalized field. Conflicting identities are withheld; other consistent
sources remain available. Rejected rows contribute only aggregate reason
counts. Ordering is lexical, not checkout credential preference. No grant,
registry mutation, remote retry or durable publication occurs. Revalidate
current independent authority before retention or subsequent operations.

## Selecting authorized checkout access

[ADR-083](adr/ADR-083-select-current-authorized-checkout-access-deterministically.md)
defines `select_checkout_access`. Use current account declaration order
and only independently admitted access references for the exact resolved
source. An explicit account override is strict; no fallback occurs.
Current declared policy and independent exact checkout authority must
permit each candidate. Explicit denial permits another independently
eligible candidate only without an override; uncertain authority stops
selection. The result is an external reference and exact context, not a
grant or secret. Recheck current lifecycle, full request authority and
provider resolution at actual invocation. No remote retry occurs here.

## Account and namespace coverage

[ADR-084](adr/ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
defines capability-negotiated repository-page evidence and
`summarize_discovery_coverage`. Match the expected scope set from the effective
configuration used for dispatch to the independently admitted attempt results.
Missing attempts, failed authentication, partial enumeration and complete
empty discovery remain distinct. Legacy page detail is unknown rather than
invented. Account coverage is independent of consolidated repository identity.
The summary is protected in-memory evidence only; it never deletes registry
records or establishes operational success beyond required discovery scopes.

## Registry reconciliation and eligible inventory

[ADR-127](adr/ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md)
composes a trusted admitted dispatch, original configured coverage,
current source policy and managed UUID-keyed registration. Supply
independently current deployment and effective project settings
(current_configuration receives None for deployment scope and an exact
record for project scope), complete bootstrap claims, explicit new-source
destination occupancy selection, independent source/retention, allocation,
initialization and protected inventory authority.

~~~python
from noctis_lorica.discovery_reconciliation import reconcile_discovery

inventory = reconcile_discovery(
    observed_storage, registry_id=expected_registry_uuid,
    discovery_configuration=original_forge_configuration,
    dispatch=admitted_dispatch, claims=complete_bootstrap_claims,
    current_deployment=current_validated_deployment,
    current_configuration=current_effective_forge_configuration,
    destinations_for=explicit_destination_selection,
    authorize_source=current_source_retention_authority,
    authorize_inventory=protected_inventory_authority,
    authorize_allocation=current_allocation_authority,
    authorize_initialization=current_initialization_authority,
)
~~~

Use stable installation/native ID only. Register unseen admitted
sources through ADR-126, validate existing settings, reconcile metadata
through ADR-073, and retain inactive records without reactivation.
Empty sources are inapplicable; unresolved revisions are incomplete.
Only active initialized projects with resolved admitted evidence and
current effective policy become optional planning candidates. This
does not authorize checkout or later operations.

Missing or conflicting observations remain unknown; observed availability
means admitted identity observed in this run, not proof of current
accessibility. Never change registry records merely because they were
not discovered. The protected in-memory inventory preserves coverage,
eligible pairs, current identity observations and aggregate exclusions
and failures. Definite pre-reservation name conflicts allow independent
work; uncertain shared state stops and requires reconciliation. Complete
requires complete coverage/consolidation and no reconciliation failures.
Durable inventory and run outcome are task #151; actual provider and
shared-storage qualification remain separate.

## Offline zero-touch onboarding scenario

Task #137 exercises ADR-035, ADR-126 and ADR-127 together in
`tests/unit/test_zero_touch_onboarding.py`. The actual plugin dispatcher
invokes a synthetic executable with scoped fictional credentials, then
the actual registration and reconciliation boundaries publish and
verify one protected registry/settings pair for an unseen native ID.
The configuration resolver reads the generated UUID-keyed settings,
inherits deployment limits, and preserves later operator edits on
repeated discovery. The scenario checks exact checkout reference
selection, resolved scanner policy and current scan admission into a
synthetic in-memory PlannedScan; it does not invoke checkout, a
scanner, the managed portfolio or any live consumer.

Separate scenarios exercise archived/deleted owners and interruption
before settings publication and after settings publication but before
registry completion. Explicitly authorized recovery uses a new
synthetic discovery dispatch and preserves the original UUID, allocated
name and any valid settings edits. All external evidence and authority
collaborators are synthetic. No actual forge, DefectDojo, scanner,
distributed storage, or Jenkins compatibility follows from these
offline tests. Live onboarding belongs to Feature 10; empirical
acceptance is separate.

## Immutable discovery inventory

[ADR-128](adr/ADR-128-establish-immutable-run-specific-discovery-inventory.md) defines protected immutable attempt-specific
inventory publication. See the [inventory contract](discovery-inventory.md).
Checkpoint and integrated run outcome remain separate.

[ADR-130](adr/ADR-130-establish-managed-discovery-and-independent-scan-planning.md) composes these boundaries in
[managed discovery and independent scan planning](managed-discovery.md).
