"""Exercise descriptor-owned locks with independent spawned Linux processes."""

import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path

from noctis_lorica.coordination import (
    CoordinationError, CoordinationTimeout, FilesystemCoordinator, LockKey,
)
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_PROJECT = "11111111-1111-4111-8111-111111111111"
_REGISTRY = LockKey("registry")
_RUN = LockKey("run-allocation")
_STREAM = LockKey("destination-stream", ("dd", _PROJECT, "scanner", "analyzer"))


def hold_lock(root, key, ready, release):
    """Acquire independently, notify the parent, and await bounded release."""
    identity = preflight_storage(root, deployment_id="deployment", storage_id=_STORAGE)
    with FilesystemCoordinator(identity).acquire(key, timeout_seconds=2):
        ready.send(True)
        if not release.poll(15):
            raise RuntimeError("fixture release not signaled")
        release.recv()
    ready.close()
    release.close()


class CoordinationTests(unittest.TestCase):
    """Verify local ownership, contention, failure and process-death recovery."""

    def setUp(self):
        """Provision an isolated root and protected lock directory."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        self.locks = self.root / "locks"
        self.locks.mkdir(mode=0o770)
        self.identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        self.coordinator = FilesystemCoordinator(self.identity)

    def owner(self, key):
        """Start a separately opened lock owner with bounded cleanup."""
        context = multiprocessing.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        release_receiver, release = context.Pipe(duplex=False)
        process = context.Process(target=hold_lock, args=(self.root, key, sender, release_receiver))
        process.start()
        sender.close()
        release_receiver.close()

        def cleanup():
            """Reap the child even if assertions fail."""
            if process.is_alive():
                try:
                    release.send(True)
                except (BrokenPipeError, OSError):
                    pass
            process.join(3)
            if process.is_alive():
                process.kill()
                process.join(3)
            receiver.close()
            release.close()
            process.close()

        self.addCleanup(cleanup)
        self.assertTrue(receiver.poll(5), "owner did not report acquisition")
        self.assertTrue(receiver.recv())
        return process, release

    def test_contention_timeout_and_release(self):
        """Independent processes contend; another key remains available."""
        process, release = self.owner(_REGISTRY)
        path = self.locks / _REGISTRY.filename
        inode = path.stat().st_ino
        for budget in (0, 0.1):
            with self.assertRaises(CoordinationTimeout):
                with self.coordinator.acquire(_REGISTRY, timeout_seconds=budget):
                    self.fail("concurrent writer admitted")
        with self.coordinator.acquire(_RUN, timeout_seconds=0):
            pass
        release.send(True)
        process.join(5)
        self.assertEqual(process.exitcode, 0)
        with self.coordinator.acquire(_REGISTRY, timeout_seconds=1):
            self.assertEqual(path.stat().st_ino, inode)
        self.assertEqual(path.stat().st_ino, inode)

    def test_crash_recovery(self):
        """Kernel releases a killed independent owner without unlinking its file."""
        process, _ = self.owner(_STREAM)
        path = self.locks / _STREAM.filename
        inode = path.stat().st_ino
        process.kill()
        process.join(5)
        self.assertLess(process.exitcode, 0)
        with self.coordinator.acquire(_STREAM, timeout_seconds=1):
            self.assertEqual(path.stat().st_ino, inode)
        self.assertTrue(path.exists())

    def test_body_failure_and_nested_contention(self):
        """Do not swallow body failures or admit a nested same-key writer."""
        with self.assertRaisesRegex(OSError, "body sentinel"):
            with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
                with self.assertRaises(CoordinationTimeout):
                    with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
                        self.fail("nested writer admitted")
                raise OSError("body sentinel")
        with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
            pass

    def test_unsafe_or_changed_file(self):
        """Reject unsafe lock entries and detect unexpected replacement on exit."""
        path = self.locks / _REGISTRY.filename
        path.symlink_to(self.root / ".noctis-storage-identity")
        with self.assertRaises(CoordinationError):
            with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
                self.fail("symlink accepted")
        path.unlink()
        with self.assertRaises(CoordinationError):
            with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
                path.rename(path.with_suffix(".old"))
                path.touch(mode=0o600)
        self.assertTrue(path.with_suffix(".old").exists())

    def test_invalid_inputs_and_missing_directory(self):
        """Fail closed for unsupported keys, time budgets and lost storage."""
        for scope, components in (("registry", ("x",)), ("unknown", ()),
                                  ("destination-stream", ("dd", "bad", "scanner", "analyzer"))):
            with self.assertRaises(CoordinationError):
                LockKey(scope, components)
        for budget in (True, -1, float("nan"), float("inf"), 86401):
            with self.assertRaises(CoordinationError):
                with self.coordinator.acquire(_REGISTRY, timeout_seconds=budget):
                    self.fail("invalid timeout accepted")
        self.locks.rmdir()
        with self.assertRaises(CoordinationError):
            with self.coordinator.acquire(_REGISTRY, timeout_seconds=0):
                self.fail("missing directory accepted")
        self.assertFalse(self.locks.exists())

    def test_scope_keys(self):
        """Structured stream identities are stable and distinct from other scopes."""
        other = LockKey("destination-stream", ("dd", _PROJECT, "scanner", "other"))
        self.assertEqual(len({_REGISTRY.filename, _RUN.filename, _STREAM.filename, other.filename}), 4)
        self.assertEqual(_STREAM.filename, LockKey(_STREAM.scope, _STREAM.components).filename)
        self.assertRegex(_STREAM.filename, r"^[a-f0-9]{64}\.lock$")


if __name__ == "__main__":
    unittest.main()
