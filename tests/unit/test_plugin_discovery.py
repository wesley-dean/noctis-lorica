"""Verify discovery against isolated synthetic Linux installations."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.plugin_discovery import PluginDiscoveryError, discover_plugins
from noctis_lorica.plugin_manifest import (
    MAX_MANIFEST_BYTES, ManifestCompatibilityError, ManifestValidationError,
)


def _install(root: Path, name: str, **overrides: object) -> Path:
    """Create an inert fixture with an executable sentinel script.

    :param root: Temporary search root owned by the test.
    :param name: Installation directory and default implementation ID.
    :param overrides: Synthetic manifest field replacements.
    :returns: Newly created installation directory.
    """
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    installation = root / name
    installation.mkdir(mode=0o700)
    (installation / "bin").mkdir(mode=0o700)
    executable = installation / "bin" / "plugin"
    executable.write_text(
        '#!/bin/sh\n: > "${0%/*}/executed"\n', encoding="utf-8"
    )
    executable.chmod(0o700)
    manifest = {
        "schema_version": 1, "id": name, "name": "Synthetic plugin",
        "version": "1.0", "type": "forge", "contract_version": 1,
        "entrypoint": "bin/plugin", "capabilities": ["discover"],
        "requirements": {"executables": ["synthetic-unavailable-tool"]},
    }
    manifest.update(overrides)
    (installation / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    (installation / "plugin.json").chmod(0o600)
    return installation


class DiscoveryTests(unittest.TestCase):
    """Protect deterministic enumeration and filesystem trust boundaries."""

    def setUp(self) -> None:
        """Own and clean a fresh directory tree for each test."""
        workspace = tempfile.TemporaryDirectory(prefix="noctis-discovery-")
        self.addCleanup(workspace.cleanup)
        self.workspace = Path(workspace.name).resolve()
        self.root = self.workspace / "plugins"
        self.root.mkdir(mode=0o700)

    def test_order_and_nonexecution(self) -> None:
        """Preserve configured root order, lexical child order and inertness."""
        other = self.workspace / "other"
        second = _install(self.root, "zeta")
        first = _install(self.root, "alpha", type="scanner")
        third = _install(other, "third", type="consumer")
        (self.root / "README").write_text("ordinary file", encoding="utf-8")
        (self.root / "unrelated").mkdir(mode=0o700)
        found = discover_plugins([other, self.root], excluded_roots=[])
        self.assertEqual([p.manifest.plugin_id for p in found], ["third", "alpha", "zeta"])
        for item, directory in zip(found, (third, first, second), strict=True):
            self.assertEqual(item.manifest_path, directory / "plugin.json")
            self.assertEqual(item.executable_path, directory / "bin/plugin")
            self.assertFalse((directory / "bin/executed").exists())
        self.assertEqual(found[0].manifest.required_executables,
                         ("synthetic-unavailable-tool",))

    def test_empty_and_nonrecursive(self) -> None:
        """Do not search implicit paths or descend into unrelated subtrees."""
        _install(self.root / "nested", "hidden")
        self.assertEqual(discover_plugins([], excluded_roots=[]), ())
        self.assertEqual(discover_plugins([self.root], excluded_roots=[]), ())

    def test_duplicate_ids_preserved_for_registry(self) -> None:
        """Do not silently choose one of multiple matching implementations."""
        _install(self.root, "first", id="duplicate")
        _install(self.root, "second", id="duplicate")
        found = discover_plugins([self.root], excluded_roots=[])
        self.assertEqual([p.manifest.plugin_id for p in found], ["duplicate", "duplicate"])

    def test_invalid_roots(self) -> None:
        """Reject missing, relative, traversing, broad, file and linked roots."""
        alias = self.workspace / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        ordinary = self.workspace / "ordinary"
        ordinary.touch()
        for root in (self.workspace / "missing", Path("relative"), Path("/"),
                     self.root / ".." / "plugins", ordinary, alias):
            with self.subTest(root=root), self.assertRaises(PluginDiscoveryError):
                discover_plugins([root], excluded_roots=[])
        for roots in ([self.root, self.root], [self.workspace, self.root]):
            with self.subTest(roots=roots), self.assertRaises(PluginDiscoveryError):
                discover_plugins(roots, excluded_roots=[])

    def test_excluded_roots(self) -> None:
        """Reject either containment direction, including aliases and future paths."""
        outside = self.workspace / "source"
        outside.mkdir()
        alias = self.workspace / "source-alias"
        alias.symlink_to(self.root, target_is_directory=True)
        for exclusion in (self.root, self.workspace, self.root / "future", alias):
            with self.subTest(exclusion=exclusion), self.assertRaises(PluginDiscoveryError):
                discover_plugins([self.root], excluded_roots=[exclusion])
        self.assertEqual(discover_plugins([self.root], excluded_roots=[outside]), ())

    def test_symlinks(self) -> None:
        """Reject symlinked ancestors, candidates, manifests and entry paths."""
        installation = _install(self.root, "fixture")
        outside = _install(self.workspace / "outside", "other")
        alias = self.workspace / "ancestor"
        alias.symlink_to(self.workspace, target_is_directory=True)
        with self.assertRaises(PluginDiscoveryError):
            discover_plugins([alias / "plugins"], excluded_roots=[])
        candidate = self.root / "alias"
        candidate.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(PluginDiscoveryError):
            discover_plugins([self.root], excluded_roots=[])
        candidate.unlink()
        for relative, target in (
            ("plugin.json", outside / "plugin.json"),
            ("bin/plugin", outside / "bin/plugin"),
            ("bin", outside / "bin"),
            ("bin/plugin", installation / "plugin.json"),
        ):
            with self.subTest(relative=relative, target=target):
                original = installation / relative
                saved = original.with_name(original.name + ".saved")
                original.rename(saved)
                original.symlink_to(target, target_is_directory=target.is_dir())
                try:
                    with self.assertRaises(PluginDiscoveryError):
                        discover_plugins([self.root], excluded_roots=[])
                finally:
                    original.unlink()
                    saved.rename(original)

    def test_unsafe_file_types_and_hard_links(self) -> None:
        """Reject special files before reading and hard-linked control files."""
        installation = _install(self.root, "fixture")
        for relative in ("plugin.json", "bin/plugin"):
            original = installation / relative
            saved = original.with_name(original.name + ".saved")
            original.rename(saved)
            for kind in ("fifo", "directory", "hard-link"):
                with self.subTest(relative=relative, kind=kind):
                    if kind == "fifo":
                        os.mkfifo(original, 0o600)
                    elif kind == "directory":
                        original.mkdir()
                    else:
                        os.link(saved, original)
                    try:
                        with self.assertRaises(PluginDiscoveryError):
                            discover_plugins([self.root], excluded_roots=[])
                    finally:
                        if original.is_dir():
                            original.rmdir()
                        else:
                            original.unlink()
            saved.rename(original)

    def test_permissions_and_missing_executable(self) -> None:
        """Fail closed for writable installation objects and unavailable entry points."""
        installation = _install(self.root, "fixture")
        for path in (self.root, installation, installation / "bin",
                     installation / "plugin.json", installation / "bin/plugin"):
            original = path.stat().st_mode & 0o777
            for mode in (original | 0o020, original | 0o002):
                with self.subTest(path=path, mode=mode):
                    path.chmod(mode)
                    try:
                        with self.assertRaises(PluginDiscoveryError):
                            discover_plugins([self.root], excluded_roots=[])
                    finally:
                        path.chmod(original)
        executable = installation / "bin/plugin"
        executable.chmod(0o600)
        with self.assertRaises(PluginDiscoveryError):
            discover_plugins([self.root], excluded_roots=[])
        executable.unlink()
        with self.assertRaises(PluginDiscoveryError):
            discover_plugins([self.root], excluded_roots=[])

    def test_manifest_validation_and_bounded_read(self) -> None:
        """Propagate manifest failures and bound the actual read size."""
        installation = _install(self.root, "fixture")
        path = installation / "plugin.json"
        valid = path.read_bytes()
        for data, error in (
            (b"{", ManifestValidationError),
            (valid.replace(b'"schema_version": 1', b'"schema_version": 2'),
             ManifestCompatibilityError),
            (valid.replace(b'bin/plugin', b'../plugin'), ManifestValidationError),
            (valid.ljust(MAX_MANIFEST_BYTES + 1, b" "), ManifestValidationError),
        ):
            with self.subTest(error=error), self.assertRaises(error):
                path.write_bytes(data)
                discover_plugins([self.root], excluded_roots=[])
        path.write_bytes(valid + b" " * (MAX_MANIFEST_BYTES - len(valid)))
        self.assertEqual(len(discover_plugins([self.root], excluded_roots=[])), 1)
        path.write_bytes(valid)
        with path.open("ab") as stream:
            stream.truncate(10 * MAX_MANIFEST_BYTES)
        with patch("noctis_lorica.plugin_discovery.parse_manifest") as parser:
            parser.side_effect = ManifestValidationError("synthetic rejection")
            with self.assertRaises(ManifestValidationError):
                discover_plugins([self.root], excluded_roots=[])
            self.assertEqual(len(parser.call_args.args[0]), MAX_MANIFEST_BYTES + 1)

    def test_no_partial_inventory_and_safe_diagnostics(self) -> None:
        """Fail the complete discovery operation without echoing arbitrary paths."""
        _install(self.root, "alpha")
        broken = _install(self.root, "zeta")
        (broken / "bin/plugin").unlink()
        with self.assertRaises(PluginDiscoveryError) as error:
            discover_plugins([self.root], excluded_roots=[])
        self.assertNotIn(str(self.workspace), str(error.exception))
        self.assertNotIn("zeta", str(error.exception))

    def test_misplaced_manifest(self) -> None:
        """Reject a root-level manifest instead of silently ignoring it."""
        (self.root / "plugin.json").touch()
        with self.assertRaises(PluginDiscoveryError):
            discover_plugins([self.root], excluded_roots=[])
