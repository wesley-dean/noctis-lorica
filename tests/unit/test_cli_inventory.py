"""Exercise the read-only plugin inventory command and its output boundary."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import cli


class InventoryCliTests(unittest.TestCase):
    """Verify complete inventory, safe failures, and inert inspection."""

    def setUp(self) -> None:
        """Create a private temporary installation root."""
        workspace = tempfile.TemporaryDirectory(prefix="noctis-inventory-")
        self.addCleanup(workspace.cleanup)
        self.workspace = Path(workspace.name).resolve()
        self.root = self.workspace / "plugins"
        self.root.mkdir(mode=0o700)

    def _install(self, name: str, **overrides: object) -> Path:
        """Create one synthetic installation containing an executable sentinel.

        :param name: Installation directory and default manifest ID.
        :param overrides: Synthetic manifest member replacements.
        :returns: Installation directory with an inert sentinel entry point.
        """
        directory = self.root / name
        directory.mkdir(mode=0o700)
        executable = directory / "plugin"
        executable.write_text('#!/bin/sh\n: > "${0%/*}/executed"\n', encoding="utf-8")
        executable.chmod(0o700)
        document = {
            "schema_version": 1, "id": name, "name": "Synthetic plugin",
            "version": "1.0", "type": "forge", "contract_version": 1,
            "entrypoint": "plugin", "capabilities": ["discover", "checkout"],
            "requirements": {"executables": ["git"]},
        }
        document.update(overrides)
        manifest = directory / "plugin.json"
        manifest.write_text(json.dumps(document), encoding="utf-8")
        manifest.chmod(0o600)
        return directory

    def _invoke(self, *arguments: str) -> tuple[int, str, str]:
        """Capture the callable's observable process status and output streams.

        :param arguments: Arguments excluding the executable name.
        :returns: Status, stdout, and stderr in that order.
        """
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            try:
                status = cli.main(arguments)
            except SystemExit as error:
                status = error.code
        return status, output.getvalue(), errors.getvalue()

    def _list(self, *arguments: str) -> tuple[int, str, str]:
        """Inspect the fixture root with optional additional command options.

        :param arguments: Additional list options.
        :returns: Status, stdout, and stderr in that order.
        """
        return self._invoke("plugins", "list", "--plugin-root", str(self.root), *arguments)

    def test_empty_inventory(self) -> None:
        """Report empty successful inspection distinctly in both output formats."""
        self.assertEqual(self._list(), (0, "No installed plugins.\n", ""))
        status, output, errors = self._list("--format", "json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual(json.loads(output), {"schema_version": 1, "plugins": []})

    def test_multiple_kinds_and_nonexecution(self) -> None:
        """List all implementations deterministically without executing sentinels."""
        directories = [self._install("zeta", type="consumer"),
                       self._install("beta", type="scanner"), self._install("alpha")]
        status, output, errors = self._list("--format", "json")
        self.assertEqual((status, errors), (0, ""))
        expected = [{"id": name, "kind": kind, "version": "1.0", "contract_version": 1,
                     "capabilities": ["discover", "checkout"], "required_executables": ["git"]}
                    for name, kind in (("alpha", "forge"), ("beta", "scanner"), ("zeta", "consumer"))]
        self.assertEqual(json.loads(output), {"schema_version": 1, "plugins": expected})
        self.assertEqual(self._list("--format", "json"), (0, output, ""))
        self.assertEqual(self._list(), (0, "".join(
            f"{row['id']} ({row['kind']}) version=1.0 contract=1 "
            "capabilities=discover,checkout requires=git\n" for row in expected
        ), ""))
        self.assertTrue(all(not (directory / "executed").exists() for directory in directories))
        self.assertNotIn(str(self.workspace), output)

    def test_repeatable_roots_and_exclusions(self) -> None:
        """Compose explicit roots and reject known excluded locations."""
        other = self.workspace / "other"
        other.mkdir(mode=0o700)
        self._install("alpha")
        status, output, errors = self._list("--plugin-root", str(other), "--format", "json")
        self.assertEqual((status, errors), (0, ""))
        self.assertEqual([p["id"] for p in json.loads(output)["plugins"]], ["alpha"])
        status, output, errors = self._list("--exclude-root", str(other), "--exclude-root", str(self.root))
        self.assertEqual((status, output), (1, ""))
        self.assertIn("plugin discovery failed", errors)
        self.assertNotIn(str(self.workspace), errors)

    def test_malformed_and_incompatible_manifest(self) -> None:
        """Reject invalid installations without partial results or input reflection."""
        self._install("alpha")
        broken = self._install("zeta", schema_version=2) / "plugin.json"
        for data, diagnostic in ((broken.read_bytes(), "incompatible plugin manifest version"),
                                 (b'{"synthetic-secret":', "invalid plugin manifest")):
            with self.subTest(diagnostic=diagnostic):
                broken.write_bytes(data)
                status, output, errors = self._list("--format", "json")
                self.assertEqual((status, output), (1, ""))
                self.assertIn(diagnostic, errors)
                self.assertNotIn("synthetic-secret", errors)
                self.assertNotIn(str(self.workspace), errors)
                self.assertNotIn("Traceback", errors)

    def test_duplicate_implementation(self) -> None:
        """Report duplicate implementation identity using a fixed diagnostic."""
        self._install("alpha")
        self._install("beta", id="alpha")
        status, output, errors = self._list("--format", "json")
        self.assertEqual((status, output), (1, ""))
        self.assertIn("duplicate plugin ID", errors)
        self.assertNotIn("alpha", errors)

    def test_missing_root(self) -> None:
        """Distinguish failed discovery from empty successful inspection."""
        self.root.rmdir()
        status, output, errors = self._list("--format", "json")
        self.assertEqual((status, output), (1, ""))
        self.assertIn("plugin discovery failed", errors)
        self.assertNotIn(str(self.root), errors)

    def test_syntax_help_and_version(self) -> None:
        """Keep help, version and syntax failures independent of discovery."""
        with patch.object(cli, "discover_plugins") as discover, patch.object(cli, "version", return_value="9.8.7"):
            for args in (("--help",), ("plugins", "--help"), ("plugins", "list", "--help")):
                status, output, errors = self._invoke(*args)
                self.assertEqual((status, errors), (0, ""))
                self.assertIn("usage: noctis", output)
            self.assertEqual(self._invoke("--version"), (0, "9.8.7\n", ""))
            for args in (("plugins",), ("plugins", "list"), ("plugins", "synthetic-secret"),
                         ("plugins", "list", "--plugin-r", str(self.root)),
                         ("plugins", "list", "--plugin-root", str(self.root), "--format", "synthetic-secret"),
                         ("--version", "plugins", "list", "--plugin-root", str(self.root))):
                with self.subTest(args=args):
                    status, output, errors = self._invoke(*args)
                    self.assertEqual((status, output), (2, ""))
                    self.assertIn("invalid arguments", errors)
                    self.assertNotIn("synthetic-secret", errors)
                    self.assertNotIn(str(self.root), errors)
            discover.assert_not_called()

    def test_process_without_configuration(self) -> None:
        """Exercise the source command in an isolated external subprocess."""
        directory = self._install("alpha")
        source = Path(__file__).resolve().parents[2] / "src"
        bootstrap = ("import sys; sys.path.insert(0, sys.argv[1]); "
                     "from noctis_lorica.cli import main; raise SystemExit(main(sys.argv[2:]))")
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "-c", bootstrap, str(source),
             "plugins", "list", "--plugin-root", str(self.root), "--format", "json"],
            cwd=self.workspace, env={"HOME": str(self.workspace), "LC_ALL": "C", "NO_COLOR": "1"},
            capture_output=True, encoding="utf-8", timeout=15, check=False,
        )
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(json.loads(result.stdout)["plugins"][0]["id"], "alpha")
        self.assertFalse((directory / "executed").exists())
