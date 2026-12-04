"""Exercise complete report copying on a protected local filesystem."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from noctis_lorica.report_staging import ReportStagingError, stage_report_tree
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker


def contents(root):
    """Collect synthetic fixture paths and exact file hashes without following links."""
    return {str(path.relative_to(root)): None if path.is_dir() else
            hashlib.sha256(path.read_bytes()).hexdigest() for path in root.rglob("*")}


class ReportStagingTests(unittest.TestCase):
    """Verify verbatim local staging and fail-closed unsafe object handling."""

    def setUp(self):
        """Provision existing protected destination and fictional scanner output."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.storage = root / "storage"
        self.storage.mkdir(mode=0o700)
        storage_id = str(uuid4())
        (self.storage / MARKER_NAME).write_bytes(storage_marker("deployment", storage_id))
        self.identity = preflight_storage(self.storage, deployment_id="deployment", storage_id=storage_id)
        self.generation = new_generation_identity("deployment", str(uuid4()), str(uuid4()), "scanner-one")
        self.parent = self.storage / "reports" / self.generation.project_id / self.generation.run_id
        self.parent.mkdir(parents=True, mode=0o700)
        self.source = root / "megalinter-reports"
        self.source.mkdir()
        for name in ("sarif", "logs", "empty", "auxiliary"):
            (self.source / name).mkdir()
        for name, data in {
            "sarif/individual.sarif": b"synthetic individual",
            "aggregate.sarif": b"synthetic aggregate",
            "logs/scanner.log": b"first\r\nsecond\n",
            "auxiliary/SBOM.json": b"\x00\xff\x01",
            "auxiliary/Report with spaces.txt": b"",
            "auxiliary/\u00e9.txt": b"original bytes",
            ".hidden": b"hidden report",
        }.items():
            (self.source / name).write_bytes(data)
        self.staging_id = str(uuid4())
        self.expected = self.parent / (".noctis-stage-" + self.staging_id)

    def stage(self, **kwargs):
        """Invoke with the explicit candidate identity and trusted synthetic guard."""
        options = {"staging_id": self.staging_id, "quiescent": lambda: True}
        options.update(kwargs)
        return stage_report_tree(self.identity, self.generation, self.source, **options)

    def test_verbatim_copy(self):
        """Preserve every name, byte and empty directory without moving source."""
        before = contents(self.source)
        (self.source / "logs/scanner.log").chmod(0o755)
        staged = self.stage()
        self.assertEqual(staged.directory, self.expected)
        self.assertEqual(contents(staged.reports), before)
        self.assertEqual(contents(self.source), before)
        self.assertEqual((self.source / "logs/scanner.log").stat().st_mode & 0o777, 0o755)
        self.assertEqual((staged.reports / "logs/scanner.log").stat().st_mode & 0o777, 0o600)
        self.assertEqual(staged.reports.stat().st_mode & 0o777, 0o700)
        self.assertFalse((self.parent / self.generation.generation_id).exists())
        with self.assertRaises(ReportStagingError):
            self.stage()
        self.assertEqual(contents(staged.reports), before)

    def test_unsafe_objects(self):
        """Reject escape symlinks, hardlinks, FIFO and unsafe lexical names."""
        target = self.source / "unsafe"
        outside = self.source.parent / "outside"
        outside.write_bytes(b"external")
        for make in (lambda: target.symlink_to(outside),
                     lambda: os.link(outside, target), lambda: os.mkfifo(target)):
            with self.subTest(make=make):
                make()
                with self.assertRaises(ReportStagingError):
                    self.stage(staging_id=str(uuid4()))
                self.assertTrue(target.exists() or target.is_symlink())
                target.unlink()
        (self.source / "unsafe\\name").touch()
        with self.assertRaises(ReportStagingError):
            self.stage()
        self.assertEqual(outside.read_bytes(), b"external")

    def test_interrupted_copy_and_source_unchanged(self):
        """Retain only private incomplete stage on injected failure, never publish."""
        before = contents(self.source)
        with patch("noctis_lorica.report_staging._copy_file", side_effect=OSError("private failure")):
            with self.assertRaisesRegex(ReportStagingError, "^report staging rejected or incomplete"):
                self.stage()
        self.assertTrue(self.expected.is_dir())
        self.assertEqual(contents(self.source), before)
        with self.assertRaises(ReportStagingError):
            self.stage()

    def test_detect_source_change(self):
        """Detect observed source modification after one file is copied."""
        from noctis_lorica.report_staging import _copy_file
        changed = False

        def copy_then_change(source, destination, name, original):
            """Inject a source mutation after an actual successful copy."""
            nonlocal changed
            _copy_file(source, destination, name, original)
            if not changed:
                changed = True
                descriptor = os.open(name, os.O_WRONLY | os.O_APPEND, dir_fd=source)
                try:
                    os.write(descriptor, b"changed")
                finally:
                    os.close(descriptor)

        with patch("noctis_lorica.report_staging._copy_file", side_effect=copy_then_change):
            with self.assertRaises(ReportStagingError):
                self.stage()
        self.assertTrue(self.expected.is_dir())

    def test_guard_storage_and_symlink_root(self):
        """Reject unverified quiescence, replaced marker and linked original root."""
        with self.assertRaises(ReportStagingError):
            self.stage(quiescent=lambda: False)
        self.assertFalse(self.expected.exists())
        real = self.source.with_name("real")
        self.source.rename(real)
        self.source.symlink_to(real)
        with self.assertRaises(ReportStagingError):
            self.stage()
        self.assertFalse(self.expected.exists())
        self.source.unlink()
        real.rename(self.source)
        (self.storage / MARKER_NAME).write_bytes(storage_marker("deployment", str(uuid4())))
        with self.assertRaises(ReportStagingError):
            self.stage()
        self.assertFalse(self.expected.exists())

    def test_bounds(self):
        """Reject excessive tree depth or entry count rather than truncate."""
        for setting in ("MAX_DEPTH", "MAX_ENTRIES"):
            with self.subTest(setting=setting), patch("noctis_lorica.report_staging." + setting, 0):
                with self.assertRaises(ReportStagingError):
                    self.stage(staging_id=str(uuid4()))
