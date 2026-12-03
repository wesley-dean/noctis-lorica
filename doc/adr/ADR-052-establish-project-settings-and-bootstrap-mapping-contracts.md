# ADR-052: Establish Project Settings and Bootstrap Mapping Contracts

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012 distinguishes application UUIDs from forge-scoped native IDs.
ADR-013 makes the registry authoritative for identity, bindings, allocated
names and lifecycle. ADR-014 permits bootstrap preferred-name requests
before registration and UUID-specific requests afterward. ADR-015 requires
minimal generated settings that retain inheritance and preserve operator
edits. ADR-017 establishes declarative layered configuration, and ADR-046
and ADR-051 define deployment settings and explicit file loading.
Task #110 establishes the two additional decoded configuration contracts
without implementing registration, publication, or effective resolution.

## Decision Drivers

- Support zero-touch onboarding while preserving stable registry identity.
- Distinguish configuration requests from assigned names and remote bindings.
- Preserve inheritance without copying current deployment defaults.
- Validate configuration ownership and references independently.
- Protect central integration configuration, credentials and authorization.

## Decision

### Independent version-one documents

Publish separate closed, versioned project settings and bootstrap mapping
documents, with examples and decoded JSON schemas. Both require an exact
integer schema_version of 1 and a deployment_id matching independently
validated deployment settings. Reject unknown fields and invalid versions.
The caller supplies finite acyclic decoded JSON; future file-loading
composition must preserve ADR-051's strict raw JSON boundary.

A project document requires project_id and overrides in addition to the
common fields. Store it under the application-owned UUID, with the document
UUID checked against an independently supplied registry identity. Use the
same canonical lower-case hyphenated non-nil representation as ADR-045.
Do not infer identity from a filename, repository name or supplied settings
alone. The configuration cannot assign or replace UUID, native source ID,
allocated name, lifecycle, credentials or consumer bindings.

### Overrides and inheritance

A minimal project document contains an empty overrides object. It records no
concrete inherited defaults. Optional project-wide fields are enabled,
timeout_seconds, workers and preferred_name. Optional scanners and consumers
objects are keyed by configured instance ID of the matching kind; each
allows enabled, timeout_seconds and workers. Omitted fields, absent entries,
and empty override objects inherit rather than creating a separate default.
Explicit false is retained. Null is invalid; numeric fields follow ADR-046
bounds. These are declarations only: true cannot grant permission or
override a deployment/instance disable, destination allowlist or source
scope. Task #111 establishes actual precedence and deny semantics.

Do not permit arbitrary integration-specific overrides, credentials,
account scopes, endpoints, storage paths, scanner image or central scanner
configuration paths in project documents. Plugin-specific settings remain
in the independently validated configured instance under ADR-046.
In particular, the operator can set the central MegaLinter YAML location
in scanner instance configuration, while a project cannot substitute a
repository-local or alternate configuration. A broader project-specific
integration configuration contract would require an explicit decision,
including validation of merged settings and protection of deployment policy.

### Bootstrap mappings and preferred names

A bootstrap document requires a mappings array. Each record contains only
forge_instance_id, native_id and preferred_name. The installation must
exist among configured forge instances, including disabled instances as
declarations rather than authorized sources. Native IDs are opaque text
using the ADR-044 representation. Equal native IDs on different installations
are independent. Reject duplicate composite keys and exact duplicate preferred
names within the document instead of silently choosing a winner.

Preferred names are nonempty text of at most 1,024 characters with no
boundary whitespace or Unicode category C characters; native IDs use the
same lexical bounds. Preserve spelling and case. This is not the final
allocation grammar or a filesystem path: the later allocator must validate
destination-specific syntax, canonicalization and occupancy. Exact duplicate
requests are rejected here; case-folded or other destination-specific
collisions remain the allocator's responsibility.

Bootstrap requests are for initial registration, not an authority to change
existing assignments. UUID-specific preferred_name is a request for
reconciliation after registration. Neither may rename, adopt, merge, delete
or associate remote objects implicitly. Explicit conflicts are errors, not
automatically suffixed names. No allocator, registry mutation, file
generation or remote interaction is introduced by this task.

### Validation boundary

Use pure standard-library validators consuming independently validated
deployment settings and, for project settings, the expected UUID. Validate
ownership, closed shapes, instance kinds, limits and duplicate mappings
without modifying inputs. Use fixed configuration error messages that
do not reflect operator values. The published schemas describe decoded
structure; cross-document references, exact integer representation, Unicode
restrictions and duplicate composite identities require supplemental checks.
This validation cannot prove trusted provenance, name availability,
current authorization, or absence of arbitrary secrets in opaque text.

## Considered Alternatives

- Copying deployment defaults into every project file would freeze settings
  and impede later inheritance.
- Repository path or account-keyed project files would couple lifetime
  identity to mutable metadata or access paths.
- Allowing project settings to replace registry-owned identities or consumer
  bindings would bypass required coordinated reconciliation.
- Arbitrary per-project integration dictionaries would expand the authority
  boundary before the merge and trust contract was defined.
- A single unversioned name mapping would mix bootstrap and already
  registered identity lifecycles and obscure duplicate identity handling.

## Consequences

Operators have distinct inspectable configuration shapes and can request
preferred names without directly assigning identities. Empty project
overrides are valid and preserve later inheritance. The initial override
surface is deliberately narrow; additions require deliberate review.
Configuration validation alone cannot establish that a requested name is
available, an instance is runnable, or a project is eligible.

## Compatibility and Migration

These are the first version-one project and bootstrap configuration contracts.
The historical examples are illustrative rather than compatibility promises.
No existing deployment shape, credential contract, CLI or dependency changes.
An incompatible future change must follow versioning and migration governance.

## Open Questions and Follow-Ups

Implement layered resolution under #111 and preserve safe effective
configuration under #112. Feature 4 owns durable UUID allocation, registry
identity selection, collision handling, generation and preservation of
operator project files, and explicit adoption or reconciliation.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-015](ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
