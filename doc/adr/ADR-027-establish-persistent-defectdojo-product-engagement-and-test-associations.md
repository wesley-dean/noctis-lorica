# ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 12.1; 12.2; 12.3; 12.4; 11.2; 11.3, and its section 17 decision 026 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

DD is the sole MVP consumer. The owner wants zero-touch onboarding and recurring analyzer-specific Tests with slugified names. Earlier name-based import ideas do not establish identity. The existing Bash SARIF uploader is valuable but the historical inspection found missing stable Test/reimport/context functionality and insufficient HTTP-status handling; it has not been revalidated against the installed DD version.

## Decision Drivers

- Persistent destination association and automatic authorized onboarding.
- Independent analyzer streams and preservation of analyst decisions.
- Validate actual API/parser behavior; reuse existing tools only within their proven contracts.

## Decision

- Bind each project UUID to a persistent native Product and Engagement ID scoped to the configured DD instance. Automatically provision needed context for eligible projects, or explicitly adopt a validated existing association. A matching unrelated name is a collision; missing/inconsistent bound objects require reconciliation, not silent recreation or reassignment.
- Maintain one stable Test association per analyzer stream, scoped by destination, project and relevant scanner configuration/native analyzer identity. Use a stable readable slug title such as `megalinter-semgrep`, not title alone as identity. Detect stream title collisions; distinct streams must not merge.
- Select validated individual original `megalinter-reports/sarif/*.sarif` files using execution/coverage evidence and parser compatibility. Retain the aggregate and auxiliary outputs unchanged but do not ingest the aggregate, auxiliary JSON or logs. Import initially and reimport into the same native Test ID; record exact generation and outcome.
- DD remains authoritative for human triage, verification, accepted risk and disposition. Initially disable old-finding closure and use conservative unverified defaults, subject to actual DD behavior tests. Never infer remediation from missing/failed analyzer evidence or let one stream reset another. Reconcile indeterminate mutations and enforce freshness.
- Evaluate wrapping a pinned compatible release of `upload-sarif-to-defectdojo`; do not abandon it solely because Noctis uses Python. Verify HTTP and remote outcomes, stable IDs and reimport, trusted explicit config, credential exposure, and no-op semantics. If upstream changes are needed, follow its own governance and preserve public interfaces; justify alternatives from evidence.

## Considered Alternatives

- One aggregate Test or new Test on every scan was rejected because it merges streams or loses stable finding lifecycle.
- Automatic name-only context creation and blind reuse of an unrelated Product risk misassociation. `auto_create_context` is a candidate mechanism, not evidence that required identity semantics hold.
- Unconditionally relying on the historically inspected uploader was rejected pending verification of status and stable association behavior; a wholesale rewrite is not mandated.

## Consequences

### Positive and expected outcome

New authorized projects can appear in DD without manual UI setup, while recurring observations use stable identities and preserve independent streams.

### Costs and risks

DD matching, triage, API version, parser support and asynchronous/ambiguous operations require real controlled testing. Existing tool reuse may need separately reviewed upstream work.

## Compatibility and Migration

Persist native IDs across destination renames. Preserve historical binding reservations and explicit migrations; no implicit deletion or adoption. Configuration names and illustrative paths such as `/api/v2/import-scan/` and `/api/v2/reimport-scan/` are candidates requiring installed-version validation.

## Open Questions and Follow-Ups

POC C: create a Product/Engagement, import two analyzer streams, verify native Test IDs across reimport and repeated operation; test unrelated name collision, explicit adoption, remote rename/missing object, analyst triage, empty/missing/failed reports, HTTP errors, ambiguous completion, stale retry and actual SARIF parser support. Reinspect uploader governance and current release before modifying or depending on it.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016: Preserve Historical Identities, Bindings, and Tombstones](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-023: Establish Idempotent Consumption and Remote State Reconciliation](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033: Separate Operational Execution Status from Security Posture](ADR-033-separate-operational-execution-status-from-security-posture.md)
