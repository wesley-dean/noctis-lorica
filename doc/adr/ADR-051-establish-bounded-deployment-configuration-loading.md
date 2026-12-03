# ADR-051: Establish Bounded Deployment Configuration Loading

Date: 2026-12-03

## Status

Accepted

## Context

ADR-017 requires declarative JSON configuration with deterministic path
resolution and actionable errors. ADR-046 establishes the version-one
decoded schema and explicitly defers raw file loading to task #109.
An operator needs an explicit, read-only file boundary before effective
configuration resolution or preflight. The runtime remains standard-library
only. Configuration files and their ancestors are operator-controlled;
the loader is not a sandbox for attacker-controlled filesystems.

## Decision Drivers

- Reject ambiguous, malformed or excessively large raw JSON before schema use.
- Preserve the existing decoded schema and independent plugin validation.
- Make relative core paths independent of the working directory and link aliases.
- Keep configuration failures actionable without exposing operator data.
- Preserve separation between loading, effective policy and filesystem trust.

## Decision

Provide an application-owned deployment configuration loader protocol and
a typed result containing the resolved source path and freshly decoded
settings. The result is a frozen envelope with caller-owned mutable JSON
contents; it is not an authorization token. Neither the path nor settings
appears in its automatic representation. Directly constructed or modified
records are not evidence of validation.

The Linux JSON adapter requires an explicit location, interpreted relative
to the caller's working directory if necessary. Resolve the selected file
strictly, following an explicitly selected symlink to its target. Open the
resolved final component without following a replacement symlink and inspect
descriptor metadata before reading. Require a regular file; nonblocking
open avoids FIFO waits. Bound reads even if the file grows. Trusted parent
directories and stable operator publication are preconditions. Do not search
for configuration, create files, rewrite settings, or promise a race-free
snapshot against concurrent in-place writers. Operators should publish
complete configuration files by replacement.

Accept one UTF-8 JSON document without a byte-order mark, at most 1,048,576
bytes including whitespace. Reject duplicate members at any depth, malformed
JSON, trailing data, nonstandard numeric constants, nonfinite floating-point
results, unpaired Unicode surrogates, integers exceeding 640 decimal digits,
and container nesting beyond 64 levels (root container counts as one).
Check depth before invoking schema collaborators; the bounded JSON decoder
may itself reject excessive recursion. These are file contract limits, not
a guarantee of bounded execution time for arbitrary filesystems or validators.

For version one, interpret clean relative declarations in storage.root,
storage.workspace_root, plugins.search_paths and plugins.excluded_roots
against the resolved configuration file's containing directory. Reject
empty, dot, parent and backslash components and edge whitespace; do not
expand environment variables, tilde, globs or shell syntax. Absolute paths
remain unchanged. Apply the existing decoded schema after anchoring, including
its absolute-path grammar, length, overlap and reference checks. This refines
ADR-046 at the file boundary only: the published decoded schema still requires
absolute paths. Referenced targets are not resolved, opened or created.

Do not generically rewrite integration-specific settings. Pass them unchanged
to the explicitly trusted schema collaborator required by ADR-046; their
schema determines permissible path semantics. Preserve the resolved containing
directory for later adapter use. No plugin execution or secret lookup occurs.
The collaborator must not accept raw credentials or perform untrusted work.

File and JSON errors specialize ConfigurationError. Use fixed messages and,
for JSON syntax errors, decoder line and column numbers only. Preserve
the existing fixed decoded schema error categories, including unsupported
versions. Never include raw values, file names, decoder text or underlying
OS error details in operator diagnostics. CLI presentation remains governed
by ADR-038; configuration commands are separate tasks.

## Considered Alternatives

- Implicit configuration search or anchoring to the process working directory
  would allow different launch contexts to select different files or paths.
- Resolving every declared filesystem target during loading would couple
  schema validation to storage availability and bypass later trust checks.
- Normalizing parent traversal, shell expansion or arbitrary integration
  fields could silently change meaning or weaken the existing schema.
- Permissive parsing would silently discard duplicate fields or admit numbers
  and Unicode values that cannot be reliably serialized later.
- A deeply immutable model would complicate later JSON layer resolution;
  a typed envelope with explicit caller ownership is sufficient here.

## Consequences

Configuration loading is deterministic for an explicitly selected, stable
operator file. The strict limits and relative grammar reject some otherwise
legal JSON or POSIX paths; larger or differently structured deployments
require a reviewed contract change. Lexical validation does not prove
storage identity, plugin trust, secret absence, or operational readiness.
The loader neither resolves precedence nor persists snapshots.

## Compatibility and Migration

The version-one decoded schema and absolute-path examples are unchanged.
Relative core paths are a file-adapter convenience, not a relaxation of the
pure decoded schema. No runtime dependency or CLI change is introduced.

## Open Questions and Follow-Ups

Project mappings, layered precedence, safe effective configuration output,
storage identity and phase-aware preflight remain separately approved tasks.
Concrete plugin schemas must define their own integration-specific paths.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
