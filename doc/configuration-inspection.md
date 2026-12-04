# Effective configuration inspection and protected snapshots

[ADR-054](adr/ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md) defines two distinct representations.

## Read-only CLI

```bash
noctis config show --config doc/deployment-v1.minimal.json
NOCTIS_WORKERS=2 noctis config show --config doc/deployment-v1.minimal.json --workers 3
noctis config show --config doc/deployment-v1.minimal.json --allowed-consumers '[]'
```

The command loads the explicit operator file, applies
[environment and runtime precedence](configuration-resolution.md), and
prints redacted JSON. Supported explicit options are enabled,
timeout-seconds, workers, include-archived, include-forks, include-private
and allowed-consumers (each prefixed with two hyphens). Boolean options
take true or false; allowed-consumers takes a JSON array. Omitted
options inherit. An explicit denial cannot be reversed by another layer.

The projection includes effective numeric limits and policy flags,
counts, and instance ordinals in configured order. It omits opaque
identifiers, paths, account metadata, integration values, credential
references and the protected digest. It is not suitable for replay.

The standalone command does not have production integration schema
collaborators or registry-selected project composition yet. Consequently
it rejects nonempty integration settings rather than bypassing validation.
The minimal deployment example can be inspected directly. Help requires
no configuration or credentials. The command does not modify files,
discover plugins, resolve credentials or contact services. Invalid
configuration returns status three with a fixed diagnostic; invalid
command syntax returns status two.

## Protected snapshot interface

```python
from noctis_lorica.configuration_snapshot import (
    capture_configuration_snapshot,
    inspect_configuration,
)

snapshot = capture_configuration_snapshot(
    effective,
    base_directory=loaded.base_directory,
    validate_plugin_settings=trusted_schema_validator,
)
view = inspect_configuration(
    effective,
    validate_plugin_settings=trusted_schema_validator,
)
```

Supply the trusted resolved result and original resolved loader directory.
The validator must independently enforce each integration's nonsecret
settings contract. Both interfaces revalidate settings and reject
inconsistent or unvalidated inputs. The protected record includes complete
resolved deployment settings, base directory, project UUID and preferred
name request when present. It preserves credential references, not secret
values. It contains sensitive administrative metadata and must not be
printed or stored as ordinary diagnostics.

The record uses sorted keys, compact JSON, ASCII escapes and UTF-8
encoding without a trailing newline. Its SHA-256 digest covers those
exact bytes; array order remains significant. No provider is consulted,
and no persistence or replay behavior is implemented here. A digest does
not establish authenticated origin, current authorization, external file
content identity or actual integration compatibility. Arbitrary secrets
hidden in plausible metadata cannot be detected by generic validation.

[ADR-058](adr/ADR-058-establish-bounded-credential-disclosure-guards.md) adds a decoded-document disclosure guard before
canonical snapshot encoding. Supply known_credentials only for already
available authorized values; the snapshot boundary never retrieves
secrets. Recognized credential-shaped metadata is rejected, not rewritten.
Accepted records preserve the canonical encoding. Unknown or transformed
credentials may evade the guard; trusted nonsecret schema validation
remains required.
