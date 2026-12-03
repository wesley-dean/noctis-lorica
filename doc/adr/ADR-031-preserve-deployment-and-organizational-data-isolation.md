# ADR-031: Preserve Deployment and Organizational Data Isolation

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 7.3; 14.3; 9.3, and its section 17 decision 030 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The operator has access to multiple accounts and potentially client or employer organizations. Repository visibility does not establish authorization to scan, retain sensitive evidence on a private NAS, or export findings to a particular destination. Separate deployments may have differing contractual and data residency requirements.

## Decision Drivers

- Explicit, current authorization for observation, retention and delivery.
- Isolation of organizational credentials, storage, execution and destinations.
- Protect confidential raw reports and durable identity associations.

## Decision

- Treat a deployment as an administrative/security boundary. Configure explicit authorized namespace/repository scopes and approved destinations; use deny/exclusion precedence and revalidate current authorization and lifecycle before consequential actions, including retries and replay.
- Allow independently configured deployments with separate account scopes, credentials, storage/registry, runner context, central scan settings, destinations and retention. Never associate or export evidence across deployments solely because repository or destination names match.
- Where contractual or security requirements demand isolation, enforce appropriate logical or physical isolation in runner, storage, network and access controls; separate JSON files alone are insufficient. Apply least privilege and secure credential handling.
- Treat full SARIF, SBOM, logs, source snippets, identifiers and vulnerability data as sensitive. Protect storage, backups, transfer and access according to operator policy. Do not enable external delivery merely because credentials or read access exist.

## Considered Alternatives

- Automatically scanning all organizations a token can see was rejected because visibility and scanning/export authorization differ.
- A shared global registry or destination with name-based association would risk cross-context contamination. Configuration labels alone cannot establish actual isolation.

## Consequences

### Positive and expected outcome

A common software distribution can serve independently governed contexts without requiring automatic data commingling.

### Costs and risks

Deployment separation and authorization checks introduce operator configuration and verification work; contractual isolation may require dedicated infrastructure.

## Compatibility and Migration

Migration across deployments or forge/destination bindings requires explicit authorization and audited reconciliation; never infer continuity from names. Existing illustrative account/namespace names and endpoints are not approved real scopes.

## Open Questions and Follow-Ups

POC E must test scope denial, credential revocation mid-run, lifecycle changes, cross-deployment association rejection, scoped export and actual runner/data isolation. Document operator responsibilities and deployment-specific confidentiality/residency constraints.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-013: Establish Persistent Project Registry and Lifecycle Management](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018: Delegate Persistent Storage Provisioning to the Operator](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
