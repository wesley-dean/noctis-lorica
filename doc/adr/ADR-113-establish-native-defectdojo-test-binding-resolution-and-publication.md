# ADR-113: Establish Native DefectDojo Test Binding Resolution and Publication

Date: 2026-12-04

## Status

Accepted

## Context

Task #174 establishes native Test identity resolution and binding
publication before the separate SARIF delivery implementation.
ADR-027 requires one stable Test per analyzer stream. ADR-107
establishes observed completion and parser evidence; ADR-112 supplies
exact stream identities and candidate titles. ADR-109 through ADR-111
establish shared destination context and durable intent.

## Decision Drivers

- Preserve existing native Test identity across title changes.
- Independently verify Product, Engagement and analyzer association.
- Publish only independently confirmed new Test associations.
- Serialize initial title occupancy and creation across analyzer streams.
- Preserve uncertainty if remote or local publication is incomplete.

## Decision

Compose TestBindings with the trusted EngagementProvisioner, a current
independent stream authorizer and a same-storage CheckpointStore.
Require exact import or replay ProjectWork and StreamKey, selected
Product Type identity and name, and independently complete relevant
MegaLinter inventory. Current authority must establish implementation,
configuration scope, provider visibility, title syntax and collation,
generation, artifact and destination authorization. A plan alone is
not proof of those conditions.

Hold the shared destination-project lock before acquiring the exact
destination-stream lock, including initial title occupancy, possible
submission, verification, registry publication and checkpoint outcome.
Use TestBindings.project_lock outside RemoteOperation.execute, which
owns the stream lock, or acquire the stream lock inside project_lock
for standalone resolution. The locked methods require both locks to
be held by trusted composition; they cannot attest lock ownership.
Never acquire the project lock under a stream lock or acquire either
under registry or run-allocation. Acquire registry and run-allocation
only for independent short local transactions. No global registry
lock spans HTTP. Participating consumer operations serialize per project
at this boundary; distinct projects remain independently coordinated.
ADR-093 and ADR-094 retain ownership of durable attempt and ordering
semantics.

Require resolved Product and Engagement intent matching current
registry associations. Revalidate current eligibility and authority.
Retrieve the selected Product Type, native Product and native
Engagement through separately authorized exact GETs and verify the
existing parent and context policy contracts. No stale local binding
alone establishes remote continuity.

Resolve existing Test associations by the exact registry slot and
native ID, never title. Verify native ID, Engagement parent, bounded
current title, positive native Test Type ID and observed SARIF parser
name and scan type. The initial 3.5.400 candidate parser labels are
the exact POC C Semgrep OSS and Trivy labels; native Test Type
numbers are instance-specific and not hardcoded. Other analyzers,
including Trivy SBOM, are not qualified by naming support. A bound
Test may be renamed; incompatible identity, unavailable evidence or
changed authorization requires reconciliation. Do not recreate it.

For unbound streams, require collision-free candidates under ADR-112
and inclusion of all current and historical registry stream slots in
the independently complete inventory. A retired matching slot blocks
creation. Exhaust the exact scoped tests/ query with engagement and
title. Any nonempty list, including a single match, blocks creation;
incomplete or malformed observations remain indeterminate. A complete
empty observation is only missing, not authorization to create.
Legacy/renamed labels, cross-implementation occupancy and provider
collation require independent authority and evidence; no implicit
adoption or suffixing is introduced.

Use the existing RemoteOperation wrapper for initial imports. The
independent semantic verifier establishes ADR-107 completion, exact
artifact and attempt correlation, native parent/stream IDs and
unique import-history identity. Use the durable attempt UUID as the
initial import build_id, rather than inventing another unrecorded
correlation key. The binding component does not execute imports or
independently establish completion. It requires a confirmed
RemoteAssessment containing exact Product, Engagement and newly
created Test native IDs and a canonical positive decimal history ID.
Reread the exact running consume_sarif checkpoint and require its
current original bindings to match the verified parents with no
existing stream ID. Independently retrieve Test details, including
exact initial title and build_id matching the persisted attempt UUID.
These checks are additional correlation evidence, not a substitute
for the independent semantic verifier.

Inside short registry coordination, recheck unchanged record,
current authority, parent associations and complete native reservations
including retired and deleted records. Append only the verified
stream binding; do not replace existing IDs or history. Return the
original confirmed assessment only after the protected writer
publishes, verifies and releases normally. The caller must return
that assessment to RemoteOperation without additional mutation.
An interrupted or failed registry publication, invalid assessment,
or failure to persist checkpoint success must remain indeterminate
or running; preserve the original stream ordering pointer. A durable
binding alone cannot clear that ambiguity. Never blindly repeat or
compensate. No mutation or reconciliation command is added.

## Considered Alternatives

- Adopt by title: rejected because display labels are not ownership.
- Verify only a Test ID: rejected because parent and parser mismatch
  could combine distinct analyzer streams.
- Publish a new binding before confirmed import: rejected because
  accepted requests can remain incomplete or ambiguous.
- Report checkpoint success before binding publication: rejected
  because it can advance delivery ordering without a durable identity.
- Use only independent stream locks for title occupancy: rejected
  because distinct streams may contend for one shared title.

## Consequences

Test identity resolution and confirmed local binding publication are
available to later delivery work. Project-level coordination reduces
parallelism within one destination/project but preserves independent
projects. The scope is bounded to observed parser identity evidence;
it does not qualify positive Semgrep or arbitrary SARIF. Production
completion verification, initial import, remote reconciliation and
shared-storage qualification remain separate.

## Compatibility and Migration

No registry, manifest, checkpoint or lock encoding changes. Existing
native IDs and historical reservations remain intact. The initial
import build_id convention uses the already persisted attempt UUID.
Older code without this contract is not a qualified composition.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-093](ADR-093-establish-durable-remote-operation-intent.md)
- [ADR-094](ADR-094-establish-durable-generation-and-destination-stream-ordering.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-111](ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md)
- [ADR-112](ADR-112-establish-stable-analyzer-stream-identity-and-test-titles.md)
