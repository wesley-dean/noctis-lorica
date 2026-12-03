# Trusted plugin filesystem discovery

[ADR-040](adr/ADR-040-establish-trusted-plugin-filesystem-discovery.md) defines the initial Linux
installation layout and filesystem policy. Discovery uses the
[version-one manifest contract](plugin-manifest.md) without executing plugins.

## Installation layout

Supply explicit absolute search roots. Each installation occupies one
immediate child directory:

```text
/opt/noctis/plugins/
    example-forge/
        plugin.json
        bin/
            example-forge
```

The directory name is not the manifest ID. The entry point in this example
would be `bin/example-forge`. The adapter does not recursively search for
manifests, and does not consult the current directory or PATH. A misplaced
root-level manifest is an error.

Use operator-managed roots separated from source checkouts and scanner output.
Search roots must exist, must not be the filesystem root, must not overlap
one another or known excluded directories, and must have no symlink
components. Candidate-level symlinks, special files, symlinked manifests
or executable paths, and hard-linked manifest or executable files are
rejected. Group/other write bits are rejected on installation directories and
control files. Ordinary unrelated files and protected immediate directories
without manifests are ignored.

These checks supplement rather than replace operator control over ownership,
ACLs, ancestor replacement, and mounts. Keep untrusted writers out of the
installation tree and do not update it concurrently with a run.

## Adapter interface

```python
from pathlib import Path

from noctis_lorica.plugin_discovery import discover_plugins

inventory = discover_plugins(
    [Path("/opt/noctis/plugins")],
    excluded_roots=[
        Path("/var/lib/noctis/source"),
        Path("/var/lib/noctis/reports"),
    ],
)
```

Paths in the example are illustrative, not defaults. The caller must supply
all known source and artifact exclusions and independently establish the
operator's authorization of the search roots. Exclusions may name future
directories; both lexical and resolved exclusion paths are checked for
overlap. No configuration file or CLI option is introduced by this task.

The immutable result contains validated manifests and absolute manifest and
entry-point paths. Enumeration preserves configured-root order and sorts
immediate child names lexically. Empty search lists and empty roots return
empty results. Duplicate IDs remain visible for registry validation.
Discovery fails without returning a partial inventory on missing/unsafe
locations, malformed or incompatible manifests, or missing/non-executable
entry points. It reads at most 65,537 bytes per manifest and rejects files
above the 65,536-byte contract limit.

The entry-point access check is not an execution test. External requirements
are declarations and are not looked up through PATH. The adapter never
executes, downloads, installs, or updates a plugin. The returned paths do
not prove ongoing identity, isolation, or actual operation compatibility.

## Offline verification

Run `python -I -B tests/run_tests.py` from the checkout. The discovery
fixtures use temporary roots, synthetic manifests, an unexecuted sentinel,
and negative cases for filesystem boundaries. They require no network or
real plugin installation.
