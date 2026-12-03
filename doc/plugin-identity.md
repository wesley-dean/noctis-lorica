# Run-scoped plugin identity

[ADR-050](adr/ADR-050-establish-run-scoped-plugin-content-identity.md) establishes an explicit
content-identity snapshot for a trusted deployment run. It records the
configured instance, implementation and contract versions, manifest and
entry point paths, required capabilities, SHA-256 digests and file modes.

## Resolve and preserve a new run

Immediately after trusted discovery and registry construction, use:

```python
from noctis_lorica.plugin_identity import capture_run_identity

identity = capture_run_identity(
    trusted_registry, deployment_id=deployment_id, run_id=run_id,
)
recorded_bytes = identity.record()
```

Preserve the original exact canonical bytes in protected run metadata
before execution. Durable storage and run lifecycle management are caller
responsibilities. The record uses sorted JSON keys, compact separators,
ASCII escaping and no trailing newline. Paths and identifiers are
administrative metadata and must not contain secrets; do not use the
record as a public diagnostic. The caller is responsible for assigning
and associating the run identifier. Capture is the initial byte-identity
boundary, not an authentication of installed code.

All configured instances are recorded, not unconfigured installations.
Manifest bytes are bounded by the existing 64 KiB limit; entrypoint files
must be readable and executable, with a maximum size of 128 MiB.
The existing protected traversal and no-follow rules apply, with checks
for changes during file reads. The identity contains exact content
digests and file modes rather than transient inode numbers or timestamps.
An identical file at the same validated path with the same mode has the
same identity.

## Resume the same run

```python
from noctis_lorica.plugin_identity import resume_run_identity

identity = resume_run_identity(
    trusted_registry, deployment_id=deployment_id, run_id=run_id,
    recorded=original_recorded_bytes,
)
```

Use the original bytes from protected storage and a newly validated
registry. Any different record, missing instance, changed file or
changed scope fails explicitly. Do not recapture and replace the
original identity on failure. A deliberately reviewed new run may
resolve a new identity.

## Invoke using the recorded identity

Pass `run_identity=identity` to each invocation; see the
[invocation guide](plugin-invocation.md). The runner checks the selected
instance and deployment against the snapshot and re-observes the
installation before credential resolution, and again after resolution
for authenticated attempts. Failure raises PluginIdentityError and maps
to the fixed plugin_identity_changed diagnostic. No implicit fallback
or update occurs.

This is a content consistency check for trusted, quiescent installations.
It does not verify signatures, authenticate origin, fingerprint interpreter
or other dependencies, prevent a concurrent path change between check
and execution, or guarantee process isolation. Maintain protected roots
and coordinate updates outside active runs. Hashing occurs outside the
process transport deadline.

## Verification

Run `python -I -B tests/run_tests.py`. Identity tests exercise unchanged
invocations, original-record resume, executable changes, manifest changes,
unsafe or absent files, scope mismatch and an explicitly resolved new
run. The independent synthetic vertical slice reuses its run identity
through all five operations. No real plugin, remote service or persistent
run storage is tested.
