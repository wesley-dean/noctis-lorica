# ADR-028: Abstract Credential Resolution and Enforce Least Privilege

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 14.1; 9.2; 13.4, and its section 17 decision 027 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner requested credentials by configured name rather than embedded token. Multiple GitHub/Gitea accounts and DD destinations require independent authentication. Scanned source and report data are untrusted; secrets must not become available to unrelated subprocesses or persisted metadata.

## Decision Drivers

- External credential ownership, rotation and independent CLI support.
- Least privilege, operation-specific scope and safe diagnostics.
- No credentials in persisted configuration or scanner environments.

## Decision

- Resolve operator-configured credential identifiers through an application-owned credential-provider port. Jenkins uses appropriate secret bindings; independent CLI deployments use an externally supplied provider or environment convention. The core must not depend on Jenkins APIs.
- Bind only the credentials needed for the operation: a permitted forge account for discovery and checkout outside the scanner; the appropriate DD credential for consumption; no forge/DD tokens inside scanner execution. Use dedicated read-only forge access; Noctis has no requirement to mutate source repositories. Scope DD authority to designated context and import/reimport.
- Construct minimal subprocess environments rather than inheriting all parent variables. Do not persist secret values in settings, registry, manifests, checkpoints, requests/responses or logs, or expose them in CLI arguments/credential-bearing URLs. Redact diagnostics and consider process exposure; Jenkins masking alone is not isolation.
- Resolve current secret values by reference during retries so rotation works, while rechecking authorized scope. Missing/revoked credentials fail affected work explicitly; no fallback expanding authorization. Require TLS verification and controlled endpoint configuration.

## Considered Alternatives

- Embedding tokens in JSON or using one universal token simplifies configuration but expands disclosure and privilege risk.
- Direct retrieval from Jenkins inside the core would prevent independent CLI operation. Inheriting the full parent environment exposes unrelated accounts to plugins and scanners.

## Consequences

### Positive and expected outcome

Credential rotation, multiple accounts and separate destinations can be configured without persisting token values.

### Costs and risks

Dynamic scoped binding and redaction require validation; trusted installed plugins exercise the authority granted to them. Actual DD permissions and uploader process exposure must be assessed.

## Compatibility and Migration

Credential-reference configuration can survive rotation; changing reference scope or provider must preserve authorization semantics. Do not treat existing illustrative IDs as deployed credentials or infer support for a specific secrets manager.

## Open Questions and Follow-Ups

POC E must verify multi-account credentials, minimal child environments, scanner token absence, redacted output, no credential-bearing clone URLs or persisted secrets, missing/revoked reference handling, and dynamic Jenkins binding. Determine least necessary real API permissions and whether provisioning and ingestion should use separate credentials.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-005: Separate Application Execution from External Orchestration](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-009: Execute Plugins as Independent Processes](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-017: Use Layered Declarative JSON Configuration](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-031: Preserve Deployment and Organizational Data Isolation](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
