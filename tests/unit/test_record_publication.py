"""Exercise atomic record publication with isolated local storage and failures."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from noctis_lorica.record_publication import (
    MAX_RECORD_BYTES, STAGING_PREFIX, IndeterminatePublicationError,
    RecordPublicationError, publish_record,
)
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

DEPLOYMENT = "example-deployment"
STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"


class RecordPublicationTests(unittest.TestCase):
    """Verify local record replacement without initializing or escaping storage."""

    def setUp(self) -> None:
        """Provision an isolated root, marker, existing parent and record."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "storage"
        self.root.mkdir(mode=0o700)
        self.marker = self.root / MARKER_NAME
        self.marker.write_bytes(storage_marker(DEPLOYMENT, STORAGE))
        self.marker.chmod(0o640)
        self.parent = self.root / "registry"
        self.parent.mkdir(mode=0o700)
        self.target = self.parent / "record.json"
        self.target.write_bytes(b"old")
        self.target.chmod(0o600)
        self.identity = preflight_storage(self.root, deployment_id=DEPLOYMENT, storage_id=STORAGE)

    def publish(self, path="registry/record.json", data=b"new", **kwargs) -> None:
        """Publish through the trusted synthetic observation.

        :param path: Root-relative literal record path.
        :param data: Synthetic record bytes.
        :param kwargs: Explicit publication options.
        """
        publish_record(self.identity, path, data, **kwargs)

    def test_replacement_and_explicit_creation(self) -> None:
        """Replace atomically, support explicit missing targets, preserve other data."""
        marker = self.marker.read_bytes()
        with self.target.open("rb") as old:
            self.publish(mode=0o640)
            self.assertEqual(old.read(), b"old")
        self.assertEqual(self.target.read_bytes(), b"new")
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o640)
        with self.assertRaises(RecordPublicationError):
            self.publish("registry/absent.json")
        self.assertFalse((self.parent / "absent.json").exists())
        self.publish("registry/absent.json", allow_missing=True)
        self.assertEqual((self.parent / "absent.json").read_bytes(), b"new")
        self.assertEqual(self.marker.read_bytes(), marker)
        self.assertEqual(set(self.parent.iterdir()), {self.target, self.parent / "absent.json"})

    def test_invalid_paths_and_inputs(self) -> None:
        """Reject traversal, reserved areas, missing parents and unsafe inputs."""
        for path in ("/registry/record.json", "registry/../outside", "registry//record.json",
                     "registry/./record.json", "registry/.hidden", "registry/record.json/",
                     "reports/record.json", "config/record.json", MARKER_NAME, "registry/missing/file",
                     "registry/" + "a" * 256, "registry/" + "/".join(["a"] * 33)):
            with self.subTest(path=path), self.assertRaises(RecordPublicationError):
                self.publish(path, allow_missing=True)
        for data in (b"", b"x" * (MAX_RECORD_BYTES + 1), "text"):
            with self.subTest(type=type(data)), self.assertRaises(RecordPublicationError):
                self.publish(data=data)
        with self.assertRaises(RecordPublicationError):
            self.publish(mode=0o666)
        self.assertEqual(list(self.parent.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_links_and_special_objects(self) -> None:
        """Reject symlink parents, linked files and special destinations without writes."""
        outside = self.base / "outside"
        outside.mkdir()
        original = outside / "record.json"
        original.write_bytes(b"outside")
        original.chmod(0o600)
        (self.root / "runs").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(RecordPublicationError):
            self.publish("runs/record.json")
        self.target.unlink()
        self.target.symlink_to(original)
        with self.assertRaises(RecordPublicationError):
            self.publish()
        self.target.unlink()
        os.link(original, self.target)
        with self.assertRaises(RecordPublicationError):
            self.publish()
        self.target.unlink()
        os.mkfifo(self.target)
        with self.assertRaises(RecordPublicationError):
            self.publish()
        self.assertEqual(original.read_bytes(), b"outside")
        self.assertEqual(list(self.parent.iterdir()), [self.target])

    def test_identity_rechecked_before_writes(self) -> None:
        """Fail if the marker or root changes after the prior observation."""
        self.marker.write_bytes(storage_marker(DEPLOYMENT, "f5ca3918-ea18-43d3-b5ba-05031525f35a"))
        with self.assertRaises(RecordPublicationError):
            self.publish()
        self.marker.write_bytes(storage_marker(DEPLOYMENT, STORAGE))
        old_root = self.base / "old-storage"
        self.root.rename(old_root)
        self.root.mkdir()
        self.marker.write_bytes(storage_marker(DEPLOYMENT, STORAGE))
        self.marker.chmod(0o640)
        with self.assertRaises(RecordPublicationError):
            self.publish()
        self.assertEqual((old_root / "registry/record.json").read_bytes(), b"old")
        self.assertEqual(list(self.root.iterdir()), [self.marker])

    def test_failure_before_replace_preserves_record_and_orphan(self) -> None:
        """Clean only owned staging, preserving destination and unrelated orphan."""
        orphan = self.parent / (STAGING_PREFIX + "orphan")
        orphan.write_bytes(b"unrelated")
        with patch("noctis_lorica.record_publication.os.fsync", side_effect=OSError("secret-sentinel")):
            with self.assertRaises(RecordPublicationError) as caught:
                self.publish()
        self.assertNotIsInstance(caught.exception, IndeterminatePublicationError)
        self.assertNotIn("secret-sentinel", str(caught.exception))
        self.assertEqual(self.target.read_bytes(), b"old")
        self.assertEqual(orphan.read_bytes(), b"unrelated")
        self.assertEqual(set(self.parent.iterdir()), {self.target, orphan})
        fixed = UUID("12345678-1234-1234-1234-123456789abc")
        collision = self.parent / (STAGING_PREFIX + fixed.hex)
        collision.write_bytes(b"existing staging")
        with patch("noctis_lorica.record_publication.uuid4", return_value=fixed):
            with self.assertRaises(RecordPublicationError):
                self.publish()
        self.assertEqual(collision.read_bytes(), b"existing staging")

    def test_indeterminate_replace_and_directory_flush(self) -> None:
        """Distinguish uncertain publication from definite pre-replace failure."""
        with patch("noctis_lorica.record_publication.os.replace", side_effect=OSError("secret-sentinel")):
            with self.assertRaises(IndeterminatePublicationError):
                self.publish()
        self.assertEqual(self.target.read_bytes(), b"old")
        real_fsync = os.fsync

        def fail_parent(descriptor: int) -> None:
            """Flush the staged file but simulate a parent flush failure."""
            if os.fstat(descriptor).st_ino == self.parent.stat().st_ino:
                raise OSError("secret-sentinel")
            real_fsync(descriptor)

        with patch("noctis_lorica.record_publication.os.fsync", side_effect=fail_parent):
            with self.assertRaises(IndeterminatePublicationError) as caught:
                self.publish()
        self.assertNotIn("secret-sentinel", str(caught.exception))
        self.assertEqual(self.target.read_bytes(), b"new")
        self.assertEqual(list(self.parent.iterdir()), [self.target])
