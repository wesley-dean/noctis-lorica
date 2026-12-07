"""Exercise actual consume CLI with protected local evidence and fake native HTTPS."""

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from noctis_lorica import cli
from noctis_lorica.checkpoint import abandoned_event
from noctis_lorica.run_header import _canonical, _hash
from test_checkpoint import finish, start
from test_defectdojo_test import _TIME
from test_defectdojo_client import _PREFIX, _TOKEN

import test_consumer_runtime


class ConsumeCliTests(unittest.TestCase):
    """Test the actual parser, runtime composition, and safe result boundary."""

    def setUp(self):
        """Build real protected original evidence and independent issuer fixtures."""
        self.fixture = test_consumer_runtime.ConsumerRuntimeTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.e, self.f = self.fixture.e, self.fixture.f
        self.config = self.e.root / "deployment.json"
        self.e.write(self.config, self.f.settings)
        self.plan_path = self.e.root / "plan.json"

    def arguments(self):
        """Pin the independent exact plan and authority selections."""
        plan, _, _, authority = self.e.build()
        self.plan_path.write_bytes(plan.record)
        self.plan_path.chmod(0o600)
        scope = self.e.scope
        return ["consume", "--config", str(self.config),
                "--deployment-id", scope.deployment_id, "--storage-id", scope.storage_id,
                "--registry-id", scope.registry_id, "--run-id", scope.run_id,
                "--header-sha256", scope.header_sha256, "--consumer", scope.consumer_instance_id,
                "--plan", str(self.plan_path), "--plan-sha256", plan.sha256,
                "--authority", str(self.e.authority_path), "--authority-sha256", _hash(_canonical(authority)),
                "--evidence-directory", str(self.e.directory)]

    @staticmethod
    def replace_option(argv, name, value):
        """Change one explicit independently selected argument."""
        changed = list(argv)
        changed[changed.index(name) + 1] = value
        return changed

    def invoke(self, argv):
        """Invoke actual CLI without a source workspace or ambient credentials."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch.dict(os.environ, {"NOCTIS_SECRET_DD": _TOKEN}, clear=True),
              patch("noctis_lorica.consumer_cli._now", return_value=self.e.now),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                status = cli.main(argv)
            except SystemExit as error:
                status = error.code
        return status, stdout.getvalue(), stderr.getvalue()

    def test_direct_delivery_without_source_workspace_and_confirmed_skip(self):
        """Execute actual original native delivery and skip confirmed work on next selection."""
        argv = self.arguments()
        status, output, diagnostic = self.invoke(argv + ["--project", self.fixture.work.unit.key.project_id])
        self.assertEqual((status, diagnostic), (0, ""))
        document = json.loads(output)
        self.assertEqual(document["schema_version"], 1)
        self.assertEqual(document["phase"], "consume")
        self.assertEqual(document["run_id"], self.e.scope.run_id)
        self.assertEqual(document["consumer_instance_id"], "dd")
        self.assertEqual(document["header_sha256"], self.e.scope.header_sha256)
        self.assertEqual(document["status"], "success")
        self.assertFalse(document["stopped"])
        checkpoint = self.f.store.load(self.fixture.work.unit.key)
        self.assertEqual(document["streams"][0]["checkpoint_sha256"], checkpoint.sha256)
        self.assertEqual(document["streams"][0]["checkpoint_state"], "success")
        self.assertEqual(document["streams"][0]["status"], "complete")
        self.assertEqual(self.f.initial.posts, 1)
        self.assertNotIn(_TOKEN, output)
        self.assertNotIn("bindings", output)
        self.assertNotIn("deduplication_complete", output)
        requests = self.f.f.connection.request.call_args_list
        self.assertTrue(requests)
        self.assertTrue(all(call.args[1].startswith(_PREFIX) for call in requests))
        self.e.value["streams"][0].update(checkpoint_sha256=checkpoint.sha256, native_test_id=30)
        self.f.f.connection.request.reset_mock()
        status, text, diagnostic = self.invoke(self.arguments() + ["--format", "text"])
        self.assertEqual((status, diagnostic), (0, ""))
        self.assertIn(checkpoint.sha256, text)
        self.assertIn(self.e.scope.header_sha256, text)
        self.f.f.connection.request.assert_not_called()

    def test_unknown_consumer_invalid_project_and_missing_required_run(self):
        """Reject conflicting independent selectors and missing syntax before any remote access."""
        argv = self.arguments()
        for changed, expected in (
            (self.replace_option(argv, "--consumer", "unrelated"), 3),
            (argv + ["--project", "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"], 3),
            (argv + ["--project", "synthetic-secret"], 3),
            (self.replace_option(argv, "--run-id", "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"), 3),
            (argv[:argv.index("--run-id")] + argv[argv.index("--run-id") + 2:], 2),
            (argv + ["--implementation", "synthetic-consumer=github"], 3),
            (argv + ["--credential", "synthetic-secret"], 2),
        ):
            with self.subTest(expected=expected, changed=changed[-2:]):
                status, output, diagnostic = self.invoke(changed)
                self.assertEqual((status, output), (expected, ""))
                self.assertNotIn("synthetic-secret", diagnostic)
                self.assertNotIn("Traceback", diagnostic)
        self.f.f.connection.request.assert_not_called()

    def test_original_run_missing_and_authority_revoked(self):
        """A missing original run or revoked authority never triggers source work."""
        argv = self.arguments()
        header = self.f.identity.root / "runs" / self.e.scope.run_id / "header.json"
        raw = header.read_bytes()
        header.unlink()
        status, output, diagnostic = self.invoke(argv)
        self.assertEqual((status, output), (1, ""))
        self.assertIn("execution failed", diagnostic)
        header.write_bytes(raw)
        header.chmod(0o600)
        self.e.authority_path.unlink()
        status, output, diagnostic = self.invoke(argv)
        self.assertEqual((status, output), (1, ""))
        self.assertIn("execution failed", diagnostic)
        self.f.f.connection.request.assert_not_called()

    def test_reconciled_failure_retry_and_incomplete_report(self):
        """Retry exact reconciled failure; an unresolved effect yields structured failure."""
        work = self.fixture.work
        pending = self.f.store.load(work.unit.key)
        running = self.f.store.update(pending.key, expected_sha256=pending.sha256,
            event=start(pending, generation=work.unit.artifact.event(),
                        bindings={"project": "42", "context": "7", "stream": None}))
        uncertain = self.f.store.update(running.key, expected_sha256=running.sha256,
                                        event=abandoned_event(running, _TIME))
        self.e.value["streams"][0]["checkpoint_sha256"] = uncertain.sha256
        status, output, diagnostic = self.invoke(self.arguments())
        self.assertEqual(status, 1)
        self.assertIn("consumer work incomplete", diagnostic)
        document = json.loads(output)
        self.assertEqual(document["status"], "failure")
        self.assertTrue(document["stopped"])
        self.assertEqual(document["streams"][0]["reason"], "reconciliation_required")
        self.assertEqual(document["streams"][0]["checkpoint_sha256"], uncertain.sha256)
        self.f.f.connection.request.assert_not_called()
        failed = self.f.store.update(uncertain.key, expected_sha256=uncertain.sha256,
                                     event=finish(uncertain, "failed", "reconciled_no_effect"))
        self.e.value["streams"][0]["checkpoint_sha256"] = failed.sha256
        status, output, diagnostic = self.invoke(self.arguments())
        self.assertEqual((status, diagnostic), (0, ""))
        self.assertEqual(json.loads(output)["streams"][0]["checkpoint_state"], "success")
        final = self.f.store.load(work.unit.key)
        prior = failed.document()["history"]
        self.assertEqual(final.document()["history"][:len(prior)], prior)
        self.assertEqual(final.current["generation"], work.unit.artifact.event())
        self.assertEqual(self.f.initial.posts, 1)

    def test_partial_delivery_retains_independent_success_and_nonzero_status(self):
        """A blocked required stream does not erase confirmed independent delivery."""
        key, pending, _ = self.fixture.prepare_contained_distinct_project()
        status, stdout, stderr = self.invoke(self.arguments())
        self.assertEqual(status, 1)
        self.assertIn("consumer work incomplete", stderr)
        result = json.loads(stdout)
        self.assertEqual(result["status"], "failure")
        self.assertFalse(result["stopped"])
        self.assertEqual([row["status"] for row in result["streams"]], ["blocked", "complete"])
        self.assertEqual(self.f.store.load(key), pending)
        self.assertEqual(self.f.initial.posts, 1)
        self.assertNotIn(_TOKEN, stdout + stderr)

    def test_help_and_no_implicit_command(self):
        """Help succeeds without configuration and no unavailable phase is dispatched."""
        status, output, diagnostic = self.invoke(["consume", "--help"])
        self.assertEqual((status, diagnostic), (0, ""))
        self.assertIn("--run-id", output)
        self.assertIn("--plan-sha256", output)
        self.assertIn("--consumer", output)
        self.f.f.connection.request.assert_not_called()
