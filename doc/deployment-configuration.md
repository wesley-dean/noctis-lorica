# Deployment configuration, version 1

[ADR-046](adr/ADR-046-establish-version-one-deployment-configuration-schema.md) governs the deployment-level contract.
Use the [JSON schema](deployment-v1.schema.json) and the
[minimal](deployment-v1.minimal.json) and
[multi-instance](deployment-v1.multi.json) examples. The examples are
disabled synthetic deployments, not working integration configurations.
No credential values are present.

## Required deployment fields

| Field | Meaning |
| --- | --- |
| schema_version | Integer 1 |
| deployment_id | Stable operator-assigned deployment identifier |
| enabled | Deployment-wide Boolean enable flag |
| storage | Persistent and temporary storage settings |
| plugins | Explicit search and exclusion paths |
| execution | Deployment timeout and worker settings |
| policy | Eligibility flags and approved consumer references |
| instances | Array of configured instance records, possibly empty |

Unknown core fields are invalid. Identifiers are 1–128 characters matching
the ADR-039 lower-case ASCII identifier grammar.

## Storage, discovery and execution

Storage requires root, workspace_root and retention_days. Paths are absolute
non-root POSIX paths, maximum 4,096 characters, without empty, dot, parent
or backslash components. Persistent and workspace roots must not overlap
lexically. Retention days are integers from 1 to 36,500. Retention execution
and actual mount/identity validation are separate.

Plugins requires search_paths (nonempty array) and excluded_roots (array,
possibly empty). Paths are unique within each array. Search roots cannot
overlap one another, excluded roots, persistent storage or workspaces.
Actual discovery must also exclude persistent and workspace roots and all
known untrusted source/artifact roots. No implicit plugin paths are used.

Execution requires timeout_seconds (integer 1–86,400) and workers (integer
1–256). Instance overrides use the same bounds. Limits are schema ceilings,
not safe resource recommendations. Actual storage, mount, link and execution
constraints must be independently verified.

Policy requires include_archived, include_forks, include_private (Boolean),
and allowed_consumers (array of unique configured consumer IDs). An empty
allowlist permits no consumer. Enabled settings and inclusion flags never
independently grant authorization.

## Configured instances and account scopes

All instances require:

| Field | Meaning |
| --- | --- |
| id | Deployment-local unique configured instance ID |
| plugin | Installed implementation ID |
| kind | forge, scanner, or consumer |
| enabled | Boolean instance enable flag |
| required_capabilities | Array of unique capability IDs |
| configuration | Integration-specific nonsecret JSON object |

Optional instance timeout_seconds and workers override the corresponding
deployment values; absent means inherit. Unknown core fields are rejected.

Forge instances additionally require forge_instance_id and accounts.
Installation IDs must be unique within the deployment. Accounts is a
nonempty array of objects with exactly id, credential_id, namespaces,
include, and exclude. Account IDs are unique within their installation.
Namespaces is a nonempty array of literal exact namespace paths, not
patterns; components are nonempty, at most 255 characters and neither
dot nor parent. Wildcard and backslash characters are disallowed in
namespaces. Include/exclude are arrays of unique repository patterns
applied to canonical namespace/repository paths; empty include permits
none, exclusions win, and the explicit namespace boundary always
applies. Pattern evaluation is governed by ADR-072 below; cross-account
selection remains later work.

Consumer instances require credential_id; scanner instances do not accept
credential references. Credential IDs use the identifier grammar, and
must identify externally managed credentials, not their values. Actual
reference existence and operation authorization are separately verified.

## Integration configuration and safe resolution

The configuration object contains validated nonsecret settings specific
to the installed implementation. For a MegaLinter-like scanner this
includes a configurable central native YAML path, image and tag/digest.
The example uses fictional implementations. No actual adapter schema,
image validation, credential resolution, or endpoint validation is supplied.
Conventional secret fields are forbidden recursively inside configuration.
All nonempty settings require an independently trusted implementation
schema collaborator. It must enforce allowed nonsecret fields and endpoint
policy; never accept credential-bearing URLs or raw credential values.
A generic shape check cannot detect secrets hidden in otherwise plausible
strings.

ADR-017 governs precedence: explicit runtime/CLI overrides, environment,
JSON, built-in defaults. Arrays replace; explicit empty is not absent,
false is preserved, and null is invalid for core settings. Instance
numeric overrides inherit only when absent. Current deployment and
instance disable and authorization restrictions cannot be overridden
permissively. File loading is governed by ADR-051. [ADR-052](adr/ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md) defines
[project settings and bootstrap mappings](project-configuration.md).
[ADR-053](adr/ADR-053-establish-layered-configuration-resolution.md) governs
[pure effective resolution](configuration-resolution.md); the decoded
deployment validator does not perform it.

The [DefectDojo reference settings](defectdojo-configuration.md) are validated
by an explicitly selected trusted implementation collaborator under ADR-086.
The generic consumer identity and credential-reference fields remain unchanged.

## Typed forge configuration and explicit scope

[ADR-071](adr/ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
defines an application-owned typed projection using the existing validator:

```python
from noctis_lorica.forge_configuration import ForgeConfiguration

catalog = ForgeConfiguration(
    effective_settings, validate_plugin_settings=trusted_validator,
)
instance, account = catalog.select(explicit_operation_context)
```

The catalog owns a separate snapshot of all validated forge declarations,
including disabled ones, and returns independent copies in declaration
order. Selection requires the exact deployment, configured instance,
installation, account and literal namespace. Disabled settings and
mismatched scopes fail. Rebuild from current effective settings before
evaluating authorization. Pass the selected credential reference to the
existing scoped builder with a separately authorized grant; no credential
is selected automatically or resolved by this lookup.

Endpoints remain integration-specific nonsecret configuration. Actual
adapter schemas, remote authentication and authorization are separate.
The synthetic multi-forge tests exercise the boundary without network I/O.
The [GitHub reference client](github-client.md) defines its closed integration
settings schema; executable plugin composition remains separate.
The [Gitea reference client](gitea-client.md) defines its independent
integration settings and authentication contract.

## Repository source policy

[ADR-072](adr/ADR-072-establish-explicit-repository-source-authorization-policy.md)
defines the pure `evaluate_repository_scope` predicate. Match the exact
configured deployment, instance, installation, account and namespace,
and the native repository ID when present in the operation context.
Evaluate include/exclude patterns against the complete canonical
namespace/name string, case-sensitively. Star matches zero or more
characters and question mark matches one character; both can match slash.
Double star has no special meaning. A pattern of star permits any
repository only within the exact declared namespace allowlist. No
implicit basename matching, case folding, bracket ranges or escapes
are supported. Invalid patterns fail configuration validation.
Exclusions win; an empty include permits nothing. Archive, fork and
private flags must all be permitted by the effective deployment policy.

The result is a fixed reason code for the selected account and source.
Unknown attributes and mismatched identity scopes are denied.
Rebuild from current effective settings and obtain current observations
before consequential operations. An allowed decision is not a credential
grant or proof of lifecycle, retention, export or remote authorization.

The [multi-forge discovery dispatcher](discovery-dispatch.md) uses current
effective configuration to invoke each explicit account and namespace.

## Offline validation

```python
from noctis_lorica.deployment_schema import validate_deployment

validate_deployment(decoded_settings, validate_plugin_settings=trusted_validator)
```

The caller supplies finite acyclic decoded JSON data. The trusted
collaborator accepts implementation ID, kind and a copy of the integration
settings, and raises on invalid or nonsecret-schema-incompatible data.
Do not use arbitrary code from source repositories as a validator.
Without a collaborator, only empty integration objects pass; those objects
are not evidence that the integration has no required settings. The
collaborator is called for empty settings when provided. No plugin execution
or credential retrieval is performed.

The published schema covers decoded shapes. The pure validator additionally
checks exact integer types, control characters and edge whitespace in
core metadata, identity uniqueness, cross-record references, path overlap,
namespace syntax and conventional secret field names. Raw document size,
encoding, duplicate keys and file loading are handled by the adapter below. Actual filesystem
trust, credential authorization and valid plugin composition remain separate.

Run `python -I -B tests/run_tests.py` for the offline fixture tests.

## Read-only file loading

[ADR-051](adr/ADR-051-establish-bounded-deployment-configuration-loading.md) defines the explicit Linux file adapter.

```python
from noctis_lorica.deployment_loader import JsonDeploymentLoader

loaded = JsonDeploymentLoader().load("/etc/noctis/deployment.json")
settings = loaded.settings
```

Supply an explicit operator-controlled path; no implicit search occurs.
Relative file names use the caller's working directory. The resolved file
location, including an explicitly selected symlink target, determines the
base for relative storage roots, workspace roots, plugin search paths and
exclusions. For example, a storage root of `state` in
`/etc/noctis/deployment.json` becomes `/etc/noctis/state`. Relative paths
cannot contain empty, dot, parent or backslash components. No variable,
tilde, glob or shell expansion occurs. The decoded schema continues to
require absolute paths and validates overlap after anchoring. No referenced
path is created, opened, or checked for actual trust or availability.

Use regular UTF-8 JSON files without BOM, up to 1 MiB, with unique object
members, at most 64 nested containers, finite numbers and no unpaired
surrogates. Integer tokens are limited to 640 decimal digits. Use atomic
replacement rather than concurrent in-place updates. Missing, nonregular,
unreadable, malformed or invalid files fail with configuration errors.
Syntax errors report line and column without reflecting input.

The result holds a resolved source path and a fresh caller-owned settings
mapping. It does not grant permission to execute. For nonempty integration
settings supply the trusted `validate_plugin_settings` collaborator to the
loader constructor. Integration-specific settings are not rewritten;
path handling remains the responsibility of their schema and adapter.
No credential resolution or executable configuration is performed.

## Reference scanner configuration

[ADR-095](adr/ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md) defines the
[MegaLinter-specific settings](megalinter-configuration.md). Generic worker
and timeout overrides retain their existing precedence; project settings
cannot replace the deployment-owned image or central YAML.
