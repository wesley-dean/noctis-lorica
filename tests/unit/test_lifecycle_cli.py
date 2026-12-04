"""Exercise local lifecycle administration with protected registry fixtures."""

import argparse
import io
import json
import os
import stat
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from noctis_lorica.coordination import CoordinationTimeout, FilesystemCoordinator, LockKey
from noctis_lorica.disclosure_guard import CredentialDisclosureError
from noctis_lorica.lifecycle_cli import LifecycleAdministrationError, add_lifecycle_actions
from noctis_lorica.registry_cli import AmbiguousProjectError, _observe_storage, inspect_projects
from noctis_lorica.registry_mutation import RegistryMutationError
from test_registry_cli import RegistryFixture, _FIRST, _SECOND


class LifecycleCommandTests(RegistryFixture):
    """Verify parsed administration, real local policy and durable audit display."""

    def setUp(self):
        """Provide an active project and an existing coordination directory."""
        super().setUp()
        self.path = self.write_record(_FIRST, "example", historical_names=["former"])
        (self.root / "locks").mkdir(mode=0o770)
        self.parser = argparse.ArgumentParser()
        add_lifecycle_actions(self.parser.add_subparsers(dest="projects_action", required=True))

    def invoke(self, *args):
        """Parse the real lifecycle options and dispatch through the registry CLI."""
        arguments = self.parser.parse_args([*args, "--reason", "maintenance", *self.options])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(inspect_projects(arguments), 0)
        return output.getvalue()

    def view(self):
        """Render the current record through the existing read-only show command."""
        arguments = argparse.Namespace(projects_action="show", selector=_FIRST, format="json",
                                       storage_root=str(self.root), deployment_id="deployment",
                                       storage_id=self.options[5], registry_id=self.options[7])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(inspect_projects(arguments), 0)
        return json.loads(output.getvalue())["project"]

    def test_lifecycle_and_audit(self):
        """Archive, restore and confirmed delete preserve the project and history."""
        self.assertEqual(self.view()["lifecycle_history"], [])
        self.invoke("archive", "org/repo")
        self.assertEqual(self.view()["lifecycle"], "archived")
        self.invoke("restore", "example")
        self.invoke("delete", _FIRST, "--confirm-delete", _FIRST)
        view = self.view()
        self.assertEqual(view["lifecycle"], "deleted")
        self.assertEqual(view["historical_names"], ["former"])
        self.assertEqual([event["action"] for event in view["lifecycle_history"]],
                         ["archive", "restore", "delete"])
        self.assertTrue(all(event["actor"] == f"posix-uid:{os.geteuid()}"
                            and event["reason"] == "maintenance" for event in view["lifecycle_history"]))
        self.assertTrue(self.path.is_file())
        before = self.path.read_bytes()
        with self.assertRaises(RegistryMutationError):
            self.invoke("restore", _FIRST)
        self.invoke("delete", _FIRST, "--confirm-delete", _FIRST)
        self.assertEqual(self.path.read_bytes(), before)

    def test_confirmation_and_ambiguity(self):
        """Absent or wrong confirmation and ambiguous selectors cannot mutate."""
        before = self.path.read_bytes()
        for extra in ((), ("--confirm-delete", _SECOND)):
            with self.assertRaises(LifecycleAdministrationError):
                self.invoke("delete", _FIRST, *extra)
        second = self.write_record(_SECOND, "Example")
        other = second.read_bytes()
        with self.assertRaises(AmbiguousProjectError):
            self.invoke("archive", "example")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(second.read_bytes(), other)

    def test_authority_and_record_mode(self):
        """Deny untrusted UIDs or group-writable markers and preserve record mode."""
        before = self.path.read_bytes()
        with patch("noctis_lorica.lifecycle_cli.os.getuid", return_value=os.geteuid() + 1):
            with self.assertRaises(LifecycleAdministrationError):
                self.invoke("archive", _FIRST)
        marker = self.projects.parent / "identity"
        marker.chmod(0o660)
        with self.assertRaises(LifecycleAdministrationError):
            self.invoke("archive", _FIRST)
        marker.chmod(0o600)
        self.path.chmod(0o640)
        with self.assertRaises(RegistryMutationError):
            self.invoke("archive", _FIRST)
        self.assertEqual(self.path.read_bytes(), before)
        self.invoke("archive", _FIRST, "--record-mode", "0640")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_lock_failure_and_disclosure(self):
        """Lock contention and credential-shaped reasons fail without publication."""
        arguments = self.parser.parse_args(["archive", _FIRST, "--reason", "maintenance", *self.options])
        identity = _observe_storage(arguments)
        before = self.path.read_bytes()
        with FilesystemCoordinator(identity).acquire(LockKey("registry"), timeout_seconds=0):
            with self.assertRaises(CoordinationTimeout):
                self.invoke("archive", _FIRST, "--lock-timeout", "0")
        arguments.reason = "Authorization: synthetic-secret"
        with self.assertRaises(CredentialDisclosureError):
            inspect_projects(arguments)
        self.assertEqual(self.path.read_bytes(), before)


class LifecyclePublicCLITests(RegistryFixture):
    """Verify the installed CLI dispatch and fixed diagnostics in full-suite CI."""

    def test_public_dispatch_and_errors(self):
        """Report success and nonzero failures without echoing untrusted input."""
        from noctis_lorica.cli import main

        path = self.write_record(_FIRST, "example")
        (self.root / "locks").mkdir(mode=0o770)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["projects", "archive", _FIRST, "--reason", "maintenance", *self.options]), 0)
            self.assertEqual(main(["projects", "delete", _FIRST, "--reason", "synthetic-secret", *self.options]), 1)
            self.assertEqual(main(["projects", "show", _FIRST, *self.options]), 0)
        self.assertNotIn("synthetic-secret", err.getvalue())
        self.assertIn("lifecycle_history", out.getvalue())
        self.assertEqual(json.loads(path.read_bytes())["lifecycle"], "archived")


if __name__ == "__main__":
    unittest.main()
