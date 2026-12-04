# Phase-aware local preflight

[ADR-059](adr/ADR-059-establish-phase-aware-local-preflight.md) defines application-level local checks.

| Phase | Required enabled instance kinds and capabilities |
| --- | --- |
| discovery | Forge: discover_repositories |
| scan | Forge: checkout; scanner: scan |
| consume | Allowed consumer: consume_sarif |

Every phase requires explicit valid deployment configuration and existing
persistent storage with an independently expected storage UUID. Scan also
checks the existing protected workspace root. All enabled instances of
the applicable kinds must satisfy their declared and phase capabilities.
Global inert discovery still rejects unsafe or ambiguous installations.
Unrelated or disabled bindings and their external tool requirements are
not checked. Global schema validation remains required.

```python
from pathlib import Path
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.local_plugin_preflight import preflight_local

report = preflight_local(
    "discovery",
    configuration_path,
    storage_id=expected_storage_uuid,
    loader=JsonDeploymentLoader(validate_plugin_settings=trusted_schema_validator),
    executable_paths=(Path("/usr/bin"),),
)
```

Supply canonical protected tool directories explicitly, without group or
other write access. No ambient PATH or credential provider is used.
The checker observes executable availability without executing programs.
For empty integration settings the loader does not need a collaborator;
nonempty settings require independent trusted schema validation.

The result contains ordered check records: code, passed, hint and optional
one-based instance ordinal (the position in deployment configuration).
Status zero means all selected local checks passed, three means invalid
configuration, and one means another required local check failed. A
disabled or unavailable phase is not successful empty work. Invalid
phase names raise ConfigurationError.

The storage probe creates only its existing disposable probe; no durable
state, workspace, plugin or tool is created. No external connectivity,
registry integrity, credential lookup or actual scanner configuration
compatibility is checked. Local observations are not execution permission.
Central scanner configuration path checks and registry/connectivity
composition remain #119; the CLI phase selector and output remain #120.
