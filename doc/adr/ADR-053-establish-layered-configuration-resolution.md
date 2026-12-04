# ADR-053: Establish Layered Configuration Resolution

Date: 2026-12-03

## Status

Accepted

## Context

ADR-017 establishes runtime over environment over JSON over built-in
defaults, and requires authorization and current lifecycle restrictions
to prevail over permissive overrides. ADR-046 requires explicit deployment
execution limits and policy, ADR-051 establishes file loading, and ADR-052
defines a narrow project override surface. Task #111 supplies the pure
resolution boundary without implementing CLI, snapshots or authorization.

## Decision Drivers

- Make precedence deterministic, including absent and explicitly false values.
- Preserve inherited defaults without copying them into project documents.
- Prevent environment, runtime and project declarations from expanding
  deployment authorization or weakening another explicit denial.
- Keep identity, credentials, integration settings and storage outside the
  override surface, and avoid ambient process environment access.

## Decision

### Resolution boundary

Consume already validated deployment settings and optionally a decoded
project document with its independently selected registry UUID. Require
the document and expected UUID together; validate the document against
ADR-052. A deployment-only resolution has neither. The deployment must
not have been modified since validation. The caller explicitly supplies
an environment mapping and decoded runtime overrides; neither is read
from the process or parsed from CLI arguments by this module.

Return a fresh effective deployment mapping with resolved execution limits
and participation flags on each configured instance, plus optional project
identity and preferred-name request. Preserve all other deployment fields
and instance settings without mutation or interpretation. The frozen
result envelope does not freeze nested caller-owned JSON data, and its
automatic representation excludes configuration and project metadata.
Neither the result nor its flags establish actual authorization, lifecycle,
plugin compatibility, or current remote permissions.

### Numeric precedence and absence

For instance execution limits, apply these layers in ascending order:

1. Deployment execution declarations.
2. Configured instance declarations.
3. Project-wide overrides, when a project is selected.
4. Project scanner or consumer instance overrides.
5. Explicit environment overrides.
6. Explicit runtime overrides.

For deployment-wide execution limits omit the two instance-specific layers.
Select the last present value independently per field. Runtime and
environment overrides are global to this resolution, not instance selectors.
The deployment schema requires both numeric limits explicitly; no built-in
numeric default fills missing required configuration. Built-in optional
participation neutrality is true, absent numeric override means inherit,
and an absent preferred-name request has no effect. Empty project override
objects and absent keys inherit. Explicit null is invalid for every
recognized override field; false is not absence. A missing optional layer
at the Python interface is represented by None, distinct from a field
explicitly set to null.

### Restriction precedence

Enable and discovery-eligibility flags are restrictions rather than ordinary
last-writer settings. Effective deployment/project participation requires all
applicable explicit enable flags to be true. Effective instance participation
also requires its configured enable flag and any project-specific instance
flag. No subsequent true can reverse a false, even between environment and
runtime. The three discovery policy flags are similarly conjunctive across
deployment, environment and runtime. Forge account namespaces, inclusion
and exclusion patterns are preserved exactly; no override of these scopes
is supported.

Each explicit consumer allowlist replaces ordering and narrows membership
to its intersection with the preceding allowlist. An empty list denies
all consumers and cannot be reversed by a later declaration. No union or
implicit append is permitted. Unknown configured consumer references and
duplicate entries are errors. A known but previously denied consumer in
a later list remains denied. A consumer instance is effectively disabled
if absent from the effective allowlist, irrespective of its enable flags.
An allowlist is an upper boundary, not a permission grant; current
authorization and lifecycle checks remain required by ADR-031.

### Explicit external overrides

The closed runtime mapping accepts the following field names. The
environment mapping accepts their exact uppercase names with NOCTIS_
prepended. Other environment entries are ignored without reading their
values; unknown runtime fields are rejected.

| Runtime field | Environment name | Value |
| --- | --- | --- |
| enabled | NOCTIS_ENABLED | Boolean |
| timeout_seconds | NOCTIS_TIMEOUT_SECONDS | Integer 1-86400 |
| workers | NOCTIS_WORKERS | Integer 1-256 |
| include_archived | NOCTIS_INCLUDE_ARCHIVED | Boolean |
| include_forks | NOCTIS_INCLUDE_FORKS | Boolean |
| include_private | NOCTIS_INCLUDE_PRIVATE | Boolean |
| allowed_consumers | NOCTIS_ALLOWED_CONSUMERS | Array of unique configured consumer IDs |

Environment Boolean values must be exactly true or false in lower case.
Integers must use nonzero ASCII decimal notation without leading zeros.
The list is a JSON array of strings, not a comma-delimited string.
Recognized environment values are bounded to 65,536 characters and must
be valid; an empty scalar or list string is not absence. An unset name is
absence; an explicit JSON empty array is a restriction. Validate all
recognized values even if superseded by a higher layer. Runtime values
are decoded, with exact Boolean and integer types and lists of strings.
Use fixed diagnostic categories without reflecting input values.

No external override may replace identities, storage, plugin paths,
credential references, integration settings or name requests. Central
scanner configuration remains deployment-controlled. CLI argument
construction, secret-free serialization, current authorization, and actual
operation selection are separate concerns.

## Considered Alternatives

- Ordinary last-writer-wins for authorization flags could allow a runtime
  true to reverse a configured disable; the monotonic policy is safer.
- List union would widen scope; unrestricted replacement could reintroduce
  denied consumers. Ordered intersection preserves both explicit list
  ordering and prior restrictions.
- Reading os.environ directly would couple resolution to ambient process
  state and risk incidental access to credentials.
- Generic recursive merging would allow new fields to acquire override
  semantics without deliberate authorization review.
- Implicit execution defaults would conflict with ADR-046's explicit
  deployment requirements.

## Consequences

Numeric settings remain adjustable and project skeletons inherit changing
defaults. Operators must remove or change a denial at its originating
layer instead of attempting to reverse it at another layer. The external
override surface is deliberately narrow; widening it requires review.
Effective settings are not a persistent snapshot or operational permission.

## Compatibility and Migration

Deployment and project document versions are unchanged. This establishes
the initial explicit environment/runtime contract without introducing
dependencies, CLI options, or stored state.

## Follow-up

Task #112 owns safe effective configuration inspection, canonical
serialization and digesting. Later operation composition must independently
enforce current lifecycle, scope, and authorization.

## Related Decisions

- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
