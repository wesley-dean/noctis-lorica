"""Exercise exact revision scan composition with synthetic plugin boundaries."""

import hashlib
import json
import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import (
    resolve_megalinter_settings, validate_megalinter_settings,
)
from noctis_lorica.adapters.megalinter_identity import ScannerIdentity
from noctis_lorica.checkout import CheckoutError
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.exact_scan import ExactScanError, scan_exact_revision
from noctis_lorica.plugin_identity import RunPluginIdentity
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.registry_mutation import LifecycleCommand
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.scan_workers import ScanJob, allocate_workspace
import test_checkout


class ExactScanTests(unittest.TestCase):
    """Compose the real current guard and checkout with bounded fake processes."""

    def setUp(self):
        """Create private local workspace, current registry, and pinned fake scanner."""
        self.f = test_checkout.CheckoutTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.settings = self.f.fixture.settings
        root = self.f.scratch.parent
        storage = root / "storage"
        storage.mkdir(mode=0o700)
        self.settings["storage"].update(root=str(storage), workspace_root=str(self.f.scratch))
        yaml = root / "central.yml"
        yaml.write_bytes(b"fixture: true\n")
        yaml.chmod(0o600)
        self.settings["instances"][1]["configuration"] = {
            "image": "example/scanner", "tag": "reviewed-tag", "config_path": str(yaml)}
        self.selected = resolve_megalinter_settings(self.effective(self.f.fixture.original),
            instance_id="scanner", plugin_id="synthetic-scanner")
        self.identity = ScannerIdentity(self.selected, "sha256:" + "a" * 64,
            "sha256:" + "b" * 64, "declared-only", hashlib.sha256(yaml.read_bytes()).hexdigest())
        self.scan_work = replace(self.f.fixture.work(), request_id="scan-1")
        self.authorize_scan = Mock(return_value=True)
        self.registry = self.f.registry

        def select(instance, **kwargs):
            """Return distinct synthetic pinned installations by exact instance."""
            result = Mock()
            plugin = "synthetic" if instance == "forge-one" else "synthetic-scanner"
            result.binding.plugin_id = result.registration.manifest.plugin_id = plugin
            result.registration.manifest.contract_version = 1
            return result

        self.registry.select.side_effect = select
        self.checkout_invoke = self.enterContext(patch("noctis_lorica.checkout.invoke_plugin",
            return_value={"outcome": "success"}))
        self.git = self.enterContext(patch("noctis_lorica.checkout.GitWorkspace"))
        self.enterContext(patch.object(RunPluginIdentity, "verify"))
        self.enterContext(patch("noctis_lorica.exact_scan.DockerImageInspector"))
        self.verify_identity = self.enterContext(patch("noctis_lorica.exact_scan.verify_scanner_identity"))
        self.prepare = self.enterContext(patch("noctis_lorica.exact_scan.prepare_scan"))
        self.scan_invoke = self.enterContext(patch("noctis_lorica.exact_scan.invoke_reference_scan",
                                                  side_effect=self.response))

    def effective(self, record):
        """Resolve explicit current project settings under the actual layering rules."""
        project = {"schema_version": 1, "deployment_id": "deployment",
                   "project_id": record.project_id, "overrides": {}}
        return resolve_configuration(self.settings, project=project, expected_project_id=record.project_id)

    @staticmethod
    def validate(plugin, kind, value):
        """Validate the only nonempty synthetic integration settings."""
        if kind == "scanner":
            validate_megalinter_settings(value)

    @staticmethod
    def response(registry, context, request, **kwargs):
        """Return a correlated complete observation with positive findings."""
        params = request["parameters"]
        return {**{key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")},
                "outcome": "success", "errors": [], "result": {
                    **{key: params[key] for key in ("project_id", "generation_id", "revision",
                                                    "output_root", "configuration_digest")},
                    "tool": {"name": "MegaLinter", "version": "observed",
                             "image_digest": "a" * 64},
                    "execution": "completed",
                    "analyzers": [{"analyzer_id": "SEMGREP", "status": "complete", "reason": None,
                                   "findings_count": 7, "sarif_supported": True}],
                    "artifacts": [{"path": "megalinter-reports/sarif/individual.sarif",
                                   "role": "individual_sarif", "analyzer_id": "SEMGREP"}],
                }}

    def attempt(self, **overrides):
        """Allocate one independent generation and workspace, then invoke the use case."""
        generation = new_generation_identity("deployment", str(uuid4()), self.scan_work.project_id, "scanner")
        job = ScanJob(generation, self.selected)
        workspace = allocate_workspace(self.f.scratch)
        self.workspace = workspace
        options = {
            "scanner_identity": self.identity, "current_effective": self.effective,
            "current_observation": lambda record: (self.f.fixture.context, self.f.fixture.observation),
            "authorize_checkout": self.f.authorize, "authorize_scan": self.authorize_scan,
            "validate_plugin_settings": self.validate, "registry": self.registry,
            "run_identity": RunPluginIdentity("deployment", generation.run_id, ()),
            "provider": self.f.provider,
            "runtime": {"executable": "/usr/bin/docker", "socket": "/run/docker.sock",
                        "config_directory": "/etc/noctis/docker"},
            "expected_analyzers": ("SEMGREP",), "working_directory": self.f.control,
            "checkout_environment": {"PATH": os.defpath}, "scanner_environment": {"PATH": os.defpath},
        }
        options.update(overrides)
        return scan_exact_revision(self.f.fixture.writer, job, workspace, self.f.work, self.scan_work,
                                   self.f.source, self.f.access, **options)

    def test_unchanged_revision_two_runs(self):
        """Check out and scan an unchanged revision twice, with distinct workspaces."""
        first = self.attempt()
        second = self.attempt()
        self.assertEqual(self.checkout_invoke.call_count, 2)
        self.assertEqual(self.scan_invoke.call_count, 2)
        self.assertNotEqual(first.job.generation.run_id, second.job.generation.run_id)
        self.assertNotEqual(first.job.generation.generation_id, second.job.generation.generation_id)
        self.assertNotEqual(first.workspace, second.workspace)
        for result in (first, second):
            self.assertIs(result.eligibility.status, EligibilityStatus.ALLOWED)
            request, response = json.loads(result.request), json.loads(result.response)
            self.assertEqual(request["parameters"]["revision"], {"algorithm": "sha1", "oid": "a" * 40})
            self.assertEqual(request["parameters"]["source_workspace"], str(result.workspace.source))
            self.assertEqual(request["parameters"]["output_root"], str(result.workspace.output))
            self.assertEqual(response["outcome"], "success")
            self.assertEqual(response["result"]["analyzers"][0]["findings_count"], 7)
            self.assertTrue(result.workspace.directory.exists())
            self.assertIsNone(result.failure)
        for call in self.scan_invoke.call_args_list:
            self.assertNotIn("credential_id", call.kwargs)
            self.assertNotIn("grant", call.kwargs)
            self.assertNotIn("provider", call.kwargs)
        self.assertEqual(self.verify_identity.call_count, 2)
        self.assertEqual(self.git.return_value.verify.call_count, 2)
        self.assertEqual(self.git.return_value.discard_metadata.call_count, 2)

    def test_revoked_scan_after_checkout(self):
        """Reenter current eligibility for scanner launch, independently of checkout."""
        self.authorize_scan.return_value = False
        result = self.attempt()
        self.assertIs(result.eligibility.status, EligibilityStatus.DENIED)
        self.assertIsNone(result.request)
        self.checkout_invoke.assert_called_once()
        self.scan_invoke.assert_not_called()
        self.assertTrue(result.workspace.directory.exists())

    def test_archived_project_and_revoked_checkout(self):
        """Deny an inactive project or revoked selected account before invocation."""
        self.settings["instances"][0]["accounts"][0]["credential_id"] = "rotated"
        with self.assertRaises(CheckoutError):
            self.attempt()
        self.settings["instances"][0]["accounts"][0]["credential_id"] = "reference"
        with self.f.fixture.writer.transaction() as transaction:
            transaction.transition(self.f.fixture.original,
                LifecycleCommand("deployment", self.scan_work.project_id, "archive", "actor", "fixture"),
                authorize=lambda *args: True)
        with self.assertRaises(CheckoutError):
            self.attempt()
        self.checkout_invoke.assert_not_called()
        self.scan_invoke.assert_not_called()

    def test_unverified_checkout_and_unavailable_revision(self):
        """Reject mismatched or unavailable revision before scanner execution."""
        self.git.return_value.verify.side_effect = CheckoutError("private mismatch")
        with self.assertRaises(CheckoutError):
            self.attempt()
        self.assertTrue(self.workspace.directory.exists())
        self.scan_invoke.assert_not_called()
        for state in ("unresolved", "empty"):
            with self.subTest(state=state):
                self.f.source = replace(self.f.source, source_state=state,
                                        revision_algorithm=None, revision_oid=None)
                with self.assertRaises(ExactScanError):
                    self.attempt()
        self.checkout_invoke.assert_called_once()
        self.scan_invoke.assert_not_called()

    def test_timeout_retains_attempt_without_claiming_quiescence(self):
        """Retain the request and classified invocation failure for preservation."""
        self.scan_invoke.side_effect = InvocationTimeout("private timeout")
        result = self.attempt()
        self.assertIsInstance(result.failure, InvocationTimeout)
        self.assertIsNone(result.response)
        self.assertIsNotNone(result.request)
        self.assertTrue(result.workspace.directory.exists())
        self.assertNotIn("private timeout", repr(result))

    def test_current_scanner_policy_drift(self):
        """Reject changed effective scanner policy rather than reselecting silently."""
        self.settings["instances"][1]["configuration"]["tag"] = "different"
        result = self.attempt()
        self.assertIs(result.eligibility.status, EligibilityStatus.DENIED)
        self.scan_invoke.assert_not_called()

    def test_prelaunch_runtime_verification_failure(self):
        """A changed pinned identity never invokes the scanner or deletes evidence."""
        self.verify_identity.side_effect = ExactScanError("identity changed")
        with self.assertRaises(ExactScanError):
            self.attempt()
        self.scan_invoke.assert_not_called()
        self.assertTrue(self.workspace.directory.exists())
