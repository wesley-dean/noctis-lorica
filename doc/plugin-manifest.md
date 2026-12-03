# Plugin manifest contract, version 1

[ADR-039](adr/ADR-039-establish-version-one-plugin-manifest-contract.md) governs this development
contract. Use the [JSON Schema](plugin-manifest-v1.schema.json) to inspect
the decoded object and the [example](plugin-manifest-v1.example.json) as a
starting point. The example describes a synthetic implementation and is not
an installed plugin or an assertion of supported operations.

## Document and field requirements

The intended installation manifest filename is `plugin.json`. Supply a
single JSON object encoded as UTF-8 without a byte-order mark, with at most
65,536 bytes including whitespace. Reject duplicate member names, invalid
JSON constants, extra documents, unknown fields, and missing fields.
Surrounding JSON whitespace is allowed. All field names are case-sensitive.

| Field | Meaning and constraints |
| --- | --- |
| `schema_version` | JSON integer 1; installation metadata version |
| `id` | Implementation identifier; identifier grammar below |
| `name` | 1–128 printable ASCII characters; no leading/trailing spaces |
| `version` | Opaque implementation version; version token grammar below |
| `type` | Exactly `forge`, `scanner`, or `consumer` |
| `contract_version` | JSON integer 1; independently versioned process contract |
| `entrypoint` | Relative POSIX path, 1–1,024 characters; path grammar below |
| `capabilities` | 1–128 unique identifiers; declaration order preserved |
| `requirements` | Object containing only the required `executables` member |
| `requirements.executables` | 0–128 unique executable basenames; declaration order preserved |

Identifier and version tokens, and individual executable basenames, have
1–128 characters. All patterns match the entire string, not a substring.
The display name permits ASCII code points 32–126 inclusive; the first and
last characters must be non-space.

- Identifier: `[a-z0-9]+(?:[-._][a-z0-9]+)*`
- Version token: `[A-Za-z0-9][A-Za-z0-9._+-]*`
- Executable basename or path component: `[A-Za-z0-9_][A-Za-z0-9._+-]*`
- Entry point: one or more path components separated by a single slash.

The entry point will be interpreted relative to the installation manifest's
directory. Do not specify shell commands, arguments, absolute paths,
backslashes, empty components, dot components, or parent components.
No field is normalized or coerced. An empty executable requirements array
is valid and does not imply automatic dependency resolution. Credentials
do not belong in a manifest.

Both version fields require the literal JSON integer value 1. In particular,
`true`, `"1"`, `1.0`, and `1e0` are invalid. JSON Schema's integer type
is mathematical, so decoded schema validation cannot distinguish all these
representations. Nor can it detect raw duplicate keys, encoding, or byte
length after the document has been decoded. The runtime parser enforces
these supplemental constraints. A positive integer version other than 1
is incompatible; the runtime does not attempt a fallback.

## Runtime validation

From the installed application namespace, callers may pass complete raw
bytes to `noctis_lorica.plugin_manifest.parse_manifest`. The result is a
frozen `PluginManifest` value containing the validated metadata. Invalid
documents raise `ManifestValidationError`; unsupported positive integer
versions raise its subclass `ManifestCompatibilityError`. No filesystem
or dependency checks are performed, and no code is executed. The default
CLI diagnostic boundary remains governed by
[ADR-038](adr/ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md).
Do not present exception contexts or arbitrary manifest text as trusted
diagnostics.

Capability identifiers are declarations, not proof of support or authority.
The operation vocabulary, capability semantics, process invocation, and
credential scoping are separately governed. The version token identifies
the plugin implementation, not the package version or an instance ID.

Before execution, subsequent discovery and runtime components must establish
trusted root containment, executable availability, authorization, and
identity. A valid manifest alone establishes none of those properties.
Noctis does not install, update, or download plugins.

## Offline verification

Run the repository's canonical suite from its root:

```bash
python -I -B tests/run_tests.py
```

The suite includes the published example and synthetic invalid documents.
No plugin executable or external service is required. The published schema
is also usable with independent Draft 2020-12 validators; the supplemental
raw-document rules must be checked separately. No JSON Schema library is
required by Noctis at runtime or by the canonical unit suite.
