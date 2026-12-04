# ADR-059: Establish Phase-Aware Local Preflight

Date: 2026-12-03

## Status

Accepted

## Context

ADR-004 defines independently executable discovery, scan and consumption
phases. ADR-007, ADR-041 and ADR-046 establish inert plugin discovery,
instance selection and deployment configuration. ADR-051, ADR-053 and
ADR-055 establish explicit loading, effective policy and independently
verified storage identity. Task #118 composes local prerequisite checks
before operational commands; registry integrity, scanner-specific settings
and authorized connectivity are separately planned in #119.

## Decision Drivers

- Select relevant prerequisite checks without acquiring unrelated secrets.
- Reuse validated configuration, installation and storage boundaries.
- Distinguish a disabled or unavailable phase from successful empty work.
- Expose structured fixed diagnostics and preserve safe exit semantics.
- Avoid claiming readiness from local observations.

## Decision

Provide a local preflight use case for discovery, scan and consume.
Load the explicit operator configuration with the existing loader and
resolve deployment-wide effective policy using only explicitly supplied
environment and runtime overrides. Global schema validation remains
mandatory, including trusted integration schema collaborators for
nonempty settings. No project registry selection occurs. Invalid
configuration produces one failed check and stops further checks.

Discovery requires at least one enabled forge instance with
discover_repositories. Scan requires enabled forge checkout and scanner
scan instances; the phase consumes an exact resolved revision rather
than performing discovery. Consumption requires an enabled, allowed
consumer with consume_sarif. These are MVP local phase requirements,
not operation selection or authorization. Check every enabled instance
of the relevant kind and all its declared required capabilities plus
the phase capability. Disabled or policy-excluded instances and unrelated
instance bindings do not require tools or installed implementations.
A disabled deployment or absent required kind fails before probing.
An empty remote inventory is not inferred by these checks.

Check the existing persistent root in every phase through ADR-055 with
an independently supplied expected storage UUID. Do not learn it from
the root or change deployment JSON. The explicit configuration file is
checked by ADR-051. For scan additionally require an existing canonical
workspace directory with effective read, write and search access,
without world-write permission. Do not provision paths, create workspaces,
or infer adequate capacity. The storage probe performs its existing
temporary operations. Integration-specific path semantics, notably the
central scanner YAML, remain #119; do not guess arbitrary integration
configuration field meanings.

Use the existing discovery adapter for all configured plugin roots and
exclude the declared untrusted roots plus persistent and workspace roots.
Global installation trust, manifest validity and duplicate-ID checks
still apply even to unrelated installed implementations. Validate relevant
bindings through the existing registry and phase capability selection.
For each successful binding check declared external executable names
using only explicit canonical absolute trusted directories, with no
group or other write access and no ambient PATH or current-directory
fallback. An empty search list cannot satisfy a nonempty executable
requirement. Local executable observation follows trusted tool symlinks
and does not run the tool, inspect version or prove tool identity.

Report ordered immutable check records containing fixed code, Boolean
result, fixed remediation hint and optional configured instance ordinal
in declaration order. Do not include paths, account names, references,
raw exceptions or integration settings. Configuration errors map to
status three; other failed checks map to one; all selected local checks
passing maps to zero. Invalid phase selection raises ConfigurationError.
These are application records, not the final CLI report (#120).
Expected configuration and application failures become fixed local
records; unexpected programming exceptions propagate to the governing
CLI boundary when composed. Trusted collaborators are responsible for
safe check records, and no check record grants permission to execute.

No provider, plugin executable, dependency program, network connection,
durable registry mutation or phase operation occurs. Do not assert
connectivity, credentials, registry health, actual scanner configuration
compatibility or shared storage durability. Those require subsequent
approved work and authorized evidence.

## Considered Alternatives

- Binding every instance for every phase would needlessly require
  unrelated implementations or executable tools.
- Ignoring unrelated installation trust errors could obscure ambiguous
  or unsafe global discovery roots.
- Executing dependency commands to obtain versions would add side effects
  and require separate bounded execution and provenance contracts.
- Inferring executable search from ambient PATH would make the result
  dependent on unrelated process settings.
- Folding registry and remote checks into this task would require
  unimplemented later-feature integrations.

## Consequences

An operator can independently test local phase prerequisites without
binding credentials. Fixed hints and ordinals trade arbitrary detail for
a smaller disclosure surface. Local access observations can become stale
and do not prove actual operation behavior or authorization. Future
composition must enforce current authorization and durable input contracts.

## Compatibility and Migration

No configuration schema, plugin protocol or exit vocabulary changes.
This introduces an application-level local check record, not a complete
preflight command or durable format. Later tasks compose registry,
connectivity and CLI reports without silently weakening local failures.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-041](ADR-041-establish-validated-registry-and-instance-selection.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
