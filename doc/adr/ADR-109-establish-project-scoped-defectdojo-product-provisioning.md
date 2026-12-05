# ADR-109: Establish Project-Scoped DefectDojo Product Provisioning

Date: 2026-12-04

## Status

Accepted

## Context

Task #170 creates a native Product only for an eligible registered
project and persists the verified association. ADR-093 expressly leaves
shared Product/Engagement coordination to a later decision. The existing
stream checkpoint and lock identify analyzer-specific artifact work;
a Product is shared across streams and can exist independently of an
artifact generation. ADR-074 prohibits holding the global registry lock
across external work. ADR-107 and ADR-108 constrain the candidate
DefectDojo 3.5.400 request and observation semantics.

## Decision Drivers

- Serialize participating first-create attempts across all analyzer streams
  and runs targeting one project and destination instance.
- Persist durable intent before a possible remote mutation and preserve
  ambiguity across interruption and registry publication failures.
- Keep registry uniqueness, current eligibility and exact remote
  authorization independent; avoid name-only adoption and blind retry.

## Decision

Extend ADR-066 LockKey with destination-project, components consumer
instance and project UUID. Retain the existing hash encoding and all
other scopes. Acquire this lock before any brief registry transaction,
and hold through intent, remote requests, registry publication, outcome
and normal release. Never acquire it while holding registry or
run-allocation coordination. Future shared context and explicit adoption
work must honor this lock and unresolved Product intent. Cross-deployment
and noncooperating remote administrator races are not fenced. No global
registry lock spans external I/O.

Use the existing protected canonical record publication/readback helpers
for a permanent project-level intent record in runs/, named
product-provision-<scope hash>.json. Scope includes deployment, storage,
consumer instance and project UUID. This is not per-run disposable data;
preserve it across run retention, backup and recovery. The record schema
contains schema_version 1, exact scope, state, intent and native_id.
Explicitly initialize ready with null intent and native ID only after
current eligible registration, unique current name reservation, no
existing/retired Product binding and independently authorized proof of
a genuinely new operation scope. Missing or corrupt state is not
permission to initialize or recreate history.

Use one first-create attempt with a fresh UUID, current request ID,
source binding, exact allocated name and selected native Product Type
ID and name. Publish running intent and verify readback before a possible
POST. Preserve that intent in no_effect, indeterminate or confirmed
outcomes. The existing stream-specific ADR-093 wrapper is not reused
with fictitious analyzer or artifact identities; its durable-before-
mutation, current authorization, conservative outcome and no-blind-retry
principles govern this shared boundary. No automatic reset or retry
interface is introduced. Running (including process interruption),
indeterminate and no_effect records block further creation pending
separately governed reconciliation. Confirmed requires the corresponding
persisted native binding; a discrepancy is not permission to recreate.
A known local no-effect denial after intent publication is recorded as
such, but remains terminal for this initial one-attempt interface.

Compose ADR-074's current eligibility check within short coordinated
registry reads. Require current active source/project/instance authority
and exactly one nonhistorical name reservation owned by that project.
The trusted caller supplies independently established 3.5.400 version,
Product Type ID and configured name, current source/policy evidence,
and independent current create authorization including sufficient
provider visibility, name syntax and collation. These are substantive
preconditions; a filtered absence alone cannot establish them. Verify
the Product Type detail before using its native ID; do not create a Type.

For a bound Product, verify its exact ID and parent with ADR-108.
Return a verified existing binding without mutation; missing or
inconsistent bound objects remain unresolved. For unbound creation,
reject any prior Product reservation or partial current context/stream
association in this instance. Exhaust the exact-name occupancy query
under the project lock and require missing. Recheck exact registry
record and authority before intent and immediately after intent
publication, before POST. Use a separately authorized exact-target
DefectDojoClient for each request. The client factory must independently
bind current destination, scoped credential, method, path and exact
fields (including bounded pagination for list requests); a response ID
does not automatically authorize a new detail GET.

Submit exactly one JSON POST products/ with reserved name, fixed
nonsecret description and validated prod_type. Require the observed
HTTP 201 and exact returned name, numeric ID and parent. Independently
retrieve products/<id>/ and corroborate all three fields. Reenter
registry coordination, recheck current eligibility, exact prior record,
all historical/current native reservations and create authority; append
only the verified ConsumerBinding through RegistryMutation.update.
After verified registry publication and normal release, write confirmed
intent with native ID. Do not claim an atomic remote/local transaction.

Ordinary errors after possible submission, malformed or unexpected
responses, readback failure, revoked authority or local publication
failure become indeterminate; HTTP rejection alone is not no effect.
If the outcome cannot be persisted, report incomplete and inspect
durable state. A prior running record remains sufficient to block
another create. Never retry a possibly published state, compensate by
deleting a Product, or infer remote rollback. Raw responses, provider
errors and credentials are never stored. No operation silently adopts
a same-name object or replaces an existing binding.

## Considered Alternatives

- Use a stream lock or synthetic scanner identity: rejected because
  independent analyzer streams share one Product and artifact evidence
  is not necessarily available for context provisioning.
- Hold the registry lock across HTTP: rejected by ADR-074.
- Treat name lookup as proof of ownership or successful POST as
  confirmation: rejected by ADR-023 and ADR-027.
- Automatically clear pending intent after an error: rejected because
  process and network failures do not establish remote effects.

## Consequences

Participating attempts serialize at project scope while unrelated
registry work can proceed. Durable intent blocks repeated creates even
across runs and after a failed registry publication. Local recovery
can require intervention; no exact-once guarantee or production
qualification is established. Tests use local storage and synthetic
HTTPS responses with current eligibility collaborators.

## Compatibility and Migration

Existing lock filenames, registry, stream checkpoints and configuration
formats remain unchanged. The new project intent requires explicit
first-use initialization and retention. Missing history for an existing
scope must not be reset. Later adoption, Engagement provisioning and
reconciliation must compose the shared boundary; this task exposes no
operational CLI or automatic phase scheduling.

## Open Questions and Follow-Ups

- Qualify actual provider visibility, name collation, permissions,
  shared-storage locking and recovery before production use.
- Establish explicit shared-intent reconciliation, including known
  no-effect retry policy, in separately reviewed work.
- Implement explicit adoption and recurring Engagement provisioning
  without bypassing the shared lock or unresolved intent.

## Related Decisions

- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
