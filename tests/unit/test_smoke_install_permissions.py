"""Verify smoke-fixture permissions independently of the caller's umask.

The source-level regression uses inert synthetic console files and actual
reference manifests. No build backend, live provider, or credentials are
needed; the installed-wheel smoke check remains separate.
"""

import os
import stat
import tempfile
import unittest
from pathlib import Path

from noctis_lorica.plugin_discovery import discover_plugins
from smoke_install import _provision_reference_plugins


class SmokeInstallationPermissionsTests(unittest.TestCase):
    """Protect the reference installation fixture's directory and file modes."""

    def test_permissive_umask(self) -> None:
        """Provision discoverable private installations without changing umask."""
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            installed = work / "installed" / "bin" / "python"
            installed.parent.mkdir(parents=True)
            for name in ("github-forge", "gitea-forge", "megalinter-scanner",
                         "defectdojo-consumer"):
                (installed.parent / ("noctis-" + name)).write_bytes(
                    b"#!/bin/sh\nexit 99\n")
            previous = os.umask(0)
            try:
                bindings = _provision_reference_plugins(root, work, str(installed))
                observed_umask = os.umask(0)
                self.assertEqual(observed_umask, 0)
                plugins = work / "plugins"
                self.assertEqual(stat.S_IMODE(plugins.stat().st_mode), 0o700)
                discovered = discover_plugins([plugins], excluded_roots=[])
                self.assertEqual({item.manifest.plugin_id for item in discovered},
                                 {"github", "gitea", "megalinter", "defectdojo"})
                self.assertEqual(len(bindings), 4)
                for item in discovered:
                    self.assertEqual(stat.S_IMODE(item.manifest_path.parent.stat().st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(item.executable_path.parent.stat().st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(item.manifest_path.stat().st_mode), 0o600)
                    self.assertEqual(stat.S_IMODE(item.executable_path.stat().st_mode), 0o700)
            finally:
                os.umask(previous)
