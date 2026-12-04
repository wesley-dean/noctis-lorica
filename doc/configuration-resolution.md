# Layered configuration resolution

[ADR-053](adr/ADR-053-establish-layered-configuration-resolution.md) defines the pure resolver for validated
deployment settings and independently selected project configuration.
For numeric execution limits, the last present declaration wins:

deployment, configured instance, project, project instance, environment,
runtime. Instance-specific layers do not affect deployment-wide limits.
The deployment must explicitly declare its required numeric limits.
An omitted override inherits. Explicit null and empty scalar values are
invalid; false remains meaningful. An empty project override object
does not freeze defaults.

## Environment and runtime

| Environment | Runtime field | Accepted environment form |
| --- | --- | --- |
| NOCTIS_ENABLED | enabled | true or false |
| NOCTIS_TIMEOUT_SECONDS | timeout_seconds | decimal integer 1-86400 |
| NOCTIS_WORKERS | workers | decimal integer 1-256 |
| NOCTIS_INCLUDE_ARCHIVED | include_archived | true or false |
| NOCTIS_INCLUDE_FORKS | include_forks | true or false |
| NOCTIS_INCLUDE_PRIVATE | include_private | true or false |
| NOCTIS_ALLOWED_CONSUMERS | allowed_consumers | JSON array of consumer IDs |

Use lower-case Boolean strings and positive ASCII decimal integers without
leading zeros. The explicit runtime mapping uses decoded Boolean, integer
and list values, not strings for Boolean or numeric values. Unset keys
inherit; a present empty environment string is invalid. Invalid recognized
values fail even when a runtime value would otherwise supersede them.
Unrecognized environment names are ignored; unknown runtime fields fail.

## Denial precedence

False participation and eligibility settings cannot be reversed by later
layers. Consumer lists replace ordering and narrow the prior membership;
they never union. An explicit empty list denies all consumers, and a
later list cannot restore them. Unknown or duplicate consumer IDs are
invalid. A consumer outside the effective allowlist is disabled. Account
scope, credentials, bindings, paths and integration settings are not
overridable through this interface.

## Pure application interface

```python
from noctis_lorica.configuration_resolution import resolve_configuration

effective = resolve_configuration(
    validated_deployment,
    project=project_document,
    expected_project_id=registry_project_id,
    environment={"NOCTIS_WORKERS": "2"},
    runtime={"timeout_seconds": 300},
)
```

For deployment-only resolution omit both project arguments. The resolver
does not read files, process environment, credentials, or registry state.
The caller must supply validated deployment settings and independently
selected project identity. The result contains fresh settings, optional
project ID, and optional preferred-name request. It does not allocate
names or grant execution permission. Actual authorization and lifecycle
remain independent checks. [ADR-054](adr/ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md) defines
[redacted inspection and protected snapshot serialization](configuration-inspection.md).
