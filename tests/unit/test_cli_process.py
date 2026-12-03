"""Verify the CLI process boundary using temporary synthetic metadata.

These tests exercise the source entry point in a separate interpreter from
outside the repository.  The temporary distribution metadata is a fixture,
not an installed wheel; artifact validation belongs to the clean-install
suite.  No real configuration, credentials, or network services are needed.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path


class CliProcessTests(unittest.TestCase):
    """Protect process exit status and output under an isolated environment."""

    def _invoke(
        self, argv: Sequence[str], *, source: Path | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run the source CLI with a fresh home and synthetic version metadata.

        Use an absolute interpreter path and an explicit source path rather
        than inherited PYTHONPATH or an installed application.  Place the
        metadata-only fixture first so source-tree build metadata cannot
        override it.  Disable site initialization to exclude installed
        packages and site startup hooks from this standard-library test.
        Give the child controlled environment values and a temporary working
        directory, with a bounded execution time.  Temporary files are
        removed automatically when the invocation finishes.

        :param argv: Arguments excluding the executable name.
        :param source: Optional controlled source tree for regression tests;
            defaults to the maintained checkout source directory.
        :returns: Completed process with captured text output and exit status.
        :raises subprocess.TimeoutExpired: The child exceeded its time limit.
        :raises OSError: The fixture or process could not be created.
        """
        if source is None:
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
                [sys.executable, "-I", "-S", "-B", "-c", bootstrap,
                 str(root), str(source), *argv],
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

    def test_source_metadata_cannot_override_fixture(self) -> None:
        """Keep version reporting deterministic after local package builds.

        Stage the maintained package in a temporary source tree and add
        competing metadata in both supported distribution metadata formats.
        Never create or remove build artifacts in the maintained checkout.
        The subprocess must still resolve the synthetic fixture version.
        """
        maintained = Path(__file__).resolve().parents[2] / "src"
        for directory, filename in (
            ("noctis_lorica.egg-info", "PKG-INFO"),
            ("noctis_lorica-0.0.0.dev0.dist-info", "METADATA"),
        ):
            with (
                self.subTest(metadata=directory),
                tempfile.TemporaryDirectory(prefix="noctis-metadata-") as work,
            ):
                source = Path(work) / "src"
                shutil.copytree(
                    maintained / "noctis_lorica", source / "noctis_lorica",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )
                metadata = source / directory
                metadata.mkdir()
                (metadata / filename).write_text(
                    "Metadata-Version: 2.1\nName: noctis-lorica\n"
                    "Version: 0.0.0.dev0\n",
                    encoding="utf-8",
                )
                result = self._invoke(["--version"], source=source)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "9.8.7\n")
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
