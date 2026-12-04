# ADR-054: Establish Protected Configuration Snapshots and Redacted Inspection

Date: 2026-12-03

## Status

Accepted

## Context

ADR-017 and ADR-053 establish layered configuration and current deny
precedence. ADR-020 requires effective configuration provenance and
checksums; ADR-024 requires original inputs during resume and current
authorization and credentials before consequential operations. ADR-028,
ADR-038 and ADR-047 prohibit credential disclosure. ADR-046 and ADR-052
define validated deployment and project settings but no production
integration schema collaborators are available yet. Task #112 requires
read-only effective configuration inspection and canonical serialization,
not persistent run state.

## Decision Drivers

- Distinguish protected reproducibility inputs from safe console output.
- Retain exact resolved settings and reference metadata, without acquiring
  actual credentials or consulting ambient values during serialization.
- Make equivalent decoded member order independent of digest calculation.
- Preserve strict validation and failure boundaries before output.
- Avoid claiming actual replay, integration compatibility or operational
  authorization.

## Decision

### Protected snapshot

Provide a pure application function that consumes an effective
configuration from ADR-053, the original resolved configuration base
directory from ADR-051, and the independently trusted integration schema
collaborator required by ADR-046. Revalidate mutable settings before
serialization, including closed core shape, integration settings,
project metadata, resolved numeric instance fields and observable
enable/allowlist consistency. Reject non-JSON values, nonfinite numbers,
unpaired surrogates and nesting beyond the existing decoded configuration
depth limit. This is a defense against accidental mutation, not proof of
original authority; callers must not substitute a fabricated or modified
effective record, base directory or permissive validator.

Serialize a version-one object containing schema_version, base_directory,
deployment (the complete effective deployment), project_id and
preferred_name. The latter two may be null. Preserve array order and
decoded scalar types. Object members use sorted keys, compact JSON
separators, ASCII escapes, finite numbers and UTF-8 bytes, without a
trailing newline. Compute lowercase SHA-256 over exactly those bytes.
This is a Noctis versioned representation, not a claim of compliance
with a cross-language canonical JSON standard. The base directory is
part of the digest because relative integration settings may depend on it.
Changing resolved inputs changes their recorded bytes; changes to external
file contents or installed tools require separate provenance.

Return immutable bytes and their digest, with bytes excluded from the
record's representation. Retain validated credential reference IDs and
other nonsecret integration and operator metadata in the protected
record, never actual credential values. Do not invoke a provider, read
environment variables or persist files. Core lexical/schema checks cannot
identify a credential hidden in an otherwise valid identifier or opaque
string; operator provenance and independently trusted nonsecret schemas
remain necessary. Protect the snapshot and digest at rest; a digest is
not authentication or a substitute for checking the original record.

### Redacted inspection

Provide a separate allowlisted projection for operator inspection, using
only fixed field names and plugin kinds, Booleans, numeric limits, counts
and declaration-order instance ordinals. Show effective participation,
eligibility flags, execution limits, retention, root and allowed-consumer
counts, project/name-request presence, and per-instance kind, participation,
execution limits and presence/count metadata. Do not print raw integration
settings, identifiers, reference values, paths, scope patterns, project
names or the protected digest. This view is deliberately incomplete and
cannot reconstruct a run. Do not use general-purpose JSON serialization
of effective settings for console output.

### CLI boundary

Add the read-only command noctis config show --config PATH with an
explicit operator-selected deployment file. Apply recognized environment
overrides and explicitly supplied runtime options for enabled, execution
limits, eligibility flags and the consumer list; absence is distinct from
false and an explicit empty list. Use ADR-038's existing error translation.
Emit complete redacted JSON only after loading, resolution and validation.
No provider, discovery, storage initialization or remote operation is
invoked; help needs no configuration or credentials.

The standalone command initially supports deployment-only inspection
with empty integration configuration objects. It must fail closed for
nonempty integration settings until trusted production integration schema
collaborators are composed. Project-aware inspection and serialization
are supported through the application functions using the independently
selected project context; CLI registry selection belongs to subsequent
composition work. Do not add an insecure validator or accept an
unvalidated project identity to broaden CLI coverage.

## Considered Alternatives

- Printing the full effective object would risk exposing reference IDs,
  sensitive topology and accidentally supplied secrets.
- Hashing the redacted projection would lose configuration differences
  necessary for run provenance.
- Generic recursive redaction of field names cannot prove arbitrary
  values secret-free. Explicit safe-data projection is preferred.
- A permissive integration validator would bypass ADR-046 and create
  false confidence in real deployment configuration.
- Persisting snapshots now would preempt the approved storage and run
  lifecycle tasks.

## Consequences

Protected records are deterministic for the supported decoded input
representation; equivalent key ordering produces identical bytes, and
changes to recorded inputs are detectable. The console view prioritizes
non-disclosure over complete metadata inspection. Integration schema
wiring, actual storage publication, snapshot reading and resume/replay
verification remain separate approved work. No runtime dependency or
new authority is introduced.

## Compatibility and Migration

This establishes the first protected configuration record and redacted
inspection version. It does not alter the deployment, project or plugin
protocol schema. Any incompatible record change requires explicit
versioning and migration. No claim is made that the snapshot captures
external content identity or all runtime conditions.

## Related Decisions

- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-050](ADR-050-establish-run-scoped-plugin-content-identity.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
