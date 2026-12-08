# Reference MegaLinter scanner configuration

[ADR-095](adr/ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md) defines the initial conservative configuration
contract. It is metadata and local path validation, not evidence of
actual container isolation or MegaLinter compatibility.

~~~json
{
  "image": "example/scanner",
  "tag": "reviewed-tag",
  "config_path": "/etc/noctis/megalinter.yml",
  "execution_identity": {
    "uid": 1000,
    "gid": 1000
  },
  "network": "none",
  "mounts": {
    "source": "read-only",
    "configuration": "read-only",
    "reports": "read-write"
  },
  "resources": {
    "cpu_count": 2,
    "memory_mib": 4096,
    "pids_limit": 256
  }
}
~~~

The image is a literal repository without embedded tag or digest. Use
exactly one explicit tag or digest (sha256: plus 64 lowercase hexadecimal
digits). The example is fictional. Latest is rejected; a reviewed tag
is still mutable until resolved by #155. A declared digest is not
evidence of the runtime image actually selected.

Network none, the fixed mount roles and the resource object above are
defaults when omitted. No arbitrary extra mounts or runtime arguments
are accepted. The full resources object accepts CPU count 1-64,
memory 128-262144 MiB and PID limit 32-4096. These initial defaults
and bounds are not empirically measured. Actual runtime enforcement
and supported image versions remain unverified. Analyzers requiring
network or caches require reviewed policy before use.

Workers and timeout_seconds are generic execution settings (1-256
and 1-86400 respectively). ADR-053 determines their effective values.
Project/environment/runtime overrides cannot select an alternate
image or configuration. The central file must be canonical absolute
YAML, nonempty, readable, regular, single-link and outside persistent,
workspace and excluded roots, without group/other writes or special
mode bits. Trusted ancestors and stable operator publication are
required. The local check opens without reading content. No
repository-local YAML is consulted, and actual enforcement of
central policy precedence remains runtime work.

Trusted composition explicitly maps the installed reference
implementation and calls validate_megalinter_settings for nonempty
settings. resolve_megalinter_settings selects one enabled instance
from an already resolved EffectiveConfiguration and checks its
effective limits and central file. Preflight uses the same path
observation. It does not authorize execution or resolve credentials.

[ADR-096](adr/ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md) defines the separate
[runtime identity and checksum boundary](megalinter-identity.md), including
pinned image revalidation before execution.

## Offline execution identity

[ADR-171](adr/ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
adds the optional closed `execution_identity` object so historical deployment
snapshots that predate the corrected profile remain readable. New independently
authorized offline MegaLinter execution requires the field and accepts only
explicit non-root numeric `uid` and `gid` values from 1 through 4294967294.
No name lookup, root identity, omitted group, Boolean coercion, or implicit
default is accepted.

The original run header snapshots these operator-owned settings. Scan phase
authority repeats and independently pins the same exact numeric identity before
the corrected profile can execute. Local ownership checks and Docker
`Config.User` corroboration do not prove daemon user-namespace mapping or
effective container credentials; current independent supervision remains
required for that claim.

## Prepared intelligence selection

[ADR-172](adr/ADR-172-bind-prepared-intelligence-references-to-independent-scan-intent.md) adds an optional closed
`prepared_intelligence` reference profile. See the
[selection contract](intelligence-selection.md). It is retained in
the original header and exact executable policy, but does not enable
the dormant adapter. Historical settings without the new field remain
readable. The corrected profile requires explicit independent authority
and separate current supervision before it can execute.
