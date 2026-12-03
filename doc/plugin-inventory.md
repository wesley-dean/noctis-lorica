# CLI plugin inventory

[ADR-042](adr/ADR-042-establish-read-only-plugin-inventory-cli.md) governs the read-only inventory command.
Inspect installed implementations without loading deployment configuration,
resolving credentials, or invoking a plugin.

```bash
noctis plugins list \
  --plugin-root /opt/noctis/plugins \
  --exclude-root /var/lib/noctis/source \
  --exclude-root /var/lib/noctis/reports \
  --format json
```

The paths above are examples, not defaults. Supply at least one absolute
operator-authorized installation root; repeat `--plugin-root` to inspect
multiple roots. Supply every known source or artifact exclusion using
repeatable `--exclude-root` options. Omission means none are known. Follow
the [discovery contract](plugin-discovery.md) for layout and trust policy.
No environment or configuration-file lookup is performed.

## Output

The default format is human-readable text. For example:

```text
example-forge (forge) version=1.0.0 contract=1 capabilities=discover_repositories,resolve_revision,checkout requires=git
```

Use `--format json` for structured output:

```json
{
  "schema_version": 1,
  "plugins": [
    {
      "id": "example-forge",
      "kind": "forge",
      "version": "1.0.0",
      "contract_version": 1,
      "capabilities": ["discover_repositories", "resolve_revision", "checkout"],
      "required_executables": ["git"]
    }
  ]
}
```

These are illustrative records, not actual installation observations. The
output schema version is independent of the manifest and process contract.
Records are sorted lexically by ID; capability and requirement arrays retain
manifest declaration order. Empty executable requirements are represented
by an empty array or `(none)` in text. Empty successful inventories return
`{"schema_version": 1, "plugins": []}` or `No installed plugins.` with
status zero. Do not parse human text as a stable machine contract.

All installed compatible implementations are listed, including unconfigured
ones. No instance settings, paths, display names, or credentials are printed.
Advertised capabilities and executable requirements are declarations, not
proof of operational conformance or authorization.

## Failure behavior

Under [ADR-038](adr/ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md),
invalid CLI syntax returns status two. Discovery or registration failure
returns status one, without a partial inventory. Fixed stderr diagnostics
distinguish invalid and incompatible manifests, duplicate plugin IDs,
invalid registration, and filesystem discovery failure. Raw input values
and exception contexts are not presented. Help and version do not inspect
installations. No operational phase is invoked.

Run the canonical offline suite with `python -I -B tests/run_tests.py`.
The inventory tests exercise synthetic installations, output ordering,
negative paths, and an isolated source subprocess.
