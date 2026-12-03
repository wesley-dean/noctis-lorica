# ADR-041: Establish Plugin Registry and Instance Selection

Date: 2026-12-03

## Status

Accepted

## Context

ADR-003 requires application-owned ports rather than dependencies on individual
integrations. ADR-007 separates installed implementations from stable configured
instances and requires explicit rejection of ambiguity. ADR-039 defines the
manifest format; ADR-040 defines filesystem discovery and its trust boundary.
The discovery adapter now provides immutable observations, but it intentionally
does not resolve duplicate IDs or bind configured instances.

Task #98 establishes the registry and selection contract before the CLI
inventory, operation-specific contracts, and configuration subsystem exist.
Operator settings, credential references, lifecycle controls, and authorization
remain independently governed.

## Decision Drivers

- Keep discovery, registration, selection, and execution separate.
- Support multiple configured instances of one installed implementation and
  inspect implementations that are not configured.
- Reject incompatible or ambiguous records without choosing a fallback.
- Preserve dependency direction and deterministic, offline testability.
- Do not turn capability declarations into authorization.

## Decision

### Application port and snapshot

Define an application-owned read-only Python protocol, `PluginRegistry`, with
inventory, configured-instance enumeration, and explicit selection operations.
The initial implementation is an immutable in-memory snapshot scoped to one
deployment. Construct it from discovery observations and explicit instance
bindings; no global registry or mutable registration API is introduced.
A new configuration or discovery result requires a new snapshot.

Use a structural observation protocol containing manifest metadata and
absolute manifest and executable paths. The registry does not import the
filesystem adapter. The adapter or composition boundary remains responsible
for establishing authorized discovery roots, filesystem containment, and
provenance under ADR-040. Structural conformance alone is not evidence of
those properties.

Revalidate typed metadata using the same field checks as ADR-039 rather than
assuming a Python dataclass constructor performed validation. The raw JSON
encoding, byte limit, and duplicate-member checks still belong to the raw
parser. Typed validation requires built-in immutable field types and does
not establish the provenance of the original document. Verify that observed
paths are absolute, contain no parent traversal or NUL, and agree lexically
with the manifest filename and declared relative entry point. Do not access
or resolve the filesystem during registration. These paths are observations,
not durable executable identities.

Reject duplicate implementation IDs, even identical records or records of
different kinds sharing an ID. Do not choose based on discovery order, version
ordering, or kind. Return all installed registrations, including unconfigured
ones, in lexical implementation-ID order. Preserve manifest declaration order
inside each registration.

### Configured instances

A binding contains an explicit instance ID, implementation ID, expected kind,
and a tuple of required capability identifiers. Instance IDs use the bounded
lower-case ASCII identifier grammar from ADR-039. They are unique within the
deployment snapshot and occupy a namespace separate from implementation IDs.
An instance ID may equal an implementation ID, but the lookup namespaces
remain distinct.

Multiple instance IDs may refer to the same installed implementation. Reject
duplicate instance IDs, references to absent implementations, invalid kinds,
invalid or duplicate capability requirements, and requirements not declared
by the referenced implementation. Return configured instances in lexical
instance-ID order. No implicit instance is created for an installed plugin.
The stable ID and its continuity across configuration changes are the
operator's responsibility; persistence and migration are separate concerns.

The binding's required capabilities are compatibility constraints, not an
authorization allowlist. The registry does not store credentials, endpoint
settings, or project scopes. An empty tuple means no additional capability
constraint beyond the required kind. These are typed application inputs,
not the public JSON configuration schema, which is governed by ADR-017.

### Selection and failure semantics

Select by exact configured instance ID, expected kind, and explicit tuple of
required capabilities. A kind-only request uses an empty tuple. Every
requested capability must be declared by the selected implementation; reject
unknown instance IDs, wrong kinds, invalid requirements, and undeclared
capabilities. Do not select an alternative instance or implementation on
failure. Inventory inspection is not selection.

Capability tokens remain syntactic declarations under ADR-039. The registry
does not recognize or implement an operation vocabulary before tasks #100
through #102. It cannot establish plugin conformance or permission to perform
an operation. Subsequent use cases must enforce current authorization,
credential scope, and executable identity.

Build the complete snapshot or fail without exposing a partial registry.
Invalid or incompatible manifests retain their existing error categories.
Invalid registration sets and bindings raise an application-owned registry
validation error; unsuccessful selection raises a selection error. Messages
use fixed developer-controlled text without reflecting input values. ADR-038
governs presentation, and #106 retains responsibility for broader diagnostic
normalization.

## Considered Alternatives

- Hardcoded product registrations would couple the core to known integrations
  and contradict ADR-003 and ADR-007.
- First-match duplicate handling or automatic compatibility fallback would
  make selected behavior depend on installation order and could silently
  change the operator's intended target.
- A single namespace for implementation and instance IDs would prevent
  independent instance naming and confuse installation identity with configured
  deployment identity.
- A mutable global registry would complicate reproducible configuration and
  create shared-state hazards. An immutable deployment snapshot meets the
  current needs without speculative persistence or synchronization.
- Rechecking filesystem trust at the application port would duplicate
  infrastructure policy and still not establish identity at invocation time.
  Instead, revalidate value-level consistency and preserve the explicit
  discovery and invocation trust boundaries.
- Treating advertised capabilities as permission to invoke operations would
  collapse compatibility and authorization, contrary to ADR-028 and ADR-031.

## Consequences

The application can inspect compatible installed implementations and bind
several independent configured instances without invoking plugins. The
registry port is suitable for deterministic synthetic tests and subsequent
composition. The strict initial identifier and duplicate policy requires
explicit operator reconciliation of conflicting configurations.

Typed revalidation protects record invariants but cannot reconstruct raw
manifest evidence. Discovery provenance, actual executable identity,
operation conformance, current authorization, and deployment isolation remain
independent obligations. No production integration claim follows from
registry acceptance.

## Compatibility and Migration

The accepted version-one manifest wire format and filesystem discovery
interface remain unchanged. The raw manifest parser and typed revalidation
share the same field validator. This is the first application registry
contract; no existing public configuration fields, persisted bindings,
or operational commands are migrated by this change. Changes to the
selection contract or instance identity rules require review.

## Open Questions and Follow-Ups

Implement CLI inventory in #99, operation contracts in #100 through #102,
invocation in #103, diagnostic normalization in #106, and executable
identity in #107. Feature 3 owns configuration resolution, credential
scoping, and their authorized composition. Verify the synthetic vertical
slice before claiming operational compatibility.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
