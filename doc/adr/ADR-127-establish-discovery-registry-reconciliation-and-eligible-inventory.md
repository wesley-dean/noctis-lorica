# ADR-127: Establish Discovery Registry Reconciliation and Eligible Inventory

Date: 2026-12-05

## Status

Accepted

## Context

Task #148 integrates ADR-082 consistent admitted observations, ADR-084
expected account coverage, ADR-073 authorized metadata reconciliation,
ADR-124 allocation and ADR-126 managed registration. ADR-026 preserves
independent valid work while treating incomplete required work as failure.
A repository can change paths, disappear from discovery, be recreated
under a different native ID, or be excluded by current project policy.
None of these observations authorize implicit deletion, restoration,
migration, name change, consumer adoption or checkout.

## Decision Drivers

- Preserve stable native identity and immutable UUID and name assignments.
- Reuse existing registration and metadata mutation rather than introducing
  another persistence path.
- Distinguish source observation, optional planning eligibility and
  downstream consequential authorization.
- Retain incomplete scope and source-local failure evidence without
  disclosing rejected repository metadata.
- Stop on uncertain shared state; preserve existing settings and history.

## Decision

Expose an application-owned reconcile_discovery use case for one trusted
admitted dispatch and its original validated configuration, independently
selected initialized storage and registry, complete bootstrap claims,
current validated deployment/effective project settings, explicit new
source destination selection and independent authorization collaborators.
Use summarize_discovery_coverage for expected configured scope accounting
and consolidate_discovery for deterministic consistent identity groups.
Missing expected attempts remain incomplete even when all returned
attempts completed. Do not reconstruct page evidence or conflict
alternatives. Bound candidate count by the existing registry project limit.

Require independent inventory-retention authority for the complete
coordinated registry and coverage before processing and at final
observation. This is protected administrative evidence, not permission
to publish elsewhere. For each consolidated source, use fresh deployment
configuration, exact original access references and independent current
source observation/retention authority. Do not derive additional access
from configuration or names. Expected declared exclusions are distinct
from scope mismatch, invalid evidence and independent denial. Retain
independently permitted references when another reference fails, and
record fixed aggregate incomplete evidence. A denied identity is not
returned as a rejected source row. Configuration or authority callbacks
do not perform network operations or acquire locks inside registry scopes.

Match by stable installation/native ID only, in consolidation order.
An observed current inactive owner is retained unchanged and excluded
from optional work; a historical source reservation without a current
owner is a conflict, not an alias. For active or unseen admitted sources
compose register_project with exact source metadata and explicit occupancy
ports only for unseen sources. Recheck current source authority in the
allocation and initialization callbacks in addition to their independent
existing authority checks. New registration reserves the UUID/name and
pending obligation, creates inherited settings exclusively and completes
under ADR-126. For known active records validate existing settings or
explicitly reconcile pending state without replacing settings. Do not
invoke recovery for inactive owners or missing established state.

Local pure naming conflicts and a definite explicit unrelated remote-name
occupancy before reservation are source-local failures. Identify the
latter with a dedicated subtype of the existing coordinated name error;
no message-text inference. Continue other consistent independently safe
sources. Other allocation ambiguity, changed local state, initialization,
publication or coordination failures propagate because this boundary does
not establish their independence or safe recovery. Never swallow an
uncertain publication as an ordinary exclusion, roll back previous work,
or implicitly retry. Prior durable effects may remain when the operation
raises. Broader failure and durable outcome integration belongs to #151.

After successful registration or existing-settings validation, recheck
the exact current owner and source observation authority. Compose
reconcile_source with an independently currently permitted original
discovery context; deterministic selection for metadata is not credential
preference. Authorize only against the exact expected owner, and retain
all nonmetadata fields. A matching path with another native ID is a new
source; metadata changes do not change the allocated name. If an existing
owner changes unexpectedly, stop rather than switch UUID or reapply stale
evidence.

Evaluate final optional planning eligibility from independently current
effective project settings (resolved against valid UUID settings), active
lifecycle, completed managed initialization or validated legacy settings,
and current source authority. An explicitly disabled effective forge
instance or expected project policy exclusion is not required work.
A known empty source is inapplicable for checkout; unresolved revision
is incomplete. Only resolved sources with at least one independently
permitted original reference become eligible planning candidates.
Recheck retained exact owners, current effective policy and source
authority at final coordinated inventory observation. A candidate is
not ProjectWork, checkout selection, a credential grant or authorization
for any subsequent operation. ADR-083 and ADR-074 remain mandatory at
actual use.

Return deployment identity, original expected-scope coverage, consolidation
completion, eligible project/normalized source pairs, run-relative
availability for current registry identities, and fixed sorted aggregate
exclusion/failure counts. Counts describe observations and decisions,
not necessarily unique projects. Availability is observed for an admitted
current source identity and unknown otherwise (including absent,
conflicting or denied discovery). This is historical run-relative
evidence, not a fresh probe, proof of accessibility, or deletion signal.
Never mutate absent or conflicting identities, including after complete
empty enumeration. Inventory complete requires complete coverage and
consolidation and no reconciliation failures; it is not a downstream
run success or security posture result. No new durable inventory,
configuration, registry, plugin or CLI schema is introduced.

## Considered Alternatives

- Match by path or remote Product name: rejected by ADR-012 and ADR-014.
- Treat an absent repository after complete or incomplete enumeration as
  deleted or inaccessible: rejected because visibility and authorization
  can change independently of existence.
- Generate settings for a known owner with missing configuration:
  rejected by ADR-065 and ADR-126; missing established state is not
  proof of incomplete onboarding.
- Hold the registry lock across the full dispatch or occupancy calls:
  rejected by ADR-074 and ADR-124.
- Treat every exception as a local failure and continue: rejected because
  uncertain publication or shared integrity could affect later work.
- Return a checkout grant or use account ordering as permission:
  rejected because access evidence is not actual current authority.

## Consequences

Discovery can produce a normalized planning inventory using the actual
local registry and registration contracts while preserving existing
identity and settings. Independently safe work remains available after
incomplete account enumeration, conflict or definite name collision.
The conservative stop boundary may withhold otherwise safe work when
failure independence is not established. Current effective configuration,
retention authority and protected layout must be supplied by trusted
composition; these are not inferred from observations.

## Compatibility and Migration

Existing storage and wire schemas remain unchanged. The new in-memory
inventory is not a persistent format and does not replace prior run
coverage. No bulk migration or new credential access is introduced.

## Verification and Follow-Ups

- Exercise new registration, rename/recreation, preserved edits, inactive
  and absent owners, partial/missing scopes, naming conflicts, revoked
  authority, disabled projects, empty/unresolved sources, conflicting
  observations and shared failure propagation with local fixtures.
- Task #137 owns the complete zero-touch scenario; #151 owns durable
  inventory, failure aggregation and run outcome integration.
- Qualify representative live forge access, remote naming visibility,
  actual storage coordination and recovery separately. No operational
  or story acceptance follows from synthetic tests alone.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-015](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-073](ADR-073-establish-authorized-source-metadata-reconciliation.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-082](ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
- [ADR-083](ADR-083-select-current-authorized-checkout-access-deterministically.md)
- [ADR-084](ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
- [ADR-124](ADR-124-establish-coordinated-project-name-allocation.md)
- [ADR-126](ADR-126-establish-recoverable-project-registration-and-settings-initialization.md)
