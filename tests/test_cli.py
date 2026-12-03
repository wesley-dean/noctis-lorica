"""Exercise observable behavior at the initial console boundary.

Tests use an explicit argument vector and capture both output streams and the
process status represented by the console callable.  Installed distribution
metadata is replaced with a controlled value so the tests need neither a
package build nor access to a package index.  The real installed metadata
contract is verified separately by clean-install testing.
"""

import io
import os
import unittest
from collections.abc import Sequence
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from noctis_lorica import cli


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
                    "Operational commands are not implemented",
                    " ".join(stdout.split()),
                )
                self.assertEqual(stderr, "")
                metadata.assert_not_called()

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
                self.assertIn("unrecognized arguments", stderr)
                metadata.assert_not_called()

    def test_no_arguments(self) -> None:
        """Do not report a successful observation when no command is available."""
        with patch.object(cli, "version") as metadata:
            status, stdout, stderr = self._invoke([])
        self.assertEqual(status, 1)
        self.assertEqual(stdout, "")
        self.assertIn("application commands are not implemented yet", stderr)
        metadata.assert_not_called()
