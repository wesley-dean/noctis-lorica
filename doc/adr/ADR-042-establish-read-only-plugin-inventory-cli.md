# ADR-042: Establish Read-Only Plugin Inventory CLI

Date: 2026-12-03

## Status

Accepted

## Context

ADR-007 requires inspection of installed plugins independently of execution.
ADR-039 through ADR-041 establish the manifest, filesystem discovery, and
registry contracts. Task #99 exposes that inventory to operators and
automation. The historical handoff proposes `noctis plugins list`; deployment
configuration resolution remains Feature 3 work. ADR-038 governs exit statuses
and safe diagnostic presentation.

## Decision Drivers

- Provide an observable, read-only inspection command before operational phases.
- Preserve explicit operator-controlled installation boundaries.
- Offer deterministic structured output independent of human presentation.
- Reject incomplete or ambiguous inventory without exposing raw error details.

## Decision

Expose `noctis plugins list` with at least one repeatable
`--plugin-root PATH` option and optional repeatable `--exclude-root PATH`
options. The caller explicitly authorizes those roots and must name all known
untrusted source and artifact boundaries. Omitted exclusions mean none are
known. The command has no implicit roots or configuration/environment lookup.
The filesystem adapter applies ADR-040 unchanged. These flags are an explicit
inspection interface, not a substitute for Feature 3 configuration resolution.

The console composition boundary discovers installations, constructs an
immutable registry with no instance bindings, and renders through the
application-owned registry port. It never selects or invokes an instance.
Include unconfigured implementations. Do not resolve external executable
requirements, credentials, integration settings, or operational resources.

Use `--format text` (default) for one line per installed implementation, or
`--format json` for a single JSON document. JSON output has an independent
integer `schema_version` of 1 and a `plugins` array. Each record contains
`id`, `kind`, `version`, `contract_version`, `capabilities`, and
`required_executables`. Field values reflect validated metadata; array order
within a manifest is preserved, and records are sorted lexically by ID.
The JSON output version is distinct from the manifest and executable protocol
versions. Human output is not a machine parsing contract. Do not include
display names, filesystem paths, instance settings, or credential references
in either output. Metadata is declarative and does not establish operation
conformance, authorization, or executable identity.

An empty successful inventory is represented by an empty JSON array or a
fixed human message. Complete discovery, registry validation, and rendering
before writing the inventory. Discovery or registration failure emits no
inventory, uses status one and fixed category-specific stderr diagnostics.
Malformed manifests, incompatible manifest versions, duplicate implementation
IDs, other registration failures and filesystem discovery failures are
distinguished. Add a duplicate-ID specialization of the existing registry
validation error to avoid interpreting arbitrary exception strings. Preserve
ADR-038's existing error categories and exit statuses; do not introduce the
broader diagnostic normalization assigned to #106. I/O failure during output
itself cannot guarantee that already-written bytes are withdrawn.

Missing required options, unknown commands/options, invalid formats and
combining top-level version reporting with a command are syntax errors
(status two). Help and version reporting perform no discovery. No-argument
invocation continues to report unavailable functionality. No configuration
failure is synthesized for absent command arguments.

## Considered Alternatives

- Default or ambient installation roots would make inspection convenient but
  weaken the explicit trust boundary before deployment configuration exists.
- A JSON-only command would support automation but omit the requested human
  inspection surface; a text-only command would invite fragile parsing.
- Returning paths and full manifest objects would expose unnecessary
  installation metadata and couple consumers to the manifest wire format.
- Partial inventory on invalid installations would obscure ambiguity and
  contradict the fail-closed discovery and registry contracts.
- Matching error-message strings would couple the CLI to arbitrary
  exception content and undermine the diagnostic trust boundary.

## Consequences

Operators can inspect explicitly selected installations in a standalone
process without loading credentials or running plugins. JSON consumers have
a versioned result contract. The initial interface requires explicit roots
and exclusions; the operator remains responsible for deployment trust,
including source/artifact separation. Successful inspection is not proof of
operational readiness, plugin conformance, or favorable security posture.

## Compatibility and Migration

Existing help, version, and failure exit semantics remain governed by ADR-038.
The command and its JSON result are new contracts. Future incompatible
machine-output changes require an explicit version and review. The manifest
wire format and discovery and registry contracts remain unchanged except
for the backward-compatible duplicate-error specialization.

## Open Questions and Follow-Ups

Feature 3 owns resolved configuration and authorized composition. Tasks
#100–#102 define operation contracts; #103 and #107 govern execution and
identity, and #106 owns broader diagnostic normalization. Installed-artifact
and live integration compatibility remain separately verified.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
