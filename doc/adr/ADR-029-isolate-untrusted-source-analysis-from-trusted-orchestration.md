# ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 14.2; 11.1; 10.2, and its section 17 decision 028 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Noctis obtains and analyzes repositories that may contain arbitrary code, local configuration, malicious links or unexpected scanner outputs. The trusted orchestration plane holds credentials and durable state. Running a scanner container is not itself proof that the source cannot compromise the runner or evidence store.

## Decision Drivers

- Separate trusted orchestration from untrusted source and output.
- Protect privileged credentials, registry and artifact integrity.
- Permit only required analyzer resources and controlled configuration.

## Decision

- Use a trusted control plane for operator settings, installed plugins, credential resolution, checkout orchestration and evidence publication. Treat source, repository-local configuration, reports, logs and dependency data as untrusted inputs.
- Analyze the exact recorded revision in fresh constrained workspaces with appropriate container security, bounded resources, central read-only scanner configuration and controlled network access. Do not expose a Docker socket, forge/DD credentials, permanent registry/report storage or unrelated job workspaces to the scanner. Checkout credentials stay outside scanner execution.
- Prevent arbitrary repository-local settings or executable configuration from overriding operator scan policy. Permit required analyzer databases/caches only under documented policy; assess shared cache contamination and actual egress requirements.
- Trusted preservation validates paths and regular-file objects, rejects unsafe traversal, links and special files, verifies checksums and prevents scanner modification of published generations. Validate artifact identity, bounds and integrity before consumption; treat report contents as sensitive and untrusted.

## Considered Alternatives

- Mounting permanent shared storage or the Docker socket directly into a scanner would simplify data transfer but create unacceptable access to privileged state and infrastructure.
- Trusting arbitrary repository-local config or following arbitrary output links was rejected because scanned material is not an operator-controlled execution authority.

## Consequences

### Positive and expected outcome

Source analysis and output processing can occur without routine exposure of the trusted control plane.

### Costs and risks

Container and host isolation require actual validation; scanner tools may require network/cache resources. Full retention raises confidentiality and storage-access obligations.

## Compatibility and Migration

Use a trusted publication path and configurable storage contract across supported environments. Existing tool configurations must be reviewed before reuse; no claim that a particular container runtime, mount policy or scanner version provides isolation without evidence.

## Open Questions and Follow-Ups

POC B/E must exercise attempted repository-local config override, unsafe links and special objects, absence of privileged mounts/secrets, unexpected output and controlled network/cache behavior. Verify actual scanner requirements and document deployment security assumptions.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-019: Preserve Complete Scanner Output Directories Verbatim](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-032: Distinguish Complete, Partial, and Failed Security Observations](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
