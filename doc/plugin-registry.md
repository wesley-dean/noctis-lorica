# Plugin registry and instance selection

[ADR-041](adr/ADR-041-establish-plugin-registry-and-instance-selection.md) governs the
application registry. The registry consumes validated observations from
[discovery](plugin-discovery.md), without importing or executing a plugin.

## Instance bindings

An installed implementation has a manifest ID. A configured instance has
its own deployment-local ID and explicitly references one implementation.
Several instances can use one implementation; an installed implementation
with no configured instance is still listed in inventory.

```python
from noctis_lorica.plugin_registry import (
    InMemoryPluginRegistry,
    InstanceBinding,
    PluginRegistry,
)

# observations is the result of authorized filesystem discovery.
registry: PluginRegistry = InMemoryPluginRegistry(
    observations,
    [
        InstanceBinding("personal", "example-forge", "forge",
                        ("discover_repositories",)),
        InstanceBinding("work", "example-forge", "forge",
                        ("discover_repositories",)),
    ],
)

installed = registry.inventory()
configured = registry.instances()
selected = registry.select(
    "work",
    kind="forge",
    required_capabilities=("discover_repositories",),
)
```

The example assumes an installed example-forge manifest declares the requested
capability; it is not a default configuration or a functioning integration.
The selected record contains the instance binding and installed registration.

## Validation and ordering

Implementation IDs and instance IDs occupy separate namespaces. Both are
case-sensitive lower-case ASCII identifiers under the
[manifest contract](plugin-manifest.md). Each is unique in its own namespace
within the registry snapshot. A duplicate is an error even when the records
are identical. Inventory and instances are immutable tuples ordered lexically
by their respective IDs, independent of discovery or binding order.

Registry construction rejects invalid or incompatible metadata, inconsistent
observed paths, missing implementations, wrong plugin kinds, duplicate
requirements, and undeclared required capabilities. Selection requires the
exact configured instance ID and expected kind; every requested capability
must appear in its implementation's manifest. Use an empty capability tuple
only when requesting kind-only selection. No default instance, first match,
or fallback is inferred. The complete snapshot is validated before it is
returned.

## Trust boundary and scope

Typed metadata validation is not a replacement for the raw manifest parser
or authorized filesystem discovery. Observed paths are retained but not opened
or resolved. Required capabilities are compatibility constraints, not
authorization grants. A declaration does not prove operation conformance.
The registry does not interpret operation semantics, execute plugins, resolve
credentials, load configuration files, or persist instances. Deployment
authorization and run-time executable identity must be established separately.

## Verification

Run `python -I -B tests/run_tests.py`. Registry tests exercise synthetic
observations, deterministic inventory, multiple instance bindings, validation
failures, and explicit selection without actual executable installation or
invocation.
