"""Exercise actual exact-object Git retrieval with an isolated local fixture."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import GitCheckoutError, GitWorkspace


class GitCheckoutTests(unittest.TestCase):
    """Run real Git commands without contacting any forge."""

    def setUp(self) -> None:
        """Create two commits and a private caller-allocated source directory."""
        self.assertIsNotNone(shutil.which("git", path=os.defpath), "Git is required by checkout tests")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.remote = self.root / "remote"
        self.fixture_git("init", "--quiet", "--template=", str(self.remote), cwd=self.root)
        (self.remote / "file").write_text("first\n", encoding="utf-8")
        self.fixture_git("add", "file")
        self.fixture_git("commit", "--quiet", "-m", "first")
        self.oid = self.fixture_git("rev-parse", "HEAD").strip().decode("ascii")
        (self.remote / "file").write_text("second\n", encoding="utf-8")
        self.fixture_git("add", "file")
        self.fixture_git("commit", "--quiet", "-m", "second")
        self.attempt = self.root / "attempt"
        self.attempt.mkdir(mode=0o700)
        self.source = self.attempt / "source"
        self.source.mkdir(mode=0o700)
        self.git = GitWorkspace(self.source, path=os.defpath, timeout_seconds=10)
        self.revision = {"algorithm": "sha1", "oid": self.oid}
        self.token = "synthetic-only-credential"

    def fixture_git(self, *args, cwd=None):
        """Use only synthetic local Git data to prepare the fixture."""
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgSign=false", *args],
            cwd=self.remote if cwd is None else cwd, stderr=subprocess.DEVNULL,
            env={"PATH": os.defpath, "HOME": str(self.root), "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C"},
        )

    def local_fetch(self, url, oid, *, header):
        """Replace only the network edge with an explicitly local test transport."""
        self.assertEqual(url, "https://forge.example.invalid/org/repo.git")
        self.assertTrue(header.startswith("Authorization: Basic "))
        self.git._run(self.git._arguments() + [
            "-c", "protocol.file.allow=always", "fetch", "--quiet", "--depth=1",
            "--no-tags", "--no-recurse-submodules", "--no-auto-maintenance",
            "--", self.remote.as_uri(), oid,
        ])

    def retrieve(self, revision=None):
        """Run the actual shared Git boundary except the remote transport edge."""
        with patch.object(self.git, "_fetch", side_effect=self.local_fetch):
            self.git.retrieve("https://forge.example.invalid/org/repo.git",
                              self.revision if revision is None else revision,
                              login="Fixture", credential=self.token)

    def test_exact_earlier_commit_and_metadata_cleanup(self) -> None:
        """An advancing branch must not replace the recorded commit."""
        with patch.dict(os.environ, {"GIT_CONFIG_COUNT": "1", "GIT_DIR": "/invalid",
                                     "NOCTIS_CREDENTIAL": "ambient", "GIT_SSL_NO_VERIFY": "1"}):
            self.retrieve()
            self.git.verify(self.revision)
        self.assertEqual((self.source / "file").read_text(encoding="utf-8"), "first\n")
        self.assertNotIn(self.token, (self.git.metadata / "config").read_text())
        self.git.discard_metadata()
        self.assertEqual(list(self.attempt.iterdir()), [self.source])
        self.assertFalse((self.source / ".git").exists())

    def test_missing_object_and_invalid_url(self) -> None:
        """An invalid URL is rejected before retrieval; missing object fails."""
        with patch.object(self.git, "_fetch") as fetch:
            with self.assertRaises(ApplicationError):
                self.git.retrieve("file:///outside", self.revision, login="Fixture", credential=self.token)
            fetch.assert_not_called()
        with self.assertRaises(GitCheckoutError):
            self.retrieve({"algorithm": "sha1", "oid": "f" * 40})

    def test_mismatch_dirty_tree_and_links(self) -> None:
        """Independent local verification refuses mismatched or modified content."""
        self.retrieve()
        with self.assertRaises(GitCheckoutError):
            self.git.verify({"algorithm": "sha1", "oid": "f" * 40})
        (self.source / "file").write_text("changed", encoding="utf-8")
        with self.assertRaises(GitCheckoutError):
            self.git.verify(self.revision)
        (self.source / "file").write_text("first\n", encoding="utf-8")
        (self.source / "link").symlink_to("/etc/passwd")
        with self.assertRaises(GitCheckoutError):
            self.git.verify(self.revision)

    def test_fetch_credential_only_in_explicit_environment(self) -> None:
        """Fetch uses neither credential-bearing argv nor inherited Git settings."""
        with patch.object(self.git, "_run") as run:
            self.git._fetch("https://forge.example.invalid/org/repo.git", self.oid,
                            header="Authorization: Basic synthetic")
        args = run.call_args.args[0]
        self.assertNotIn("synthetic", " ".join(args))
        self.assertEqual(run.call_args.kwargs["header"][0], "https://forge.example.invalid/org/repo.git")
        env = self.git._environment(header=run.call_args.kwargs["header"])
        self.assertNotIn("NOCTIS_CREDENTIAL", env)
        self.assertNotIn("GIT_SSL_NO_VERIFY", env)
        self.assertIn("Authorization: Basic synthetic", env.values())
