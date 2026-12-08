"""Exercise local prepared-intelligence validation without acquiring intelligence.

Fixture bytes are inert examples, not a real Semgrep ruleset or a usable Trivy
database. Linux mount IDs and descriptor checks run against temporary files;
the selected ext4 mount-type requirement is isolated from the CI filesystem.
"""

import copy
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import prepared_intelligence as intelligence


def canonical(value):
    """Encode a synthetic record using the governed canonical JSON encoding."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


class PreparedIntelligenceTests(unittest.TestCase):
    """Verify independent selection, safe tree observation and refusal paths."""

    def setUp(self):
        """Create a private local fixture outside any shared writable ancestor."""
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "snapshot"
        self.root.mkdir(mode=0o700)
        (self.root / "rules").mkdir(mode=0o700)
        self.file = self.root / "rules" / "example.yml"
        self.file.write_bytes(b"synthetic fixture\n")
        self.file.chmod(0o600)
        self.value = {
            "schema_version": 1,
            "snapshot_id": "synthetic-rules-1",
            "analyzer_id": "REPOSITORY_SEMGREP",
            "analyzer_version": "1.182.1",
            "local_image_id": "sha256:" + "a" * 64,
            "inputs": {"rules": {
                "schema": "synthetic-rules-schema",
                "distribution": "operator-controlled fixture",
                "verification_record_id": "fixture-verification",
                "upstream_release": None,
                "built_at": "2026-12-06T12:00:00Z",
                "acquired_at": "2026-12-06T13:00:00Z",
                "prepared_at": "2026-12-06T14:00:00Z",
                "expires_at": "2026-12-07T12:00:00Z",
                "max_age_seconds": 86400}},
            "inventory": [
                {"path": "rules", "kind": "directory", "size": None, "sha256": None},
                {"path": "rules/example.yml", "kind": "file", "size": self.file.stat().st_size,
                 "sha256": hashlib.sha256(self.file.read_bytes()).hexdigest()}],
        }
        self.expected = {key: self.value[key] for key in (
            "snapshot_id", "analyzer_id", "analyzer_version", "local_image_id")}
        self.expected["inputs"] = {"rules": {"schema": "synthetic-rules-schema", "max_age_seconds": 86400}}
        self.now = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)
        mount_check = patch.object(intelligence, "_local_mount")
        self.mount_check = mount_check.start()
        self.addCleanup(mount_check.stop)

    def verify(self, **overrides):
        """Verify a synthetic independently selected record against local bytes."""
        record = canonical(self.value)
        options = {
            "expected_sha256": hashlib.sha256(record).hexdigest(),
            "expected": self.expected, "root": self.root,
            "excluded_roots": (self.base / "storage", self.base / "workspaces"),
            "now": self.now, "minimum_free_bytes": 1, "protected": lambda: True,
        }
        options.update(overrides)
        return intelligence.verify_prepared_intelligence(record, **options)

    def test_complete_snapshot(self):
        """Retain exact metadata bytes and read every file without changing it."""
        original = self.file.read_bytes()
        result = self.verify()
        self.assertEqual(result.record, canonical(self.value))
        self.assertEqual(result.document(), self.value)
        self.assertEqual(self.file.read_bytes(), original)
        self.mount_check.assert_called_once()

    def test_exact_selection(self):
        """Reject mismatched identity, image, native schema or independent age."""
        for field, changed in (
            ("snapshot_id", "other"), ("analyzer_id", "REPOSITORY_TRIVY"),
            ("analyzer_version", "0.0.0"), ("local_image_id", "sha256:" + "b" * 64),
            ("inputs", {"rules": {"schema": "other", "max_age_seconds": 86400}}),
            ("inputs", {"rules": {"schema": "synthetic-rules-schema", "max_age_seconds": 86401}}),
        ):
            with self.subTest(field=field), self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify(expected=dict(self.expected, **{field: changed}))
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify(expected_sha256="b" * 64)

    def test_freshness_and_expiry(self):
        """Use upstream build age and reject future preparation or expiry."""
        for now in (
            datetime(2026, 12, 6, 13, tzinfo=timezone.utc),
            datetime(2026, 12, 7, 12, tzinfo=timezone.utc),
            datetime(2026, 12, 7, 10),
        ):
            with self.subTest(now=now), self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify(now=now)
        self.value["inputs"]["rules"]["expires_at"] = "2026-12-07T09:00:00Z"
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify()

    def test_closed_canonical_record(self):
        """Reject duplicate members, noncanonical bytes and unknown fields."""
        record = canonical(self.value)
        for invalid in (
            record + b"\n", b'{"schema_version":1,"schema_version":1}',
            canonical(dict(self.value, schema_version=True)),
            canonical(dict(self.value, unexpected=True)),
        ):
            with self.subTest(record=invalid[:40]), self.assertRaises(intelligence.PreparedIntelligenceError):
                intelligence.parse_prepared_intelligence(invalid)
        for path in ("rules/../escape", "rules//example.yml", "rules/bad,name"):
            changed = copy.deepcopy(self.value)
            changed["inventory"][1]["path"] = path
            with self.subTest(path=path), self.assertRaises(intelligence.PreparedIntelligenceError):
                intelligence.parse_prepared_intelligence(canonical(changed))

    def test_trivy_role_record_shape(self):
        """Require independently selected auxiliary inputs without fabricating a DB."""
        value = copy.deepcopy(self.value)
        value["analyzer_id"] = "REPOSITORY_TRIVY"
        value["inputs"] = {"db": value["inputs"]["rules"]}
        for row in value["inventory"]:
            row["path"] = row["path"].replace("rules", "db", 1)
        parsed = intelligence.parse_prepared_intelligence(canonical(value))
        self.assertEqual(parsed.document()["analyzer_id"], "REPOSITORY_TRIVY")
        value["inputs"]["java-db"] = copy.deepcopy(value["inputs"]["db"])
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            intelligence.parse_prepared_intelligence(canonical(value))

    def test_missing_changed_and_extra_file(self):
        """Require complete exact contents, not merely a selected file's presence."""
        original = self.file.read_bytes()
        self.file.write_bytes(b"x" * len(original))
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify()
        self.file.unlink()
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify()
        self.file.write_bytes(original)
        (self.root / "rules" / "extra").write_bytes(b"extra")
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify()

    def test_unsafe_objects_and_permissions(self):
        """Reject links, special files and group/other writable objects."""
        extra = self.root / "rules" / "unsafe"
        for create in (
            lambda: extra.symlink_to(self.file),
            lambda: os.link(self.file, extra),
            lambda: os.mkfifo(extra),
        ):
            create()
            try:
                with self.assertRaises(intelligence.PreparedIntelligenceError):
                    self.verify()
            finally:
                extra.unlink()
        self.file.chmod(0o660)
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify()

    def test_nested_mount_rejected(self):
        """A different Linux mount ID rejects even an equal-device file."""
        original = intelligence._mount_id
        inode = self.file.stat().st_ino

        def selected(fd):
            """Model a nested bind mount without privileged mount operations."""
            return b"999999999" if os.fstat(fd).st_ino == inode else original(fd)

        with patch.object(intelligence, "_mount_id", side_effect=selected):
            with self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify()

    def test_bounds_disjoint_roots_and_protection(self):
        """Refuse insufficient capacity, root overlap and withdrawn protection."""
        for options in (
            {"minimum_free_bytes": 2**53 - 1},
            {"excluded_roots": (self.root, self.base / "workspaces")},
            {"protected": lambda: False},
        ):
            with self.subTest(options=options), self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify(**options)
        with patch.object(intelligence, "MAX_TREE_BYTES", 1):
            with self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify()
        with patch.object(intelligence, "MAX_ENTRIES", 1):
            with self.assertRaises(intelligence.PreparedIntelligenceError):
                self.verify()

    def test_protection_withdrawn_during_observation(self):
        """An initially admitted tree cannot override the final protection gate."""
        values = iter((True, False))
        with self.assertRaises(intelligence.PreparedIntelligenceError):
            self.verify(protected=lambda: next(values))


class LocalMountTests(unittest.TestCase):
    """Verify mount-type discrimination independently from the CI filesystem."""

    def test_ext4_and_unsupported_filesystem(self):
        """Only the bounded reference ext4 profile is selected by this helper."""
        for fs in (b"ext4", b"nfs", b"overlay"):
            data = b"42 1 8:1 / /mnt rw - " + fs + b" /dev/test rw\n"
            with patch.object(intelligence, "_proc_bytes", return_value=data):
                if fs == b"ext4":
                    intelligence._local_mount(b"42")
                else:
                    with self.assertRaises(intelligence.PreparedIntelligenceError):
                        intelligence._local_mount(b"42")
