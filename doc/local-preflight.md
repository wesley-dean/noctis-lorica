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
The extended use case below adds these checks without changing this local-only API. The CLI phase selector and output are described below.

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
write permission, hard links or special mode bits. No YAML content or actual scanner compatibility is checked.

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
whole-attempt deadline and approved egress controls. The CLI binding below supplies independent operator authority; live checks require explicit authorization.

## Operator CLI

[ADR-089](adr/ADR-089-establish-preflight-cli-and-independent-operator-authority.md) defines the operator interface.

```bash
noctis preflight discovery --config /etc/noctis/deployment.json \
  --storage-id 7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51 \
  --registry-id f5ca3918-ea18-43d3-b5ba-05031525f35a \
  --authority /etc/noctis/preflight-authority.json \
  --executable-path /usr/bin --format json
```

Select discovery, scan or consume explicitly. Supply independently known
storage/registry UUIDs, trusted canonical executable directories and
stable registry read conditions. The authority file is optional for
offline empty integration settings; nonempty settings require a trusted
reference mapping. Use the same optional nonsecret override flags as
config show. No credentials are needed for help or local checks.

The separate [example authority file](preflight-authority-v1.example.json)
illustrates the version-one metadata. It is fictional and deliberately
not a complete deployment policy. Each actual enabled account needs a
matching probe record for the selected phase if connectivity is requested.
Add a separate record for scan when the same account is authorized for
scan preflight. Match the exact constructed HTTPS GET URL and expected
forge login/native ID. Consumers use explicit null forge/identity fields
and a separately specified literal GET path. Map trusted installed plugin
IDs to github, gitea, defectdojo or megalinter. The [reference scanner settings](megalinter-configuration.md)
require image, exactly one tag or digest, and absolute config_path; actual scanner
execution and compatibility are not established. Unmapped implementations
may supply empty settings only.

Protect the authority file and its ancestors from untrusted writers;
the file must be owned by root or the effective user and not group/other
writable. Maintain independently approved deployment and scope metadata.
Bind only the selected authorized credential through the named
NOCTIS_SECRET_ variable using the external secret provider. Never put
values in the file or command line. No implicit variable naming or
fallback exists.

Only add --connectivity for explicitly authorized live checks. Use an
external supervisor (for example GNU timeout with a kill-after limit)
to enforce a whole-command deadline and enforce approved egress. The
application does not implement that deadline. Probe success does not
establish remote write authority or DefectDojo compatibility.

Text is the default. JSON version one includes schema_version, phase,
passed, exit_status, connectivity and ordered checks. Connectivity modes
are not-requested, not-reached and checks-reported; a reported check
can be a local authorization failure rather than a network attempt.
Check records include fixed code, passed, hint, ordinal and account_ordinal
(null when inapplicable). Failed reports remain on stdout, with a fixed
stderr message. Status 0 means selected checks passed, 1 required checks
failed, 2 invalid arguments and 3 invalid configuration. Errors before
a report exists use the ordinary CLI diagnostic boundary without JSON.
Remediate the fixed hint and rerun; do not interpret success as execution
permission, an empty inventory, or overall operational readiness.
