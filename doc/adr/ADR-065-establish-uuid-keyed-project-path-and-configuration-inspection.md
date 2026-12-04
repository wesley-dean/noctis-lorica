# ADR-065: Establish UUID-Keyed Project Path and Configuration Inspection

Date: 2026-12-03

## Status

Accepted

## Context

ADR-012 makes application UUIDs authoritative for durable project paths.
ADR-017 and ADR-052 define deployment and project settings; ADR-053 and
ADR-054 govern resolution and redacted inspection.  ADR-055, ADR-061 and
ADR-064 establish independent storage identity and read-only registry
inspection.  Task #134 composes these existing boundaries without
introducing registration, mutation or live integration.

## Decision Drivers

- Keep filesystem locations independent of mutable display and source names.
- Use the configured persistent root, not a guessed or default location.
- Distinguish absent paths from invalid or unsafe storage.
- Reuse the existing strict configuration loader and allowlisted projection.
- Reject ambiguous identity selection without creating project state.

## Decision

Expose noctis projects locate SELECTOR and noctis projects config SELECTOR.
Both require --config PATH, --storage-id UUID and --registry-id UUID.
Load the explicit deployment JSON under ADR-051 and derive the root and
deployment identity from that validated document.  The expected storage
and registry UUIDs remain independent operator inputs, not values read
from candidate markers.  Retain the existing list/show command contracts.

Validate the complete observed registry before selecting a project.
Extend ADR-064 selection for these two commands with exact current
namespace/name source path matching.  Consider the union of exact UUID,
ASCII-case-insensitive allocated name and exact source path matches across
all lifecycle states.  Reject zero or multiple distinct matches, including
same paths across forge installations.  Historical names and bindings are
not aliases.  A selection does not authorize operational processing.

### Locate

Derive these locations only from the selected registry UUID and configured
persistent root:

- registry/projects/<uuid>.json
- config/projects/<uuid>.json
- reports/<uuid>/

Return an independent version-one JSON projection with project_id and
paths, whose labeled entries contain path and present fields.  Text is
the default; --format json selects JSON.  Text escapes path strings.
Apply the structural disclosure guard before output; path output is
administrative information for a trusted operator, not ordinary logging.

Reopen the expected root and use descriptor-relative no-follow checks
for path components.  Require suitable same-device directories and
protected single-link regular files, as in ADR-061.  Absent settings
or report paths are reported as absent, not created.  Missing selected
registry records and unsafe or inaccessible entries fail the command.
Presence does not validate report artifacts or settings contents and
does not establish future existence.  No run or generation path is
inferred.  Stable trusted access and applicable coordination across
selection and inspection remain operator prerequisites.

### Effective configuration

Read only the selected UUID-keyed project settings file under the
verified root.  Use the protected bounded read primitive and the
ADR-051 strict JSON decoder, with the existing 1 MiB configuration
limit.  Reject missing settings instead of fabricating inherited
defaults or creating a skeleton.  An existing valid empty overrides
object is the supported inheritance declaration.

Resolve deployment, project, environment and explicit runtime overrides
through ADR-053, validating the document against the independently
selected UUID.  Accept the same explicit override options as config
show.  Emit only ADR-054's existing redacted JSON projection: do not
include UUIDs, preferred name values, paths, credentials or references.
No credential provider or plugin is invoked.  Nonempty integration
settings remain unsupported in standalone inspection until trusted
production schema collaborators exist.

Both commands use the existing ADR-038 diagnostic boundary.  Neither
creates directories, writes settings, initializes the registry, performs
write preflight or contacts a service.  Access-time metadata may change.
The resulting configuration is not evidence of current source
availability, operational authorization or a runnable deployment.

## Considered Alternatives

- Deriving paths from allocated names or forge paths would break stable
  storage identity after a rename and risk path interpretation.
- Accepting an arbitrary project settings path could bypass the UUID
  selection and ownership contract.
- Treating a missing settings file as an empty override would conceal
  missing existing state.
- Printing raw effective settings would violate ADR-054.
- Performing write preflight or remote discovery would exceed read-only
  inspection scope.

## Consequences

Operators can locate expected persistent paths and inspect inherited
settings without changing state.  Shared-storage coordination, production
integration validation, durable availability observations and recovery
remain separate.  Path inspection is a local observation, not an atomic
distributed snapshot.  A structural disclosure guard cannot prove that
arbitrary opaque path text contains no secret.

## Compatibility and Migration

Existing list, show and config show behavior remains unchanged.
The new locate projection is not persisted registry state.  No registry,
configuration or plugin schema changes are introduced.  Future configured
composition must preserve independent identity and UUID-keyed paths.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
- [ADR-052](ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-054](ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-064](ADR-064-establish-read-only-project-inspection-commands.md)
