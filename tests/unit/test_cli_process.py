"""Verify the CLI process boundary using temporary synthetic metadata.

These tests exercise the source entry point in a separate interpreter from
outside the repository.  The temporary distribution metadata is a fixture,
not an installed wheel; artifact validation belongs to the clean-install
suite.  No real configuration, credentials, or network services are needed.
"""

import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path


class CliProcessTests(unittest.TestCase):
    """Protect process exit status and output under an isolated environment."""

    def _invoke(self, argv: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Run the source CLI with a fresh home and synthetic version metadata.

        Use an absolute interpreter path and an explicit source path rather
        than inherited PYTHONPATH or an installed application.  Give the
        child only controlled environment values and a temporary working
        directory, with a bounded execution time.  Temporary files are
        removed automatically when the invocation finishes.

        :param argv: Arguments excluding the executable name.
        :returns: Completed process with captured text output and exit status.
        :raises subprocess.TimeoutExpired: The child exceeded its time limit.
        :raises OSError: The fixture or process could not be created.
        """
        source = Path(__file__).resolve().parents[2] / "src"
        with tempfile.TemporaryDirectory(prefix="noctis-cli-") as directory:
            root = Path(directory)
            metadata = root / "noctis_lorica-9.8.7.dist-info"
            metadata.mkdir()
            (metadata / "METADATA").write_text(
                "Metadata-Version: 2.1\nName: noctis-lorica\nVersion: 9.8.7\n",
                encoding="utf-8",
            )
            bootstrap = (
                "import sys; "
                "sys.path[:0] = sys.argv[1:3]; "
                "from noctis_lorica.cli import main; "
                "raise SystemExit(main(sys.argv[3:]))"
            )
            return subprocess.run(
                [sys.executable, "-I", "-B", "-c", bootstrap,
                 str(source), str(root), *argv],
                cwd=root,
                env={"HOME": str(root), "LC_ALL": "C", "NO_COLOR": "1"},
                capture_output=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )

    def test_information_options(self) -> None:
        """Help and version succeed without credentials or an installed wheel."""
        for argv, expected in ((["--help"], "usage: noctis"),
                               (["--version"], "9.8.7\n")):
            with self.subTest(argv=argv):
                result = self._invoke(argv)
                self.assertEqual(result.returncode, 0)
                self.assertIn(expected, result.stdout)
                self.assertEqual(result.stderr, "")

    def test_failure_options(self) -> None:
        """Unavailable commands fail without polluting standard output."""
        for argv, status, diagnostic in (
            ([], 1, "application commands are not implemented yet"),
            (["--unknown=synthetic-secret"], 2, "invalid arguments"),
        ):
            with self.subTest(argv=argv):
                result = self._invoke(argv)
                self.assertEqual(result.returncode, status)
                self.assertEqual(result.stdout, "")
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("synthetic-secret", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
