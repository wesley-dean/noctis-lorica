"""Exercise observable behavior at the initial console boundary.

Tests use an explicit argument vector and capture both output streams and the
process status represented by the console callable.  Installed distribution
metadata is replaced with a controlled value so the tests need neither a
package build nor access to a package index.  The real installed metadata
contract is verified separately by clean-install testing.
"""

import io
import json
import tempfile
import os
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from importlib.metadata import PackageNotFoundError
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import cli
from noctis_lorica.errors import ApplicationError, ConfigurationError


class CliTests(unittest.TestCase):
    """Protect the implemented options and reject unavailable functionality."""

    def _invoke(self, argv: Sequence[str]) -> tuple[int, str, str]:
        """Run the entry point with an empty environment and capture results.

        Argparse uses SystemExit for help and invalid arguments; the console
        wrapper uses the return value for other invocations.  Normalize those
        paths to the same observable process status for assertions.

        :param argv: Argument vector excluding the executable name.
        :returns: Exit status, captured stdout, and captured stderr.
        """
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.dict(os.environ, {}, clear=True),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            try:
                status = cli.main(argv)
            except SystemExit as error:
                self.assertIsInstance(error.code, int)
                status = error.code
        return status, stdout.getvalue(), stderr.getvalue()

    def test_help(self) -> None:
        """Both help spellings succeed without reading version metadata."""
        for option in ("-h", "--help"):
            with (
                self.subTest(option=option),
                patch.object(cli, "version") as metadata,
            ):
                status, stdout, stderr = self._invoke([option])
                self.assertEqual(status, 0)
                self.assertIn("usage: noctis", stdout)
                self.assertIn("--version", stdout)
                self.assertIn(
                    "Selected independent operational commands are available",
                    " ".join(stdout.split()),
                )
                self.assertEqual(stderr, "")
                metadata.assert_not_called()

    def test_native_consumer_entrypoint(self) -> None:
        """Delegate exactly to named consumption, retaining its authority inputs."""
        with (
            patch.object(cli.sys, "argv", ["noctis-defectdojo-consumer", "--help"]),
            patch.object(cli, "main", return_value=1) as command,
        ):
            self.assertEqual(cli.defectdojo_main(), 1)
        command.assert_called_once_with(["consume", "--help"])

    def test_native_consumer_requires_explicit_selection(self) -> None:
        """The identity entry point cannot succeed as an argument-free plugin."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(cli.sys, "argv", ["noctis-defectdojo-consumer"]),
            patch.object(cli, "execute_consume") as execute,
            redirect_stdout(stdout),
            redirect_stderr(stderr),
            self.assertRaises(SystemExit) as error,
        ):
            cli.defectdojo_main()
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("invalid arguments", stderr.getvalue())
        execute.assert_not_called()

    def test_version(self) -> None:
        """Version output comes from the installed distribution contract."""
        with patch.object(cli, "version", return_value="9.8.7") as metadata:
            status, stdout, stderr = self._invoke(["--version"])
        self.assertEqual((status, stdout, stderr), (0, "9.8.7\n", ""))
        metadata.assert_called_once_with("noctis-lorica")

    def test_invalid_arguments(self) -> None:
        """Reject unknown options, abbreviations, and unimplemented commands."""
        for argv in (["--unknown"], ["--ver"], ["scan"], ["--version", "scan"]):
            with self.subTest(argv=argv), patch.object(cli, "version") as metadata:
                status, stdout, stderr = self._invoke(argv)
                self.assertEqual(status, 2)
                self.assertEqual(stdout, "")
                self.assertIn("usage: noctis", stderr)
                self.assertIn("invalid arguments; run noctis --help", stderr)
                metadata.assert_not_called()

    def test_no_arguments(self) -> None:
        """Do not report a successful observation when no command is available."""
        with patch.object(cli, "version") as metadata:
            status, stdout, stderr = self._invoke([])
        self.assertEqual(status, 1)
        self.assertEqual(stdout, "")
        self.assertIn("an explicit command is required", stderr)
        metadata.assert_not_called()

    def test_argument_values_are_not_echoed(self) -> None:
        """Discard arbitrary argument text, including control characters."""
        secret = "synthetic-secret\n\x1b[31m"
        for argv in ([secret], ["--unknown=" + secret], ["--version=" + secret]):
            with self.subTest(argv=argv):
                status, stdout, stderr = self._invoke(argv)
                self.assertEqual(status, 2)
                self.assertEqual(stdout, "")
                self.assertIn("invalid arguments; run noctis --help", stderr)
                self.assertNotIn("synthetic-secret", stderr)
                self.assertNotIn("\x1b", stderr)
                self.assertNotIn("Traceback", stderr)

    def test_application_failures(self) -> None:
        """Map synthetic failures without disclosing messages or causes."""
        for failure, expected_status, diagnostic in (
            (ConfigurationError, 3, "invalid configuration"),
            (ApplicationError, 1, "execution failed"),
            (RuntimeError, 1, "unexpected execution failure"),
        ):
            with self.subTest(failure=failure):
                error = failure("synthetic-secret")
                error.__cause__ = ValueError("synthetic-cause")
                with patch.object(cli, "_dispatch", side_effect=error):
                    status, stdout, stderr = self._invoke([])
                self.assertEqual(status, expected_status)
                self.assertEqual(stdout, "")
                self.assertIn(diagnostic, stderr)
                self.assertNotIn("synthetic-secret", stderr)
                self.assertNotIn("synthetic-cause", stderr)
                self.assertNotIn("Traceback", stderr)

    def test_missing_package_metadata(self) -> None:
        """Report an actionable diagnostic rather than a metadata traceback."""
        with patch.object(
            cli, "version", side_effect=PackageNotFoundError("synthetic-secret")
        ):
            status, stdout, stderr = self._invoke(["--version"])
        self.assertEqual(status, 1)
        self.assertEqual(stdout, "")
        self.assertIn("reinstall noctis-lorica", stderr)
        self.assertNotIn("synthetic-secret", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_configuration_inspection(self) -> None:
        """Dispatch read-only inspection through the main CLI and safe error boundary."""
        root = Path(__file__).resolve().parents[2]
        fixture = root / "doc" / "deployment-v1.minimal.json"
        status, stdout, stderr = self._invoke(["config", "show", "--help"])
        self.assertEqual(status, 0)
        self.assertIn("--config", stdout)
        self.assertEqual(stderr, "")
        status, stdout, stderr = self._invoke(["config", "show", "--config", str(fixture), "--workers", "3"])
        self.assertEqual((status, stderr), (0, ""))
        self.assertEqual(json.loads(stdout)["execution"]["workers"], 3)
        self.assertTrue(json.loads(stdout)["redacted"])
        self.assertNotIn("example-deployment", stdout)
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory) / "synthetic-secret.json"
            location.write_text('{"token":"synthetic-secret"}', encoding="utf-8")
            status, stdout, stderr = self._invoke(["config", "show", "--config", str(location)])
            self.assertEqual((status, stdout), (3, ""))
            self.assertIn("invalid configuration", stderr)
            self.assertNotIn("synthetic-secret", stderr)
        status, stdout, stderr = self._invoke(
            ["config", "show", "--config", str(fixture), "--workers", "synthetic-secret"]
        )
        self.assertEqual((status, stdout), (2, ""))
        self.assertNotIn("synthetic-secret", stderr)
