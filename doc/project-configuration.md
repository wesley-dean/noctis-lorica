# Project settings and bootstrap mappings, version 1

[ADR-052](adr/ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md) defines these separate operator-owned
documents. The application-owned registry remains authoritative for project
identity, assigned names, source/consumer bindings and lifecycle.

## Project settings

Use the [project schema](project-v1.schema.json) and
[minimal project example](project-v1.example.json). Each document requires
schema_version (integer 1), deployment_id, project_id and overrides.
The deployment ID must match the independently selected deployment, and the
canonical lower-case non-nil UUID must match the independently selected
registry project. A file cannot assign its own project identity.

An empty overrides object is the inherited skeleton. These members are
optional:

| Field | Meaning |
| --- | --- |
| enabled | Explicit project participation request |
| timeout_seconds | Integer from 1 to 86,400 |
| workers | Integer from 1 to 256 |
| preferred_name | Requested name for reconciliation, not an assignment |
| scanners | Override map keyed by configured scanner instance ID |
| consumers | Override map keyed by configured consumer instance ID |

An instance map permits only enabled, timeout_seconds and workers in each
entry. Instance IDs must exist in the corresponding kind. Omitted fields
and empty override objects inherit; an empty map does not mean disable
all instances. Explicit false is retained; null is invalid. Actual
precedence, effective values and deny semantics are governed by
[ADR-053](adr/ADR-053-establish-layered-configuration-resolution.md).

For example, the following overrides request a lower worker count and
disable one consumer without changing destination identity:

```json
{
  "workers": 1,
  "consumers": {
    "consumer-one": {
      "enabled": false
    }
  }
}
```

No project setting can override deployment/instance disable policy,
authorization scope or approved destination policy. Configuration of
integration-specific endpoints, credentials, scanner image and the
centrally managed native MegaLinter YAML remains in trusted deployment
instance settings. See the [deployment contract](deployment-configuration.md).
The project validator rejects arbitrary integration settings rather than
silently rewriting or accepting them.

## Bootstrap preferred-name mappings

Use the [bootstrap schema](bootstrap-v1.schema.json) and
[bootstrap example](bootstrap-v1.example.json). Require schema_version
(integer 1), deployment_id and mappings (an array, possibly empty).
Every entry requires exactly forge_instance_id, native_id and
preferred_name. The forge installation ID is not the configured instance
ID or account ID. It must reference a configured installation. Equal
native IDs on different installations are independent.

Native IDs and preferred names are opaque text of 1–1,024 characters,
without boundary whitespace or Unicode category C characters. Duplicate
composite keys and exact duplicate requested names are errors. The later
allocator must check destination-compatible names, historical reservations,
canonicalization, and remote occupancy; text validation is not allocation.
A bootstrap mapping requests a name for first registration. After
registration, UUID-specific preferred_name requests reconciliation instead.
Neither document changes existing assignments or adopts a remote object.

## Decoded validation

```python
from noctis_lorica.project_configuration import (
    validate_bootstrap_mappings,
    validate_project_settings,
)

validate_bootstrap_mappings(bootstrap_document, deployment=validated_deployment)
validate_project_settings(
    project_document,
    deployment=validated_deployment,
    expected_project_id=registry_project_id,
)
```

These pure validators require already validated deployment settings and
finite acyclic decoded documents. They reject unknown fields, invalid
versions, ownership mismatches, invalid instance references and duplicate
mappings with fixed diagnostics. They do not modify settings or registry
state. The schemas describe decoded structure; the runtime additionally
enforces exact integer representations, Unicode rules, reference and
identity checks. Any future raw loader must preserve the strict JSON
boundary in ADR-051. No files are generated or read by these validators,
no credentials are resolved, and no authorization or name allocation is
implied. The examples contain only synthetic identities.

## Explicit preferred-name resolution

[ADR-062](adr/ADR-062-establish-explicit-preferred-name-resolution.md) defines the pure
resolve_preferred_name function in noctis_lorica.preferred_names.  Supply
the exact source binding, validated deployment settings, the complete
observed registry record tuple, and optional decoded bootstrap and
UUID-keyed project documents.

| Result action | Meaning |
| --- | --- |
| automatic | Unregistered source without an explicit request |
| preferred | Unregistered source with a bootstrap request |
| retain | Existing assignment remains unchanged |
| reconcile | UUID-specific request differs from the current assignment |
| bootstrap_drift | Bootstrap-only change requires a UUID-specific request |

A UUID override takes precedence for a registered project.  Missing
declarations never release existing assignments.  Reject explicit
collisions against current and historical names and another unregistered
source's bootstrap claim.  Explicit conflicts are errors, not requests
for suffix allocation.  Historical source identities cannot be
registered anew.

The immutable result contains the existing UUID and allocation when
applicable, and the exact requested name when present.  It does not
change inputs or persist anything.  It cannot determine destination
occupancy or compare unprovided project override documents; it neither
allocates an automatic name nor authorizes registration, renaming or
adoption.  Later coordinated operations must revalidate these conditions.
