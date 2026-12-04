# ADR-064: Establish Read-Only Project Inspection Commands

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012, ADR-013 and ADR-016 establish persistent project identities,
lifecycle and historical reservations.  ADR-060 and ADR-061 establish
the domain records and complete observed-inventory reader.  ADR-038
requires fixed safe diagnostics, while ADR-028 and ADR-058 protect
credentials.  Task #133 exposes registry inspection without implementing
initialization, reconciliation, mutation or effective project configuration.

The registry currently records observed upstream archival separately
from internal lifecycle.  Its version-one record does not contain a
persisted source availability observation.  Inspection must not infer
availability from lifecycle, archival or registry presence.

## Decision Drivers

- Allow operators to inspect protected registry state without editing it.
- Require independent expected storage and registry identities.
- Reject ambiguous selection instead of prioritizing one interpretation.
- Preserve stable output and complete historical associations.
- Do not acquire credentials, probe writes or contact integrations.

## Decision

### Commands and composition

Expose noctis projects list and noctis projects show UUID_OR_NAME.
Each requires explicit --storage-root, --deployment-id, --storage-id,
and --registry-id options.  Both UUIDs identify independently expected
state, not values discovered from the candidate filesystem.  They are
administrative identities, not credential values.  No deployment file
or ambient environment is consulted.  This is a standalone inspection
composition until the later configured preflight and project composition
tasks establish their own inputs.

Use the ADR-055 lexical path, descriptor-relative root traversal,
marker and world-writable-root checks without executing its write probe.
Pass the resulting read-only local StorageIdentity to JsonRegistryReader,
which reopens and revalidates it.  This observation is not evidence of
write readiness.  The operator must arrange stable trusted storage and
applicable reader/writer coordination; the commands do not establish
distributed locking.

Validate the complete observed inventory under ADR-061 before filtering
or lookup.  A missing or invalid expected registry is an error, never an
empty result.  Do not initialize or repair storage, load credentials,
run plugins, or consult remote services.  Filesystem-managed access
timestamps may change during reads.

### Selection

List accepts --state all, active, archived or deleted.  The default is
all.  Return records in canonical UUID order.  A valid initialized
registry with no matching projects succeeds with an empty result.

Show selects by exact project UUID or current allocated name.  Compare
names using ADR-063 ASCII-case-insensitive equality; do not slugify or
Unicode-normalize names.  Consider the union of UUID and name matches
across all lifecycle states.  Require exactly one distinct project.
Case-variant allocations or a name matching another project's UUID
may be ambiguous.  Report ambiguity rather than silently preferring a
UUID-shaped selector.  Historical names remain reservations and are
displayed, not used as alternate lookup aliases.  Path lookup remains
task #134.

### Presentation and diagnostics

Both commands accept --format text or json, defaulting to text.
JSON uses an independent inspection envelope with schema_version 1,
and projects (an array) for list or project (one object) for show.
The projection includes project UUID, allocated name, lifecycle,
source binding, observed source metadata, current consumer bindings,
historical source and consumer bindings and historical names.
Preserve persisted collection order.  Include observed_availability
with the value unknown until a governed persisted observation exists.
The upstream archival flag is displayed independently and cannot
be interpreted as availability or operational eligibility.

Text renders the same selected fields with labeled JSON-escaped values.
Both formats escape non-ASCII text rather than emitting terminal
control sequences.  Apply the ADR-058 structural disclosure guard
to the complete selected projection before rendering any output.
Do not acquire known credentials for comparison or claim that arbitrary
opaque metadata is free of undiscoverable secrets.  Registry inspection
output contains sensitive administrative metadata: it belongs in trusted
operator contexts, not ordinary logs or public diagnostics.

Successful inspection returns zero.  Unknown or ambiguous selectors
and invalid registry state return one with distinct fixed diagnostics.
Malformed CLI syntax returns two; invalid or unavailable expected
storage configuration follows the existing ConfigurationError mapping
to three.  Other application failures, including recognized disclosure,
follow the fixed existing diagnostic boundary.  Do not reflect selectors,
paths, exception text or raw record content in errors.

## Considered Alternatives

- Running write preflight would unnecessarily modify storage and prevent
  inspection of a protected read-only filesystem.
- Deriving expected identities from the candidate marker would defeat
  the independent identity check.
- Giving UUID-shaped selectors unconditional precedence would conceal
  collisions with allocated names.
- Reporting active projects as available would conflate lifecycle with
  observation and invent evidence.
- Printing raw registry documents or exception messages would expose
  uncontrolled data and make presentation dependent on storage format.

## Consequences

Operators can inspect a complete locally validated registry, including
tombstones and historical associations, without application writes.
A selected result is not a fresh remote observation, authorization
decision or evidence of distributed snapshot isolation.  Full inventory
validation remains bounded by ADR-061; the disclosure guard also
enforces its own traversal limits.  Missing individual records prior
to the read remain undetectable without independent membership evidence.

## Compatibility and Migration

No existing registry schema, plugin contract or configuration schema
changes.  Existing CLI commands retain their behavior.  The version-one
inspection envelope is distinct from persisted records and not suitable
for import or replay.  Later availability observations must use a
governed record contract; do not silently reinterpret unknown.

## Open Questions and Follow-Ups

- Task #134 adds source path lookup and effective project configuration.
- The discovery and registry mutation tasks must establish durable
  availability observations and their provenance before inspection can
  report them as known.
- Task #119 and the coordination work must establish configured
  composition and shared-storage behavior.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-063](ADR-063-establish-deterministic-project-name-candidates.md)
