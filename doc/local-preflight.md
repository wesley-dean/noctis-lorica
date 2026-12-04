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
The extended use case below adds these checks without changing this local-only API. The CLI phase selector and output remain #120.

## Extended preflight

[ADR-088](adr/ADR-088-establish-phase-local-registry-and-connectivity-preflight.md) defines the extended application boundary.

Use noctis_lorica.preflight.preflight with the same loader, storage identity
and executable directories as the local-only entry point, plus an independent
registry_id. The actual registry read port validates observed state after
the local checks. None declares an uninitialized deployment and fails
rather than creating a registry. Supply stable trusted registry layout and
appropriate read coordination or quiescence.

For scan, supply a trusted implementation-specific scanner_path selector,
for example a reference MegaLinter selector returning the explicitly
configured config_path from its validated configuration. The central YAML
must be an existing canonical absolute, nonempty, readable regular file
outside the workspace, persistent and excluded roots, without group/other
write permission. No YAML content or actual scanner compatibility is checked.

Connectivity is off by default, even if a collaborator is supplied.
Explicitly request check_connectivity and provide a trusted probe.
Discovery and scan select enabled forge accounts; consume selects only
enabled allowed consumers. Failed local, registry or scanner path checks
stop connectivity. A missing or denied probe fails instead of reporting
readiness. Records use fixed hints and one-based instance and optional
account ordinals. Raw configuration, endpoints and credentials are not
rendered.

The reference composition in adapters.preflight_connectivity accepts an
explicit trusted mapping from plugin IDs to github, gitea or defectdojo,
an exact GET path per selected DefectDojo instance, and independent
authorize and resolve collaborators for the exact ProbeTarget. No
ambient credential lookup or mutation occurs. The resolver must enforce
the current probe-specific authority and retrieve only its reference.
Forge probes verify configured account identity; DefectDojo probes
observe a guarded GET response only. A successful GET is not proof of
identity, write permission or import compatibility. Impose an external
whole-attempt deadline and approved egress controls. Actual CLI binding
and operator presentation remain #120; live checks require explicit
authorization.
