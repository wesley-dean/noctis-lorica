# ADR-124: Establish Coordinated Project Name Allocation

Date: 2026-12-04

## Status

Accepted

## Context

Task #128 composes the pure ADR-063 candidate policy, complete ADR-069
historical reservations, ADR-067 single-record mutation and ADR-108
read-only destination occupancy. ADR-014 requires deterministic allocation
and protects explicit requests. ADR-074 prohibits external work under
global registry coordination; ADR-109 rechecks destination occupancy
before a separately authorized Product creation. A name is not identity.
The independently observed POC C evidence did not qualify destination
collation, complete visibility, pagination or competing administrators.

## Decision Drivers

- Reserve readable names once, including historical and tombstoned claims.
- Serialize participating allocators without blocking unrelated registry
  work across remote I/O.
- Keep current source admission and destination authority independent.
- Distinguish a local reservation from remote ownership and a filtered
  absence from globally qualified availability.
- Avoid new mutable reservation indexes or multi-file transaction claims.

## Decision

Extend the ADR-066 lock vocabulary with a deployment-wide name-allocation
scope with no components. Retain the existing version-one lock filename
encoding. Acquire this lock before any short registry transaction; never
acquire it while holding registry, run-allocation, report-run, destination
project or destination stream coordination. Hold the allocation lock across
the submitted batch, read-only destination observations, local reservation
and normal release. All participating new-name allocation entry points must
use this boundary; low-level registry registration remains a persistence
port, not an independent allocation entry point. Future explicit name
reconciliation must coordinate with allocation and preserve this lock order
or conservatively reject stale allocation evidence.

Expose an immutable batch of independently admitted source binding and
observed metadata pairs, each with explicitly selected consumer occupancy
ports. Reject duplicate source keys and duplicate consumer instance keys.
Sort sources by exact forge installation ID and opaque native ID using
Python string ordering, not account, repository path, discovery arrival,
or numeric conversion. Sort destination reads by instance ID. Ordering
is deterministic within the submitted batch, not a global scheduling
guarantee across independently arriving invocations. Independent invocations
serialize at lock acquisition; no queue or priority guarantee is introduced.

Trusted composition supplies all validated bootstrap preferred-name claims,
including sources outside the batch, and independently verifies their
current completeness and provenance. Reject duplicate claim identities.
Already registered or historically reserved sources do not hold new
bootstrap claims. Preserve the exact current assignment for any existing
source, including inactive or deleted records; do not call destination
lookup for retained assignments. This is a registry observation, not
reactivation, authorization for work or name reconciliation. Reject
historically reserved source reuse. UUID-specific reconciliation remains
task #126, and project settings creation/recovery remains task #136.

For a new source, obtain the complete observed inventory under a brief
registry read scope. Use every current and retired allocated name plus
all other pending explicit claims in the existing ASCII-case-insensitive
candidate policy. An explicit name is tried only as declared and cannot
be suffixed. Automatic allocation tries the base then first-free numeric
suffixes, adding positively occupied remote candidates to the temporary
local occupied collection. No remote observation is a binding.

Require at least one explicitly selected applicable consumer for new
allocation. The trusted caller must independently establish the complete
required destination set, current source admission, exact read authority
and adequate provider visibility, syntax and destination equivalence
(including local and pending reservations). Require a trusted bounded
local authorizer returning exactly True for each candidate observation
and again at reservation. It receives the exact request, candidate,
claims and coordinated starting/current snapshot; it must not perform
remote I/O, acquire nested locks, or treat a filtered absence as proof of
those independent preconditions. A separately scoped consumer read port
owns last-mile method, destination, credential, name filter, pagination
and per-request authority. The existing DefectDojoLookup.product_occupancy
or a trusted scoped per-query wrapper satisfies the observation shape;
the application use case does not import the concrete adapter.

Perform all destination reads outside registry coordination. Missing
and occupied are the only usable name observations, and neither may
contain a binding or an ambiguity reason. An unrelated remote match is
occupied. Bound, ambiguous, malformed, incomplete or failed observations
require reconciliation, even if another destination was occupied.
A denied candidate does not authorize choosing a different one. For
an explicit occupied candidate fail without suffixing. For an automatic
occupied candidate continue in first-free order, with at most 128
distinct remote candidates per source and at most 128 selected consumer
instances per request. Bound submitted requests and claims by the existing
registry count limit; the trusted caller separately supplies whole-operation
deadline and transport bounds.

Reobserve the selected missing candidate across all selected destinations
immediately before the local reservation scope. A changed occupied result
or any ambiguity stops rather than silently suffixing again. Reenter
registry coordination, compare the complete starting record tuple and
observed byte lengths, revalidate current independent authority, and invoke
the existing mutation register operation exactly once. Reject observable
local changes rather than reusing stale evidence; this includes unrelated
changes and is intentionally conservative. Each successful record publishes
its own immutable UUID, exact assigned name and empty consumer bindings
through the existing registry writer. The next batch member sees that
durable reservation. A retained owner is returned unchanged without
mutation. Normal exit from both lock scopes is required for returned success.

The allocation is a local durable reservation, not a distributed lock,
remote name reservation or proof of provider-wide availability. External
state can change after either observation. Provisioning must recheck the
actual occupied name and independently current authority under ADR-109;
do not adopt, create, rename, merge or delete destination objects here.
No automatic retry, rollback or compensating deletion. A failure stops
the batch; earlier individually committed records may remain durable.
Reconcile observed storage after uncertain publication or lock release;
do not assume failure implies no effect. No second persistent index,
registry schema, configuration schema, plugin wire change or CLI is added.

## Considered Alternatives

- Hold the global registry lock during remote pagination: rejected by
  ADR-074 and because it blocks unrelated registry work without freezing
  the destination.
- Use only an unlocked snapshot and final uniqueness check: rejected
  because participating allocators would repeatedly compete on stale
  candidates, and the first-free batch policy would be harder to reason
  about. A separate allocation lock with final full-snapshot comparison
  preserves both local serialization and short registry lock scopes.
- Treat filtered absence, a matching name or a returned native ID as
  ownership: rejected by ADR-014, ADR-027 and ADR-108.
- Automatically retry changed occupancy or stale publication evidence:
  rejected to preserve a clear reconciliation boundary and avoid
  unbounded lookups.
- Persist provisional claims in a separate mutable index or atomically
  commit an entire batch: rejected because the existing project record
  is the local reservation authority and has single-record publication.
- Use discovery arrival order or UUID-generated suffixes: rejected
  because they do not preserve the stable input ordering and readable
  first-free selection required by ADR-014.

## Consequences

Name allocation can progress without holding the registry lock across
network operations. Deterministic batches retain explicit and historical
reservations and never create a consumer association. Extra observations
and a deployment-wide allocation lock trade throughput for inspectability;
a stale unrelated registry update can conservatively stop a batch. Local
tests can exercise real filesystem lock and registry publication boundaries
with synthetic destination observations. No shared-storage fencing,
provider-wide snapshot or operational compatibility is established.

## Compatibility and Migration

Existing locks retain their filenames and schemas; name-allocation is
a new independent scope. Existing records, names and historical values
are unchanged. All participating new allocation callers must compose
this boundary before operational use. No new persistent reservation
format or migration is required. Preserve the protected lock directory
and qualify the added scope on shared storage before consequential use.

## Verification and Follow-Ups

- Exercise remote base plus historical suffix, stable ordering, competing
  local invocations, pending claims, explicit conflicts, ambiguous/failed
  lookups, changed occupancy and registry snapshots, authority revocation
  and prior assignment preservation with local fixtures.
- Qualify actual destination visibility, syntax, collation and pagination
  using separately authorized evidence; POC C did not establish these.
- POC D must qualify cross-runner coordination and recovery; local lock
  tests cannot prove distributed exclusion or fencing.
- Task #126 owns audited name reconciliation; #136 owns recoverable
  UUID-keyed settings initialization and #148 owns discovery composition.
- Keep actual destination creation and association under ADR-109 and
  ADR-110. Story acceptance and production readiness remain separate.

## Related Decisions

- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-062](ADR-062-establish-explicit-preferred-name-resolution.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-069](ADR-069-establish-historical-reservation-queries.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
