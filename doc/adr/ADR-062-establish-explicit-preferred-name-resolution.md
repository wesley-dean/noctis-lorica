# ADR-062: Establish Explicit Preferred-Name Resolution

Date: 2026-12-03

## Status

Accepted

## Context

ADR-014 distinguishes preferred-name requests from automatic name allocation
and requires explicit conflict handling.  ADR-052 defines separate bootstrap
and UUID-keyed project settings; ADR-053 preserves a preferred-name request
as metadata rather than assigning a name.  ADR-060 and ADR-061 establish
the registry identity and reservation model.  Task #125 implements the pure
decision boundary between these declarations and later allocation or
reconciliation.

A bootstrap mapping is scoped to first registration.  Once a UUID exists,
changing the bootstrap document must not rename its project or imply that
a matching destination object belongs to it.  Existing assignments must
remain stable across changes in repository names, paths and configuration.

## Decision Drivers

- Preserve the registry as authority for allocated names.
- Resolve exact native identity independently of account and source path.
- Distinguish first-registration requests from UUID-specific reconciliation.
- Reject explicit conflicts rather than choosing another name silently.
- Preserve historical reservations, including deleted project tombstones.
- Keep this use case independent of filesystem and destination operations.

## Decision

Use a pure resolution function accepting independently validated deployment
settings, an exact source binding, the complete observed registry record
tuple, and optional decoded bootstrap and project configuration documents.
Revalidate supplied documents with ADR-052 validators and validate global
registry invariants under ADR-060.  Do not infer a UUID from a project
configuration document.  Find the existing project by current source
binding, and reject use of a historically reserved source as a new source.

For a source without a current registry record, require its installation
to be configured and reject any UUID-keyed project document.  If an exact
bootstrap declaration exists, return preferred with the requested name;
otherwise return automatic, without allocating a name.

For an existing project, preserve the allocated name and UUID in every
result.  A supplied project document must match that UUID.  Its explicit
preferred_name takes precedence over any bootstrap declaration: equality
with the allocation means retain; a different name produces reconcile.
Without a UUID-specific override, a missing or matching bootstrap
declaration means retain.  A differing bootstrap declaration produces
bootstrap_drift, an advisory requiring a UUID-specific declaration before
reconciliation.  It is not itself a rename request that can be executed.
Removal of a declaration does not reset or release an allocated name.

For a proposed new or changed name, reject exact collisions with any
current or historical allocated name, including the selected project's
own retired names, archived and deleted projects, and another
unregistered source's bootstrap claim.  Bootstrap declarations for sources
already registered or historically reserved are not fresh claims.  Reject
duplicate bootstrap identities and explicit names via the existing
validator.  Retaining an existing assignment is not a new allocation.

Return immutable NameResolution values containing an action and optional
project UUID, allocated name and requested name.  Suppress their default
value-bearing representation.  Errors use fixed diagnostics without
reflecting configured values.  Preserve exact opaque spelling and case;
no normalization, suffixing, filesystem interpretation or remote
adoption occurs here.

The resolution checks the supplied registry and bootstrap document only.
It cannot detect unprovided competing UUID-specific overrides, remote
occupancy, destination-specific collation or concurrent changes.
Later allocation and reconciliation must revalidate under coordination
and enforce destination rules, identity, lifecycle and authorization.
A disabled or archived source is not made eligible by resolving a name.

## Considered Alternatives

- Applying bootstrap changes to existing assignments would violate the
  lifecycle distinction in ADR-052 and risk implicit remote renames.
- Silently ignoring changed bootstrap declarations could conceal an
  operator's intended change; advisory drift makes the mismatch visible
  without granting mutation authority.
- Auto-suffixing explicit names would hide configuration conflicts and
  contradict ADR-014.
- Treating a same-named destination as an existing association would
  substitute a label for a native identity and risk merging findings.
- Combining resolution with destination calls or registry writes would
  bypass the independently approved coordination and reconciliation tasks.

## Consequences

### Positive and expected outcome

First-registration naming and subsequent reconciliation have explicit,
inspectable outcomes.  Existing allocations and historical reservations
are protected without adding configuration or registry schema fields.

### Costs and risks

A stale bootstrap declaration may require operator attention.  Exact
comparison alone cannot establish destination-compatible uniqueness.
The resolver must consume a complete observed snapshot; its result may
become stale before mutation.  Coordination and current authorization
remain essential.

## Compatibility and Migration

No persistent schema, configuration precedence for unrelated fields,
plugin contract or CLI changes are introduced.  Existing allocations
are never recomputed by this function.  The result is an inert request
contract for later approved allocation and reconciliation work.

## Open Questions and Follow-Ups

- Task #127 establishes deterministic automatic slug and suffix allocation.
- Task #128 coordinates registry and destination occupancy.
- Task #126 implements explicit reconciliation of persistent names.
- Verify destination-specific syntax, collation, competing requests and
  remote adoption in the applicable later tasks.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
