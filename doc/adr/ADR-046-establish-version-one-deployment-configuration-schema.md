# ADR-046: Establish Version-One Deployment Configuration Schema

Date: 2026-12-03

## Status

Accepted

## Context

ADR-017 establishes versioned declarative JSON, configuration ownership,
precedence and secret-free resolved snapshots. ADR-018 delegates persistent
storage to the operator. ADR-028 and ADR-031 require explicit credential
references, narrow authorization and independent deployments. ADR-039
through ADR-045 define plugin identities, instance selection, operation
contracts and transport limits. Task #108 establishes the deployment-level
schema before file loading (#109), project overrides (#110), and scoped
credential resolution (#115). Completing #108 and #115 is explicitly
authorized to unblock Feature 2.

The historical handoff gives illustrative settings, not a released schema.
The initial contract must support multiple forge installations and accounts,
scanner settings and approved consumer instances without embedding vendor
configuration or credentials into the application core.

## Decision Drivers

- Establish an inspectable and versioned operator-owned deployment contract.
- Distinguish plugin implementation, configured instance, forge installation,
  account and credential reference identities.
- Fail closed for unsupported versions, ambiguous identities, unsafe path
  forms, and unvalidated integration-specific settings.
- Preserve independent storage and authorization boundaries without claiming
  that a valid document establishes actual isolation or access.
- Support the current executable contracts without implementing later tasks.

## Decision

### Deployment shape and identities

Publish the [version-one JSON schema](../deployment-v1.schema.json) using
Draft 2020-12, with [minimal](../deployment-v1.minimal.json) and
[multi-instance](../deployment-v1.multi.json) synthetic examples. Require
the integer schema version 1. Reject other positive integer versions as
incompatible and reject malformed versions, missing required fields and
unknown core fields. No silent version negotiation or migration.

Require deployment_id, enabled, storage, plugins, execution, policy, and
instances. The exact fields and bounds are documented in the
[deployment contract](../deployment-configuration.md). Identifiers use the
ADR-039 lower-case ASCII grammar. Deployment IDs are operator-assigned
stable administrative references, not global identities or authorization.
Configured instance IDs are unique across all kinds within the deployment.
Each instance declares its implementation ID, kind, enable flag, required
capabilities and integration-specific configuration. Several instances
may select the same implementation. Compatibility with discovered
implementations remains an independent registry check under ADR-041.

For forge instances, require a stable forge installation ID unique within
the deployment and a nonempty list of accounts with unique IDs within that
installation. One configured forge instance represents one installation;
multiple accounts belong inside it. Account identity and implementation
identity are not repository identity. Require account credential_id,
explicit exact namespace allowlist, repository include and exclude arrays.
Namespace entries do not support wildcards. Include and exclude are
repository-pattern declarations applied to fully qualified canonical paths.
An empty include permits no repositories; exclusions win. The namespace
allowlist is an independent mandatory upper boundary. Pattern evaluation,
case sensitivity and account-selection ordering require their own governed
implementation; this task does not interpret patterns or authorize any
operation.

For consumer instances require credential_id. Scanner instances have no
credential-reference field. Require policy.allowed_consumers to name only
configured consumer instances; an empty array authorizes no destinations.
These declarations are necessary but insufficient for export. The operation
layer must enforce deployment and source scope, destination authorization,
current lifecycle, enable flags and applicable exclusion policy. No
destination is approved merely because it is installed or configured.
The deployment policy has explicit Boolean archive, fork and private
eligibility flags; false disables inclusion. Do not infer authorization
from any true flag.

### Storage and execution settings

Require an operator-managed absolute persistent root and separate absolute
workspace root, and an explicit positive retention_days value (maximum
36,500). This is a representable retention setting, not an automatic
deletion policy. Publication, preservation, retention, storage identity,
mount checking, locking and recovery remain separately governed. Paths use
absolute non-root POSIX forms without empty, dot, parent or backslash
components. Require at least one explicit plugin search path and explicit
excluded_roots array. Reject lexical overlap among plugin search roots or
between a search root and any excluded root, persistent root or workspace
root. The composition boundary must add the storage and workspace roots to
the discovery exclusions. Operator-supplied exclusions must include all
other known source or artifact roots. The pure check does not resolve
symlinks, bind mounts or filesystem permissions and cannot establish trust.

Require explicit deployment execution timeout_seconds and workers. Timeout
is a positive integer no greater than ADR-043's 86,400-second ceiling.
Workers are positive integers no greater than 256; this is a schema ceiling,
not a recommended concurrency level. Each instance may specify either
override; absent means inherit the deployment value. No default value is
implied by the examples. Actual resources and coordination must be validated
before execution under ADR-025.

### Configuration ownership, inheritance and validation

The current document describes deployment and configured instances only;
do not persist registry, checkpoints, source bindings, assigned project
UUIDs, or secret values here. Preserve ADR-017's precedence: explicit
runtime/CLI overrides, then environment, then JSON, then built-in defaults.
Absent instance overrides inherit, explicit false remains false, explicit
null is invalid for the core fields, and explicit empty arrays mean empty
rather than missing. Arrays replace, not implicitly concatenate. A lower
level may narrow authorization but may not expand it beyond deployment
policy. A false deployment or instance enable flag blocks affected execution
regardless of otherwise permissive overrides. Effective resolution, override
parsing, and project/bootstrap documents remain assigned to #109 and #110;
no precedence or project-file engine is added here.

Keep vendor-specific settings in the instance configuration object. A
trusted implementation-specific schema collaborator must validate the
closed nonsecret settings contract and endpoint policy before use; it
must not execute arbitrary plugin code or load validation logic from
untrusted source. The example scanner settings include image, tag and
central native MegaLinter YAML config_path, which must remain configurable
without hardcoding that integration into the core. The example is not an
operational configuration or evidence that an image tag exists. Actual
plugin schemas, integration-specific requirements, and path resolution
within those schemas are later adapter responsibilities.

Use explicit credential_id references only in the governed account and
consumer fields, with bounded identifier syntax. Values are references,
not bearer credentials; resolve them only through the scoped provider.
Reject conventional secret-bearing fields recursively within integration
configuration (including common token, password, key and authorization
names). This is defense in depth. No lexical or schema validation can
prove arbitrary strings secret-free or distinguish a syntactically valid
secret from an opaque reference. Require independently validated nonsecret
settings and trusted operator provenance; reject credential-bearing
endpoints, raw credentials or unapproved fields at the applicable schema
boundary. No actual credential value belongs in any deployment document,
snapshot, argument or diagnostic.

Provide a pure standard-library decoded-data validator with fixed
developer-controlled error categories. Validate core field types and
cross-record identity/reference invariants before calling any collaborator.
Nonempty integration settings without a trusted validator fail closed.
If supplied, the collaborator validates even empty objects and receives
a copy. A structurally valid empty object without a collaborator does not
prove an implementation has no required settings. Collaborator errors
become fixed configuration errors without reflecting input. The JSON
schema describes decoded shapes; exact integer representation, Unicode
restrictions, lexical overlap, ID uniqueness by key, references, and
plugin settings validation impose supplemental constraints. Raw document
encoding, duplicate JSON members, file size, depth and loading belong to
#109. The decoded validator assumes finite JSON-decoded acyclic data.

## Considered Alternatives

- Vendor-specific top-level fields would tie the core to current products
  and make future integration configuration depend on core edits.
- One universal credential field or inherited parent environment would
  obscure the account/consumer boundary and expose unrelated secrets.
- Keying instances solely by implementation ID would prevent multiple
  independent accounts or deployments using one integration.
- Implicit namespace enumeration or default destination selection would
  turn visibility into authorization.
- A generic open settings object accepted without independent validation
  would leave arbitrary secrets and unknown fields unchecked.
- A runtime JSON Schema dependency is not needed for the initial core
  contract. Publish a standard schema for external tooling and retain
  a small explicit standard-library validation boundary.

## Consequences

Operators and later tasks have a concrete versioned schema with stable
identity, storage, authorization and credential-reference surfaces. Strict
initial requirements make ambiguity visible and may require explicit edits
as capabilities evolve. Full configuration readiness depends on loading,
effective resolution, plugin schema validation, storage preflight,
authorization, registry composition and scoped credentials. Schema
acceptance is not operational validation.

## Compatibility and Migration

This is the first deployment schema version. Historical examples were
illustrative and have no released compatibility guarantee. The common
plugin envelopes and instance-binding contracts remain unchanged.
Incompatible changes require reviewed versioning and migration. No
imported standards, runtime dependencies, or repository ruleset changes
are introduced.

## Open Questions and Follow-Ups

Implement raw file loading and safe diagnostics in #109 and bootstrap and
per-project settings in #110. Complete scoped credential port/environment
construction in #115, then resume Feature 2 #103. Verify real integrations,
storage isolation, authorization, pattern semantics and effective
configuration before claiming operational deployment support.

## Related Decisions

- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
