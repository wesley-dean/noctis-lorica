"""Exercise storage identity and temporary filesystem probes without live mounts."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.storage_preflight import (
    MARKER_NAME, StoragePreflightError, preflight_storage, storage_marker,
)

DEPLOYMENT = "example-deployment"
STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
OTHER = "f5ca3918-ea18-43d3-b5ba-05031525f35a"


class StoragePreflightTests(unittest.TestCase):
    """Verify fail-closed local checks and absence of durable initialization."""

    def setUp(self) -> None:
        """Create an isolated existing root with an operator marker."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "storage"
        self.root.mkdir(mode=0o700)
        self.marker = self.root / MARKER_NAME
        self.marker.write_bytes(storage_marker(DEPLOYMENT, STORAGE))
        self.marker.chmod(0o640)

    def check(self, root: Path | str | None = None, *, storage_id: str = STORAGE):
        """Run preflight against the selected synthetic root and expected identity.

        :param root: Alternative root, or the fixture root.
        :param storage_id: Independently supplied expected UUID.
        :returns: Local identity observation.
        """
        return preflight_storage(self.root if root is None else root,
                                 deployment_id=DEPLOYMENT, storage_id=storage_id)

    def test_valid_root_preserves_contents(self) -> None:
        """Exercise actual local rename and flush without modifying existing data."""
        existing = self.root / "registry"
        existing.mkdir()
        record = existing / "record.json"
        record.write_bytes(b"original")
        before = self.marker.read_bytes()
        identity = self.check()
        self.assertEqual(identity.root, self.root)
        self.assertEqual(identity.storage_id, STORAGE)
        self.assertEqual(identity.inode, self.root.stat().st_ino)
        self.assertEqual(identity.device, self.root.stat().st_dev)
        self.assertNotIn(STORAGE, repr(identity))
        self.assertEqual(set(self.root.iterdir()), {self.marker, existing})
        self.assertEqual(record.read_bytes(), b"original")
        self.assertEqual(self.marker.read_bytes(), before)

    def test_wrong_or_missing_identity_never_writes(self) -> None:
        """Fail before any temporary probe or replacement state creation."""
        with patch("noctis_lorica.storage_preflight.os.mkdir") as mkdir:
            with self.assertRaises(StoragePreflightError):
                self.check(storage_id=OTHER)
            self.marker.unlink()
            with self.assertRaises(StoragePreflightError):
                self.check()
            with self.assertRaises(StoragePreflightError):
                self.check(self.base / "absent")
            mkdir.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse((self.base / "absent").exists())

    def test_symlinks_and_special_markers(self) -> None:
        """Reject linked roots, linked ancestors, linked markers and FIFOs."""
        alias = self.base / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        parent = self.base / "parent"
        parent.symlink_to(self.base, target_is_directory=True)
        for root in (alias, parent / "storage"):
            with self.subTest(root=root), self.assertRaises(StoragePreflightError):
                self.check(root)
        outside = self.base / "outside"
        original = self.marker.read_bytes()
        outside.write_bytes(original)
        self.marker.unlink()
        self.marker.symlink_to(outside)
        with self.assertRaises(StoragePreflightError):
            self.check()
        self.marker.unlink()
        os.mkfifo(self.marker)
        with self.assertRaises(StoragePreflightError):
            self.check()
        self.assertEqual(outside.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.marker])

    def test_unsafe_paths_marker_permissions_and_identity(self) -> None:
        """Reject ambiguous path syntax, invalid UUID and writable marker/root."""
        for root in ("/", "relative", str(self.root) + "/../storage", str(self.root) + "/"):
            with self.subTest(root=root), self.assertRaises(StoragePreflightError):
                self.check(root)
        for storage_id in ("invalid", STORAGE.upper(), "00000000-0000-0000-0000-000000000000"):
            with self.subTest(storage_id=storage_id), self.assertRaises(StoragePreflightError):
                self.check(storage_id=storage_id)
        self.marker.chmod(0o660)
        with self.assertRaises(StoragePreflightError):
            self.check()
        self.marker.chmod(0o640)
        self.root.chmod(0o777)
        with self.assertRaises(StoragePreflightError):
            self.check()
        self.assertEqual(list(self.root.iterdir()), [self.marker])

    def test_probe_failures_clean_up_and_redact(self) -> None:
        """Inject actual adapter failure points without relying on runner UID."""
        for operation in ("mkdir", "rename", "fsync"):
            with self.subTest(operation=operation), patch(
                "noctis_lorica.storage_preflight.os." + operation,
                side_effect=PermissionError("secret-sentinel"),
            ):
                with self.assertRaises(StoragePreflightError) as caught:
                    self.check()
                self.assertNotIn("secret-sentinel", str(caught.exception))
                self.assertNotIn(str(self.root), str(caught.exception))
                self.assertEqual(list(self.root.iterdir()), [self.marker])

    def test_changed_marker_after_probe_fails(self) -> None:
        """Detect identity change during the local observation."""
        from noctis_lorica import storage_preflight

        actual_probe = storage_preflight._probe

        def change_marker(directory: int, device: int) -> None:
            """Perform the real probe, then simulate an operator marker change."""
            actual_probe(directory, device)
            self.marker.write_bytes(storage_marker(DEPLOYMENT, OTHER))

        with patch.object(storage_preflight, "_probe", side_effect=change_marker):
            with self.assertRaisesRegex(StoragePreflightError, "identity mismatch"):
                self.check()
        self.assertEqual(list(self.root.iterdir()), [self.marker])
