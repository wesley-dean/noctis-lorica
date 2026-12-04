# ADR-074: Establish Current Project Work Eligibility Guard

Date: 2026-12-04

## Status

Accepted

## Context

ADR-013 restricts routine work to active projects. ADR-024 requires current
lifecycle and authorization to override historical permission during resume,
retry and replay. ADR-026 distinguishes expected exclusions from incomplete
required work. ADR-031 requires independent current source, retention and
destination authority. ADR-067 provides coordinated registry access, ADR-072
provides the source policy predicate and ADR-073 reconciles source metadata.
Task #130 composes these contracts before operational phase integration.

The original inventory can contain a project that has since been archived,
deleted, migrated, or denied access. A prior successful operation or snapshot
does not authorize the next operation. Neither a current source policy match
nor a destination allowlist establishes full permission to execute.

## Decision Drivers

- Recheck current registry, effective configuration and source authority.
- Bind the check to the explicit project, original source and exact attempt.
- Distinguish expected exclusions from denial of outstanding required work.
- Do not perform external work while holding global registry coordination.
- Preserve completed operations and historical evidence without rollback.

## Decision

Define an explicit ProjectWork request identifying deployment, project UUID,
original source binding, operation, configured instance, attempt ID and
whether the work is required. Supported operations are checkout, scan,
provision, import and replay. Resume and retry reenter the guard for the
actual next operation; they are not unconditional permission. The original
source binding must match the current record, even if a migration preserves
the UUID. Additional exact generation, artifact, stream and destination
binding checks belong to the trusted operation authorizer and execution
composition, not implicit selection by the guard.

Use the existing RegistryWriter transaction as a coordinated read-only
scope. Look up the current project by UUID in the complete validated
snapshot. Reject missing or mismatched deployment/source identity. Require
active lifecycle before evaluating any other authority. Read current
effective project settings within the scope; use the same validated
ForgeConfiguration snapshot for source policy and exact configured instance
enable checks. The selected kind must match the operation. Consumer
instances must additionally occur in the current destination allowlist.
No ambient default or alternate account/destination is selected.

Require independently current source evidence from a trusted collaborator.
Its installation/native ID and metadata must agree with the current
registry record, and its deployment and exact account/namespace must match
the policy. For checkout the source context must identify the selected
forge instance. A metadata mismatch requires separate reconciliation or
fresh observation rather than silently accepting stale paths or attributes.
Evaluate ADR-072 against the current settings, including observed flags.
A trusted authorizer must independently verify current permission for the
complete operation, source evidence provenance/freshness, endpoint,
credential scope, retention, generation, consumer binding and destination
as applicable. Only exactly True permits. Collaborators must use bounded
local inputs under the registry lock; no remote calls or nested lock
acquisition. Obtain external evidence before entering the scope and
independently establish its current validity.

Return fixed allowed, excluded or denied status and reason codes.
Inactive projects and declared policy exclusions are expected exclusions
for optional candidate work; the same conditions deny outstanding required
work. Missing or inconsistent evidence, unexpected authorization denial,
or collaborator failure deny even optional work. Invalid registry state,
coordination failure and failed release propagate as shared integrity
failures rather than expected exclusions. The caller must not mask denied
required work as success. No raw provider exception or source data is
included in the decision.

Release registry coordination before calling the exact execution callback,
once, only on an allowed decision and normal scope exit. No callback runs
on denial/exclusion or failed registry release. Execution failure propagates.
This is an immediate application guard, not an unforgeable authorization
token or distributed lease. A state or authorization change after the
check can race execution; remote operations already started may complete.
Each consequential call and retry must reenter the guard and perform
additional last-mile authorization checks. Do not hold the global registry
lock across remote work or claim cancellation/fencing. Existing completed
attempts and evidence are not erased, repeated or rolled back by the guard;
checkpoint/history integration and in-flight coordination remain separate.

## Considered Alternatives

- Trust the original run configuration or previously issued decision:
  rejected because permissions and lifecycle can change.
- Treat all excluded or inactive work as successful: rejected because
  outstanding required work must be reported as incomplete.
- Hold the registry lock for an entire remote operation: rejected because
  it serializes unrelated work and cannot freeze remote authority or
  provide distributed fencing.
- Infer destination permission from source authorization or the existence
  of credentials: rejected by ADR-031.

## Consequences

The same guard can be composed before each consequential operation, with
a fresh current registry and policy check. Optional discovery candidates
can be skipped while required denied work remains distinguishable for
future failure aggregation. The extra complete registry read has a cost;
the existing reader bounds and coordination rules apply. Trusted
composition remains responsible for current observations and authorization.
Synthetic local tests exercise lifecycle changes, scope revocation,
destination denial, callback suppression and preservation of completed
results. They do not prove cross-runner shared-storage behavior, external
authorization or actual phase integration.

## Compatibility and Migration

No deployment or registry schema changes. Existing records and policy
declarations remain valid. No new CLI or operational phase is introduced.

## Open Questions and Follow-Ups

- Integrate the guard with discovery, checkout, scan, provisioning, import
  and checkpoint/replay workflows when those tasks become eligible.
- Task #132 handles explicitly authorized binding migration separately.
- Verify in-flight semantics, actual remote permission changes and shared
  storage under controlled POCs D and E.

## Related Decisions

- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-068](ADR-068-establish-audited-project-lifecycle-transitions.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-073](ADR-073-establish-authorized-source-metadata-reconciliation.md)
