# ADR-039: Establish the Version 1 Plugin Manifest Contract

Date: 2026-12-03

## Status

Accepted

## Intent and Documentation Posture

This decision specifies the first versioned installation metadata contract
under ADR-007, ADR-008, and ADR-030. Acceptance occurs through review and
merge. Implementation of validation and empirical verification of the
installation, execution, and integration boundaries remain distinct.

## Context

The runtime needs to discover independently installed executables written in
different languages without importing or invoking their code. The historical
[architecture handoff](../noctis-securitas-architecture-handoff.md), section
6.1, includes an illustrative manifest rather than a published wire format.
Task [#96](https://github.com/wesley-dean/noctis-lorica/issues/96) establishes
the installation metadata schema and its validator before filesystem discovery,
registry selection, or execution exists. Plugin authors and operators need
an unambiguous contract with deterministic rejection of invalid declarations.

Installation metadata comes from an operator-controlled installation boundary,
but its contents remain data requiring validation. Ambiguous parsing, implicit
type conversion, path normalization, or silently ignored fields could cause
different implementations to select different behavior. Noctis also needs to
retain its standard-library-only runtime and independently version the
application, installed implementations, metadata schema, and process protocol.

## Decision Drivers

- Preserve language-independent installation and extensibility without
  product-specific registration.
- Reject unsupported formats rather than accepting data with unclear meaning.
- Prevent installation metadata from becoming executable control implicitly.
- Keep ordinary validation deterministic, offline, bounded, and inspectable.
- Establish a small compatibility surface before defining operation-specific
  request and response schemas.

## Decision

### Published format and validation boundary

Publish a [Draft 2020-12 JSON Schema](../plugin-manifest-v1.schema.json),
[example](../plugin-manifest-v1.example.json), and
[manifest contract](../plugin-manifest.md). The schema describes the decoded
object. The runtime's standard-library validator also enforces raw-document
constraints that JSON Schema cannot express after decoding, including encoding,
byte length, duplicate member names, and the integer lexical representation
of the version fields.

The intended installation manifest is named `plugin.json`. Its raw content
is one UTF-8 JSON object without a byte-order mark, at most 65,536 bytes,
including surrounding whitespace. Reject duplicate member names at any
nesting level, malformed JSON, non-JSON numeric constants, trailing
non-whitespace data, and unsupported schema or contract versions. Both
version fields must be JSON integers with the value 1; booleans, strings,
and decimal or exponential representations are not interchangeable with
integers. Reject unknown members rather than interpreting them as extensions
to version one. Every declared member in the schema is required, including
the requirements object and its executable array; an empty requirements
array expresses no external executable declarations.

### Identity, compatibility, and capabilities

The plugin ID is a case-sensitive, lower-case ASCII identifier and identifies
an installed implementation, not an operator-configured instance. The display
name is human-readable printable ASCII with no leading or trailing spaces.
Use a separate opaque, nonempty ASCII implementation version token; do not
require PEP 440 or infer semantic version ordering. Version equality is exact
and case-sensitive. This permits independently released executables without
tying their release tooling to Python or inventing version-range negotiation.

The supported plugin kinds are forge, scanner, and consumer. Capabilities
are nonempty, unique lower-case ASCII identifiers, with declaration order
preserved. No product IDs or operation-name allowlist are embedded in this
validator. Syntactic acceptance of a capability does not establish that it
is supported by an operation contract, implemented by an executable, or
authorized for a configured instance. The common and kind-specific operation
contracts belong to tasks #100, #101, and #102. Additional capabilities
cannot grant execution authority merely by appearing in an otherwise valid
manifest. Unknown plugin kinds are rejected until a compatible extension is
reviewed and implemented.

### Entry point and requirements

The executable entry point is a single relative POSIX path, interpreted
relative to the manifest's installation directory by the later discovery
adapter. Its components use a deliberately narrow ASCII filename grammar;
absolute paths, empty components, dot and parent components, backslashes,
drive prefixes, control characters, and shell command strings are rejected.
No normalization is performed to convert invalid input into valid input.
The manifest validator neither resolves paths nor checks the filesystem.
Lexical acceptance cannot establish containment, permissions, executable
identity, or absence of symlink escape. Tasks #97 and #107 address these
distinct boundaries; invocation must use the validated executable identity
and no shell interpretation under ADR-009.

Requirements are an explicit unique list of external executable basenames
with the same single-component filename grammar. No paths, arguments,
environment values, package installation instructions, or version-range
expressions are accepted. The list is descriptive metadata only. It is not
a dependency installer, a PATH authorization mechanism, or proof of
availability. Requirements may be checked by later approved installation
and execution work. Credential resolution and scoped environments are
independent concerns under ADR-028 and task #115.

### Bounds and representation

Use at most 128 characters for identifiers, versions, names, and individual
executable declarations; at most 1,024 characters for the entry point; and
at most 128 entries in each declaration array. These initial limits are
deliberately generous for expected installation metadata while keeping the
parser and future inventory bounded. A discovery adapter must bound file
reads before allocating the input document; a length check after receipt
does not bound the upstream read.

Return immutable parsed metadata, preserving strings and declaration order
without coercion or case folding. A direct construction of the Python value
object is not evidence that external input was validated. Invalid manifests
raise an application-owned validation error; positive integer versions that
are not supported raise its compatibility specialization. Diagnostics use
fixed developer-controlled text without echoing manifest values; callers
remain subject to ADR-038 and must not expose raw exception contexts.
No discovery, registry, process, or CLI behavior is introduced in this task.

## Considered Alternatives

- Python entry points and import-based registration would provide convenient
  Python tooling but conflict with the language-independent process boundary
  and could execute code during inspection.
- Lenient JSON decoding, extension members, or automatic version coercion
  would make early experimentation easier but allow ambiguous or unsupported
  metadata to appear compatible. Explicit version evolution is preferred.
- Making the implementation version a PEP 440 or Semantic Versioning value
  would simplify ordering for some plugins but unnecessarily constrain
  unrelated release systems. No version ordering is needed for this task.
- A general-purpose JSON Schema runtime library would avoid some handwritten
  checks but add a runtime dependency and still require raw-document
  validation. A small standard-library validator and a published schema
  preserve the foundation's dependency policy; tests and author-side
  schema checks address drift risk.
- Allowing unrestricted filenames or implicit path normalization would
  accommodate more installation layouts but complicate diagnostics and
  reproducible validation. The initial narrow grammar is an explicit
  compatibility tradeoff, not a substitute for filesystem checks.
- Defining every operation, credential requirement, tool version predicate,
  or artifact capability in this manifest now would preempt the approved
  later contract tasks. Those decisions remain separate.

## Consequences

### Positive and expected outcome

Plugin authors can produce and inspect a versioned declarative manifest
without depending on Python. Core metadata validation is independent of
filesystem and process infrastructure. Unknown implementations of known
kinds can be described without modifying the core registry.

### Costs and risks

The strict version-one field set and lexical restrictions require explicit
migration for incompatible changes. Printable ASCII display names and narrow
path tokens exclude some otherwise valid filesystem names and international
display names. The machine-readable schema and runtime checks must remain
aligned; schema validation alone cannot establish all raw JSON constraints.
A valid manifest can still describe missing, compromised, or nonconforming
software. Operators remain responsible for trusted installations, and later
tasks must validate actual containment, availability, and executable identity.

## Compatibility and Migration

No prior manifest contract was released. This establishes version one as a
development contract; the synthetic vertical slice must validate it before
operational release. Do not silently reinterpret new fields or versions.
Any future incompatible metadata change requires reviewed compatibility or
migration semantics and an explicit schema version. Execution-contract
compatibility evolves independently. The existing CLI, package version,
runtime matrix, and dependencies remain unchanged.

## Open Questions and Follow-Ups

Verify the discovered installation layout, path containment, missing and
duplicate installations, registry selection, runtime identity, and
capability-specific conformance in their respective approved tasks.
Determine whether internationalized display names or additional requirement
metadata are justified by real plugin author needs before extending the
schema. No manifest validity result establishes production readiness or
plugin trust.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-037](ADR-037-establish-python-packaging-and-runtime-contract.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
