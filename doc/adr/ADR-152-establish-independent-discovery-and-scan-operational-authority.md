# ADR-152: Establish Independent Discovery and Scan Operational Authority

Date: 2026-12-05

## Status

Accepted

## Context

Task #408 supplies a concrete protected selection and credential boundary
for #409 (discovery runtime) and #410 (scan runtime). ADR-147–149 govern
named consumption, not forge or scanner execution. ADR-080/081,
ADR-120–123 and ADR-124/126–130 require independent authority beyond
configuration and original run provenance.

## Decision

Select one explicit PhaseScope (deployment, storage, registry, run,
discovery or scan, and independently retained original header digest).
Only new discovery can select a null header digest, with separately
issued new-run and checkpoint audits. Select one independent protected
authority file and exact raw digest, plus independently protected
digest-named issuer records. The authority itself pins the full
selection; no candidate plan or preflight policy supplies authority.
Require closed version-one JSON, independent issuer identities, scoped
structured observations and source record identifiers, current UTC
validity and expiry no later than authority expiry, with the ADR-148
24-hour maximum. Require complete operation, coverage, installation,
protection and phase-policy records. Require external supervisor
control identities for ownership, retention, egress, deadlines,
installation, containment, former writers and phase-specific controls.
These are authenticated administrative observations inside the
independently trusted operator boundary, not measured external
conditions. Withdraw authority on any change; no automatic renewal.

Corroborate actual protected local storage and registry identity,
exact current resolved deployment and inert installed plugin content,
trusted private control and workspace roots, original header and
selected checkpoint bytes. For new discovery observe absence of the
explicit run path, not a proof of no prior effect; existing discovery
selects only exact pending version-three checkpoint or separately
audited exclusive creation. The startup inspection uses the existing
protected stable-read helpers without acquiring new mutation locks
or creating lock files, under independently enforced stable startup
ownership. Runtime must repeat governed coordinated observations
before mutation. No implicit recovery.

Discovery covers every currently enabled, potentially admitted
configured forge/account/namespace, with exact integration settings
digest and reference-to-variable binding. A trusted dispatcher
correlates real response observations, and the authority permits
retention only for a used exact scope and validated current repository
policy. Unknown native IDs are not known in advance and are not a
checkout grant. For registration require independent full bootstrap
mapping, explicit new registration/metadata policy, separately selected
pending recovery audits and complete applicable destination occupancy
observations. Each independently authenticated, current destination
inventory supplies actual observed occupied names and a visibility
record; the operator must establish complete visibility, equivalence
and exclusion of competing mutation, withdrawing authority on change.
No consumer credential or destination write is granted. Runtime
#409 must implement the existing name-allocation/registration ports
and reject unsupported/insufficient occupancy; never turn the absence
of an inventory row alone into ownership or first-use evidence.

Scan selects exact original terminal managed discovery checkpoint and
immutable inventory digest, one named scanner and plugin, resource
budget, private workspace and explicit local Docker paths. Cover every
original eligible candidate exactly once, including explicit blocked,
excluded and confirmed-complete selections, never omit an obligation
or silently substitute a revision. Each selection pins original
candidate, current UUID project document, current effective policy
and checkpoint. For actual work select exact original access,
fresh explicit generation, complete analyzer inventory, independently
observed image digest/local ID/version and YAML digest, and distinct
audits for new checkpoint/order/report parent or reconciled retry.
Verify local settings, YAML and runtime path types without invoking
Docker; actual image inspection, original/current candidate admission,
native checkout, coordinated initialization and report publication
remain in #410. No record absence or audit ID alone proves no prior
effect. Block unresolved or unsupported retry states.

Use the existing OperationContext and CredentialGrant, exact
configured implementation and parsed forge request, actual durable
running intent and current authority. Issue at most one grant per
selected namespace discovery or project checkout within the
invocation. Checkout must match original admitted reference, source,
revision, current registry and effective project policy, selected
running generation and private fresh workspace. Latch each grant
before retrieving one credential through a new exact
EnvironmentCredentialProvider, recheck current authority and intent
before and after lookup; no ambient enumeration, fallback, credential
cache, unrelated or scanner grant. The trusted native runner must
invoke exactly that authorized request; this is not a malicious-code
sandbox or continuous fencing. Credential values are not retained by
this boundary. Grant withdrawal or mismatch denies lookup.

## Alternatives

- Reuse a consumer or preflight grant: rejected as cross-phase authority.
- Treat static configuration, file protection or a digest as proof of
  external conditions: rejected; independent provenance, ongoing
  supervision and actual runtime observations are distinct requirements.
- Infer scan coverage from supplied jobs or discover latest revision:
  rejected because original inventory and revision must remain exact.
- Run discovery, initialize storage or inspect the daemon during
  authority selection: rejected to preserve the read-only boundary.

## Consequences

Independent discovery and scan runtime composition can use one
explicit protected administrative selection and scoped forge provider.
External supervisor and issuer trust are deployment prerequisites.
The boundary does not execute either phase or establish live provider
or Docker qualification. Runtime composition, actual coordinated
allocation, observation of image identity, safe results and CLI are
separate tasks.

## Compatibility

No changes to existing consumer authority, persisted run/checkpoint,
plugin protocol, or credential schemas. The independent phase
authority and issuer record contracts are version one.

## Related Decisions

- [ADR-080](ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
- [ADR-120](ADR-120-establish-exact-revision-scan-composition.md)
- [ADR-123](ADR-123-establish-bounded-managed-scan-portfolio-integration.md)
- [ADR-124](ADR-124-establish-coordinated-project-name-allocation.md)
- [ADR-126](ADR-126-establish-recoverable-project-registration-and-settings-initialization.md)
- [ADR-130](ADR-130-establish-managed-discovery-and-independent-scan-planning.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
