# ADR-017: Use Layered Declarative JSON Configuration

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 9.2; 9.3; 13.2, and its section 17 decision 016 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

The owner chose JSON configuration for inspection with jq, while MegaLinter uses its native YAML. A deployment needs configurable endpoints, accounts, plugin instances, image/tag/config path, credential references and storage. Defaults must remain inheritable, and restarting a run must not silently substitute new settings.

## Decision Drivers

- Declarative inspectable operator-owned configuration.
- Predictable precedence, inheritance and explicit authorization restrictions.
- Reproducible run inputs without persisted credential values.

## Decision

- Use versioned declarative JSON for Noctis deployment, instance, bootstrap mapping and per-project settings. Keep the centrally managed MegaLinter YAML in its native format at a configurable path. Do not use executable Bash config as Noctis configuration.
- Resolve explicit runtime/CLI overrides over environment variables, over JSON settings, over built-in defaults. Define deployment, instance and project inheritance, unset versus explicit false/null/empty values, and array merge or replacement behavior. Unspecified CLI values must not accidentally override settings.
- Expose safe effective-configuration inspection and actionable schema validation. Separate operator-owned config from registry/checkpoint state; generated project config preserves subsequent edits.
- Persist a secret-free resolved configuration snapshot for each run. Use original settings on resume, resolve current credential values by reference, and enforce current authorization/lifecycle and deployment disable policy over stale or lower-level permissive settings.

## Considered Alternatives

- Executable configuration is convenient for existing Bash utilities but would expand the control plane's code-execution boundary for Noctis.
- Hardcoded settings or copied full defaults per project would make deployment changes expensive and obscure precedence. Using current mutable config on resume would undermine reproducibility.

## Consequences

### Positive and expected outcome

Deployments can be customized without source edits and run inputs remain explainable.

### Costs and risks

Precedence and inheritance require explicit schema rules and comprehensive tests; references and path resolution must be validated.

## Compatibility and Migration

Version configuration schemas and document migrations; reject unsupported versions instead of guessing. Keep external secret values out of configuration and snapshots; old examples are not finalized contracts.

## Open Questions and Follow-Ups

Test unset/false/null/empty/list behavior, override precedence, project inheritance, kill switches, changed config between scan and consume, path resolution and redacted diagnostics. Final field names/defaults remain open.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-007: Discover Operator-Installed Plugins at Runtime](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-024: Distinguish Resume, Replay, and Rescan Operations](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
