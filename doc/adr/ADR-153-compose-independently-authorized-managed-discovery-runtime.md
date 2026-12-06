# ADR-153: Compose Independently Authorized Managed Discovery Runtime

Date: 2026-12-05

## Status

Accepted

## Context

Task #409 composes the actual managed discovery phase using the independent
authority and issuer records established by ADR-152. ADR-130 owns durable
dispatch, registration, inventory preparation and terminal verification.
ADR-124/126/127 require separately authorized current destination occupancy,
complete bootstrap claims, current source admission and exact initialization.
Configuration, an uncorroborated plan, file absence or a used credential
alone cannot authorize any of these effects.

## Decision

Expose DiscoveryRuntime over one explicitly selected discovery PhaseScope,
independently pinned protected authority and issuer directory, trusted
current resolved deployment and UUID settings loaders, actual configuration
base directory, independent storage identity, integration schema validator,
live keyed environment and UTC clock. Selection is read-only. Capture
actual resolved deployment settings and installed plugin identity. Create
only the explicitly selected new run through RunStore, with the canonical
discovery/scan/consume original phase declaration and pending inventory.
The latter two declarations preserve original downstream provenance and
confer no authority to execute other phases. For an existing run require
the exact original configuration snapshot and explicit pending checkpoint
selection, never infer the latest run or retry terminal or uncertain work.

Compose ManagedDiscovery with PhaseAuthority's actual one-use scoped
discovery grants and correlated response admission. Retain canonical
original admitted rows by exact stable source and operation context,
then check those rows again during reconciliation. Require independently
selected new registration and metadata bounds; a denied new or changed
identity is withheld as incomplete. Reuse original policy exclusions and
consolidation; do not invent source evidence or alternate access. Existing
inactive owners and established settings remain governed by ADR-126/127.

Build complete NameClaim values from the independently pinned bootstrap
document, including declarations outside the observed batch. Build only the
selected applicable destination occupancy ports from the independently
issued complete occupancy inventories. Each port receives the exact
candidate just authorized under the current allocation snapshot, rechecks
current selection and matching consumer instance configuration and consumes
that local candidate admission. Use the existing ASCII-insensitive occupied
name comparison. The initial operational composition accepts portable
ASCII candidate names beginning with a letter or digit and containing only
letters, digits, periods, underscores or hyphens, at most 255 characters.
Reject other explicit names rather than normalize, truncate or assert
unsupported destination syntax. The external issuer must establish that
the complete inventory, collation and accepted candidate syntax are
appropriate for each selected destination and competing remote mutation
is excluded. Unsupported or uncertain occupancy denies allocation; no
consumer credential or native query is used in this independent phase.
The two observations required by ADR-124 reread current protected authority
and use that independently issued occupancy, not a fabricated live query.
These are not remote reservations.

Let ADR-126 perform actual UUID/name reservation, pending publication,
exclusive settings creation and verified completion. Distinguish the exact
fresh reservation in this invocation, established active settings and
explicitly selected original pending record recovery. Validate current
registry identity, exact source, selected candidate, complete claims and
destination set at the appropriate callbacks. Missing established settings
or ambiguous prior effects stop; do not infer permission to recreate.
No destination creation, adoption, rename or deletion.

Require complete expected configured coverage and actual coordinated
registry evidence before and after reconciliation. Obtain current actual
UUID settings and trusted effective project resolution, re-read the same
settings, and pin their canonical values for this invocation. Before
inventory publication, verify the exact durable running/prepared digest
and selected original pending/started history through a distinct
PhaseAuthority guard. Recheck the actual final registry snapshot, exact
coverage, observed availability and every retained eligible original
source, access reference, credential reference and current project policy.
The running grant guard remains restricted to started intent; preparation
does not issue any grant. Recheck current authority around retention.
Use ManagedDiscovery's existing immutable publication and verified terminal
history; normal incomplete work remains failure with independently admitted
inventory, unresolved effects remain inspectable and never implicitly retry.

## Alternatives

- Use static configuration or an unconditional approval callback: rejected
  because neither supplies independent operation or retention authority.
- Issue consumer credentials for allocation: rejected in this phase;
  separately issued complete current occupancy is the selected read-only
  alternative. Native queries and provider qualification are separate.
- Treat an absent settings file as permission to create: rejected by ADR-126.
- Reuse the started-intent observation guard during prepared publication:
  rejected because it would either deny valid preparation or weaken the
  credential boundary. Use a separate prepared-inventory guard.
- Infer another phase or recover uncertain intent automatically: rejected
  because exact independent authorization and reconciliation are required.

## Consequences

Independent discovery can produce a verified original inventory and
checkpoint through the existing durable boundaries without granting
checkout, scanner, consumer or recovery work. Repeated current protected
observations trade execution cost for inspectability. The issuer and
supervisor remain trusted prerequisites; local checks do not measure
external fencing, visibility, deadlines, retention exclusion or former
writer quiescence. No live provider, shared-storage or production
qualification follows from synthetic fixtures.

## Compatibility

No persisted schema, plugin protocol or credential contract changes.
Existing run and checkpoint readers retain their exact contracts. The
runtime is an application boundary; CLI and original-inventory scanning
remain separate tasks. The portable name subset is an operational
restriction, not a modification of the general bootstrap schema.

## Verification

Use protected temporary local storage, actual synthetic executable forge
dispatch, independently pinned fictional issuer observations and real
registry/checkpoint/inventory publication. Exercise new and exact pending
run selection, complete and partial results, actual registration and
retained identity, name conflicts and revoked occupancy, denied or
conflicting observations, missing established settings, changed project
settings and withdrawn authority. Verify exact keyed forge access and
durable references. Offline tests do not establish live qualification.

## Related Decisions

- [ADR-080](ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
- [ADR-081](ADR-081-enforce-discovery-restrictions-before-inventory-admission.md)
- [ADR-082](ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
- [ADR-084](ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-124](ADR-124-establish-coordinated-project-name-allocation.md)
- [ADR-126](ADR-126-establish-recoverable-project-registration-and-settings-initialization.md)
- [ADR-127](ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-129](ADR-129-establish-version-three-discovery-checkpoint-evidence.md)
- [ADR-130](ADR-130-establish-managed-discovery-and-independent-scan-planning.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
