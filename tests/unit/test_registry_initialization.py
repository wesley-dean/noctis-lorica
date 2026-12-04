"""Exercise explicit registry initialization on isolated local filesystems."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from noctis_lorica.registry_initialization import (
    IndeterminateInitializationError, RegistryInitializationError, initialize_registry,
)
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker


_STORAGE = "183dddc9-1db7-4d9a-a8b5-bda212dbad90"
_REGISTRY = "3817481a-7c24-459b-b7e3-a04c42bf879d"
_OTHER = "08de5cb8-e484-4b18-90ca-7b1db336b50b"


class RegistryInitializationTests(unittest.TestCase):
    """Verify local creation, rejection and interrupted creation boundaries."""

    def setUp(self):
        """Provision an independent marker and the operator-owned lock directory."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("example", _STORAGE))
        (self.root / "locks").mkdir()
        self.identity = preflight_storage(self.root, deployment_id="example", storage_id=_STORAGE)

    def initialize(self, registry_id=_REGISTRY, authorize=None):
        """Invoke first-use creation with a synthetic exact-target authority."""
        initialize_registry(
            self.identity, registry_id,
            authorize_empty=authorize if authorize is not None else lambda identity, target: (
                identity == self.identity and target == _REGISTRY
            ),
        )

    def test_create_and_repeated_request(self):
        """Create a readable empty registry without replacing its identity."""
        for area in ("config", "reports", "runs"):
            (self.root / area).mkdir()
        self.initialize()
        marker = self.root / "registry" / "identity"
        original = marker.stat()
        self.assertEqual(marker.read_bytes(), registry_marker(self.identity, _REGISTRY))
        self.assertEqual(JsonRegistryReader(self.identity, registry_id=_REGISTRY).read().records, ())
        for target in (_REGISTRY, _OTHER):
            with self.assertRaises(RegistryInitializationError):
                self.initialize(target)
        self.assertEqual(marker.stat().st_ino, original.st_ino)
        self.assertEqual(marker.read_bytes(), registry_marker(self.identity, _REGISTRY))

    def test_denied_authority_and_wrong_marker(self):
        """Reject denial, nonboolean authority and changed storage before creation."""
        for result in (False, 1, None):
            with self.assertRaises(RegistryInitializationError):
                self.initialize(authorize=lambda identity, target: result)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("example", _OTHER))
        with self.assertRaises(RegistryInitializationError):
            self.initialize()
        self.assertFalse((self.root / "registry").exists())

    def test_prior_use_and_unknown_entries(self):
        """Reject prior reports, settings, checkpoints and unrecognized root state."""
        for area in ("config", "reports", "runs"):
            directory = self.root / area
            directory.mkdir()
            evidence = directory / "prior"
            evidence.write_text("preserve", encoding="utf-8")
            with self.assertRaises(RegistryInitializationError):
                self.initialize()
            self.assertEqual(evidence.read_text(encoding="utf-8"), "preserve")
            evidence.unlink()
            directory.rmdir()
        unknown = self.root / ".noctis-probe-abandoned"
        unknown.mkdir()
        with self.assertRaises(RegistryInitializationError):
            self.initialize()
        self.assertFalse((self.root / "registry").exists())

    def test_symlink_and_existing_partial_registry(self):
        """Reject unsafe reserved directories and an existing partial registry."""
        (self.root / "reports").symlink_to(self.root / "locks", target_is_directory=True)
        with self.assertRaises(RegistryInitializationError):
            self.initialize()
        (self.root / "reports").unlink()
        (self.root / "registry").mkdir()
        with self.assertRaises(RegistryInitializationError):
            self.initialize()
        self.assertEqual(list((self.root / "registry").iterdir()), [])

    def test_interrupted_creation_is_not_retried(self):
        """Inject failure after root creation and require operator reconciliation."""
        original = os.mkdir

        def fail_projects(path, *args, **kwargs):
            """Fail the second directory creation without touching existing data."""
            if path == "projects":
                raise OSError("synthetic interruption")
            return original(path, *args, **kwargs)

        with patch("noctis_lorica.registry_initialization.os.mkdir", side_effect=fail_projects):
            with self.assertRaises(IndeterminateInitializationError):
                self.initialize()
        self.assertTrue((self.root / "registry").is_dir())
        self.assertFalse((self.root / "registry" / "identity").exists())
        with self.assertRaises(RegistryInitializationError):
            self.initialize()

    def test_concurrent_initializers(self):
        """Serialize cooperating initializers on separate lock descriptors."""
        barrier = Barrier(2)

        def attempt():
            """Return whether this competing invocation created the registry."""
            barrier.wait(timeout=5)
            try:
                self.initialize()
                return True
            except RegistryInitializationError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(attempt) for _ in range(2)]
            self.assertEqual(sorted(future.result(timeout=40) for future in futures), [False, True])
        self.assertEqual(JsonRegistryReader(self.identity, registry_id=_REGISTRY).read().records, ())
