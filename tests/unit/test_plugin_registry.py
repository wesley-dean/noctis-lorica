"""Verify registry invariants using synthetic discovery observations."""

import json
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

from noctis_lorica.plugin_manifest import (
    ManifestCompatibilityError, ManifestValidationError, parse_manifest,
)
from noctis_lorica.plugin_registry import (
    InMemoryPluginRegistry, InstanceBinding, PluginRegistration,
    PluginRegistry, PluginSelectionError, RegistryValidationError,
)


def _observation(plugin_id: str, kind: str = "forge") -> PluginRegistration:
    """Create metadata without accessing an installation or invoking code.

    :param plugin_id: Synthetic implementation identifier.
    :param kind: Synthetic plugin kind.
    :returns: Observation-shaped record with validated manifest metadata.
    """
    manifest = parse_manifest(json.dumps({
        "schema_version": 1, "id": plugin_id, "name": "Synthetic plugin",
        "version": "1.0", "type": kind, "contract_version": 1,
        "entrypoint": "bin/plugin", "capabilities": ["discover", "checkout"],
        "requirements": {"executables": []},
    }).encode("utf-8"))
    root = Path("/synthetic-installations") / plugin_id
    return PluginRegistration(manifest, root / "plugin.json", root / "bin/plugin")


class RegistryTests(unittest.TestCase):
    """Protect deterministic inventory and explicit instance selection."""

    def test_inventory_and_multiple_instances(self) -> None:
        """Retain unconfigured implementations and separate instance identities."""
        alpha, beta = _observation("alpha"), _observation("beta")
        inputs = [beta, alpha]
        bindings = [InstanceBinding("zeta", "alpha", "forge", ("checkout",)),
                    InstanceBinding("alpha", "alpha", "forge", ("discover",))]
        registry: PluginRegistry = InMemoryPluginRegistry(inputs, bindings)
        inputs.clear()
        bindings.clear()
        self.assertEqual(registry.inventory(), (alpha, beta))
        self.assertEqual([i.binding.instance_id for i in registry.instances()],
                         ["alpha", "zeta"])
        for instance_id in ("alpha", "zeta"):
            selected = registry.select(instance_id, kind="forge",
                                       required_capabilities=("discover",))
            self.assertEqual(selected.binding.instance_id, instance_id)
            self.assertEqual(selected.registration, alpha)
        self.assertEqual(registry.inventory()[1].manifest.capabilities,
                         ("discover", "checkout"))
        self.assertEqual(registry.inventory()[1].manifest.version, "1.0")
        with self.assertRaises(PluginSelectionError):
            registry.select("beta", kind="forge", required_capabilities=())

    def test_deterministic_order(self) -> None:
        """Produce identical snapshots for equivalent reordered inputs."""
        items = [_observation("beta", "scanner"), _observation("alpha")]
        bindings = [InstanceBinding("zeta", "beta", "scanner"),
                    InstanceBinding("eta", "alpha", "forge")]
        first = InMemoryPluginRegistry(items, bindings)
        second = InMemoryPluginRegistry(reversed(items), reversed(bindings))
        self.assertEqual(first.inventory(), second.inventory())
        self.assertEqual(first.instances(), second.instances())

    def test_empty_registry(self) -> None:
        """Accept no installations or instances without inventing defaults."""
        registry = InMemoryPluginRegistry([], [])
        self.assertEqual(registry.inventory(), ())
        self.assertEqual(registry.instances(), ())
        with self.assertRaises(PluginSelectionError):
            registry.select("missing", kind="forge", required_capabilities=())

    def test_duplicate_implementation_ids(self) -> None:
        """Reject even identical repeated IDs or IDs with different kinds."""
        item = _observation("alpha")
        for other in (item, _observation("alpha", "scanner")):
            with self.subTest(other=other), self.assertRaisesRegex(
                RegistryValidationError, "duplicate plugin ID"
            ):
                InMemoryPluginRegistry([item, other], [])

    def test_duplicate_instance_ids(self) -> None:
        """Reject repeated instance IDs even across different implementations."""
        items = [_observation("alpha"), _observation("beta")]
        first = InstanceBinding("same", "alpha", "forge")
        for other in (first, InstanceBinding("same", "beta", "forge")):
            with self.subTest(other=other), self.assertRaisesRegex(
                RegistryValidationError, "duplicate instance ID"
            ):
                InMemoryPluginRegistry(items, [first, other])

    def test_invalid_bindings(self) -> None:
        """Reject invalid identifiers, kinds, requirements, and missing plugins."""
        item = _observation("alpha")
        base = InstanceBinding("instance", "alpha", "forge")
        for binding in (
            replace(base, instance_id=""), replace(base, instance_id="UPPER"),
            replace(base, instance_id="x" * 129), replace(base, plugin_id="unknown"),
            replace(base, kind="scanner"), replace(base, kind="unknown"),
            replace(base, required_capabilities=("missing",)),
            replace(base, required_capabilities=("discover", "discover")),
            replace(base, required_capabilities=("bad token",)),
            replace(base, required_capabilities=["discover"]),
        ):
            with self.subTest(binding=binding), self.assertRaises(RegistryValidationError):
                InMemoryPluginRegistry([item], [binding])

    def test_selection_requires_explicit_compatibility(self) -> None:
        """Never fall back to a different plugin or instance on mismatch."""
        items = [_observation("alpha"), _observation("beta", "scanner")]
        registry = InMemoryPluginRegistry(items, [
            InstanceBinding("first", "alpha", "forge"),
            InstanceBinding("second", "beta", "scanner"),
        ])
        for instance_id, kind, capabilities in (
            ("missing", "forge", ()), ("alpha", "forge", ()),
            ("first", "scanner", ("discover",)),
            ("first", "forge", ("missing",)),
            ("first", "forge", ("discover", "missing")),
            ("first", "forge", ("discover", "discover")),
            ("first", "forge", ["discover"]), ("first", "unknown", ()),
        ):
            with self.subTest(instance=instance_id, kind=kind, capabilities=capabilities):
                with self.assertRaises(PluginSelectionError):
                    registry.select(instance_id, kind=kind, required_capabilities=capabilities)
        self.assertEqual(registry.select("first", kind="forge", required_capabilities=())
                         .registration.manifest.plugin_id, "alpha")

    def test_incompatible_and_unvalidated_metadata(self) -> None:
        """Do not assume direct dataclass construction established validity."""
        item = _observation("alpha")
        for field in ("schema_version", "contract_version"):
            invalid = replace(item, manifest=replace(item.manifest, **{field: 2}))
            with self.subTest(field=field), self.assertRaises(ManifestCompatibilityError):
                InMemoryPluginRegistry([invalid], [])
        for changes in ({"schema_version": True}, {"contract_version": 1.0},
                        {"kind": "unknown"}, {"name": "invalid\nname"},
                        {"capabilities": ["discover"]},
                        {"capabilities": ("discover", "discover")},
                        {"entrypoint": "../plugin"}, {"required_executables": ("/bin/git",)}):
            invalid = replace(item, manifest=replace(item.manifest, **changes))
            with self.subTest(changes=changes), self.assertRaises(ManifestValidationError):
                InMemoryPluginRegistry([invalid], [])

    def test_path_consistency(self) -> None:
        """Reject inconsistent or nonabsolute observations without filesystem I/O."""
        item = _observation("alpha")
        for changed in (
            replace(item, manifest_path=Path("plugin.json")),
            replace(item, manifest_path=item.manifest_path.with_name("other.json")),
            replace(item, executable_path=Path("/elsewhere/plugin")),
            replace(item, executable_path=item.executable_path.parent / "../plugin"),
            replace(item, executable_path=str(item.executable_path)),
        ):
            with self.subTest(changed=changed), self.assertRaises(RegistryValidationError):
                InMemoryPluginRegistry([changed], [])

    def test_immutable_and_safe_diagnostics(self) -> None:
        """Keep the accepted snapshot immutable and reject without echoing input."""
        item = _observation("alpha")
        registry = InMemoryPluginRegistry([item], [InstanceBinding("one", "alpha", "forge")])
        for target, field, value in (
            (registry, "_inventory", ()), (registry.inventory()[0], "manifest", None),
            (registry.instances()[0], "binding", None),
            (registry.instances()[0].binding, "instance_id", "other"),
        ):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(target, field, value)
        with self.assertRaises(PluginSelectionError) as result:
            registry.select("synthetic-secret\n", kind="forge", required_capabilities=())
        self.assertNotIn("synthetic-secret", str(result.exception))
