"""Exercise explicit replay using original durable evidence and fictional native HTTPS."""

import copy
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica import cli
from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings, validate_defectdojo_settings
from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.consumer_authority import ConsumerScope
from noctis_lorica.phase_authority import _context
from noctis_lorica.replay_runtime import replay_selection_sha256
from noctis_lorica.run_header import _canonical, _hash, parse_run_header
from test_defectdojo_client import _TOKEN, response, settings
from test_defectdojo_initial import _page
from test_megalinter_coverage import _copy_reports
import test_consumer_authority
import test_consumer_evidence
import test_derived_run
import test_scan_runtime
import test_zero_touch_onboarding


class ReplayTests(unittest.TestCase):
    """Exercise the actual preparation, protected CLI and native delivery boundaries."""

    def setUp(self):
        """Use actual managed discovery and a synthetic scanner copying empirical bytes."""
        original_setup = test_zero_touch_onboarding.ZeroTouchOnboardingTests.setUp
        original_validator = test_zero_touch_onboarding.ZeroTouchOnboardingTests.validate_settings
        original_install = test_scan_runtime.ScanRuntimeTests.install

        def setup(fixture):
            """Configure the fictional native destination before the original run."""
            original_setup(fixture)
            next(row for row in fixture.settings["instances"] if row["id"] == "dd")["configuration"] = settings()

        def validate(plugin, kind, value):
            """Apply the real vendor schema to the fictional consumer."""
            if kind == "consumer":
                validate_defectdojo_settings(value)
            else:
                original_validator(plugin, kind, value)

        def install(fixture, **options):
            """Have the synthetic scanner return the selected empirical report tree."""
            original_install(fixture, **options)
            source = fixture.f.root / "empirical-replay" / "megalinter-reports"
            source.parent.mkdir(mode=0o700)
            _copy_reports("findings", source)
            coverage = classify_reports(source, ["REPOSITORY_TRIVY"])
            scanner = next(item.registration for item in fixture.f.registry.instances()
                           if item.binding.kind == "scanner")
            text = scanner.executable_path.read_text()
            first = text.index('reports = output / "megalinter-reports"')
            last = text.index('result = {key:', first)
            replacement = ("import shutil\n"
                           + "shutil.copytree(" + repr(str(source)) + ', output / "megalinter-reports")\n'
                           + "partial = False\nanalyzers = " + repr(list(coverage.analyzers))
                           + "\nartifacts = " + repr(list(coverage.artifacts)) + "\n")
            scanner.executable_path.write_text(
                (text[:first] + replacement + text[last:]).replace("observed-fixture", coverage.version))

        self.enterContext(patch.object(test_zero_touch_onboarding.ZeroTouchOnboardingTests, "setUp", setup))
        self.enterContext(patch.object(test_zero_touch_onboarding.ZeroTouchOnboardingTests,
                                       "validate_settings", staticmethod(validate)))
        self.enterContext(patch.object(test_scan_runtime.ScanRuntimeTests, "install", install))
        self.d = test_derived_run.DerivedRunTests()
        self.addCleanup(self.d.doCleanups)
        self.d.setUp()
        self.e = test_consumer_evidence.ConsumerEvidenceTests()
        self.e.fixture = test_consumer_authority.ConsumerAuthorityTests()
        self.e.identity = self.d.identity
        self.e.root = self.d.f.root / "replay-control"
        self.e.root.mkdir(mode=0o700)
        self.e.directory = self.e.root / "evidence"
        self.e.directory.mkdir(mode=0o700)
        self.e.authority_path = self.e.root / "authority.json"
        self.e.now = self.d.f.now
        self.e.current = self.d.f.current()
        self.d.directory = self.e.root
        self.config = self.e.root / "deployment.json"
        self.e.write(self.config, self.d.f.f.settings)
        self.plan_path = self.e.root / "plan.json"
        self.store = CheckpointStore(self.d.identity, validate_plugin_settings=self.d.validator)
        self.connection = Mock()
        self.enterContext(patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection",
                                return_value=self.connection))
        self.connection.getresponse.side_effect = self.reply
        self.posts = 0

    def prepare(self, *, bound=False):
        """Reserve an exact new header and independently pin a fictional current mapping."""
        candidate = self.d.candidate("replay")
        intent = candidate.document()["derived"]
        scope = ConsumerScope(candidate.deployment_id, candidate.storage_id, intent["registry_id"],
                              candidate.run_id, candidate.sha256, intent["target_instance_id"])
        self.e.scope = self.e.fixture.scope = scope
        source, = (row for row in self.d.inventory.document()["eligible"] if row["project_id"] == self.d.project)
        access = source["access"][0]
        installed = next(row for row in candidate.document()["plugins"]["snapshot"]["instances"]
                         if row["instance_id"] == "dd")
        proof = "c" * 64
        project = {
            "project_id": self.d.project,
            "source_context": asdict(_context(scope.deployment_id, access, access["request_id"])),
            "observation": source["observation"], "product_type_id": 2,
            "product_id": 42 if bound else None, "engagement_id": 7 if bound else None,
            "target_start": "2026-12-05", "target_end": "2027-01-05",
            "inventory": [{"scanner_instance_id": intent["scanner_instance_id"],
                           "analyzer_id": intent["analyzer_id"]}],
            "evidence": dict.fromkeys(("current_source", "native_parent_scope", "stream_inventory"), proof),
            "initialize": dict.fromkeys(("product", "engagement"), None if bound else proof),
        }
        stream = {
            "project_id": self.d.project, "scanner_instance_id": intent["scanner_instance_id"],
            "analyzer_id": intent["analyzer_id"], "required": True,
            "checkpoint_sha256": None, "test_type_id": 395, "native_test_id": 30 if bound else None,
            "artifact": dict(run_id=intent["source_run_id"], generation_id=intent["generation_id"],
                **{field: intent[field] for field in ("source_header_sha256", "source_checkpoint_sha256",
                    "manifest_sha256", "artifact_path", "artifact_sha256")}),
            "evidence": dict.fromkeys(("stream_authority", "freshness"), proof),
            "initialize": {"checkpoint": proof, "ordering": None if bound else proof},
        }
        self.e.value = {
            "schema_version": 1, "scope": asdict(scope),
            "consumer": {"plugin_id": installed["plugin_id"], "implementation": "defectdojo",
                         "observed_version": "3.5.400", "manifest_sha256": installed["manifest_sha256"],
                         "executable_sha256": installed["executable_sha256"], "credential_id": "consumer-reference",
                         "environment_name": "NOCTIS_SECRET_DD", "settings": parse_defectdojo_settings(settings())},
            "current_deployment_sha256": _hash(_canonical(self.e.current)),
            "evidence": dict.fromkeys(("operation_authority", "expected_coverage", "installation",
                "provider_qualification", "protection", "containment_policy"), proof),
            "projects": [project], "streams": [stream],
        }
        document = candidate.document()
        document["derived"]["selection_sha256"] = replay_selection_sha256(self.e.value)
        candidate = parse_run_header(_canonical(document), validate_plugin_settings=self.d.validator)
        self.e.scope = self.e.fixture.scope = ConsumerScope(scope.deployment_id, scope.storage_id, scope.registry_id,
                                      scope.run_id, candidate.sha256, scope.consumer_instance_id)
        self.e.value["scope"] = asdict(self.e.scope)
        self.d.authorize.side_effect = lambda header, *_: (
            header.document()["derived"]["selection_sha256"] == replay_selection_sha256(self.e.value))
        self.assertEqual(self.d.prepare(candidate), candidate)
        self.key = CheckpointKey(scope.deployment_id, scope.run_id, "consume", "consume_sarif",
            project_id=self.d.project, instance_id="dd", scanner_instance_id=intent["scanner_instance_id"],
            analyzer_id=intent["analyzer_id"])
        self.artifact = (self.d.identity.root / "reports" / self.d.project / intent["source_run_id"]
                         / intent["generation_id"] / "megalinter-reports" / intent["artifact_path"])
        return candidate

    def arguments(self):
        """Issue independent synthetic evidence after pinning the prepared header."""
        plan, _, _, authority = self.e.build()
        self.plan_path.write_bytes(plan.record)
        self.plan_path.chmod(0o600)
        scope = self.e.scope
        return ["replay", "--config", str(self.config), "--deployment-id", scope.deployment_id,
                "--storage-id", scope.storage_id, "--registry-id", scope.registry_id,
                "--run-id", scope.run_id, "--header-sha256", scope.header_sha256, "--consumer", "dd",
                "--plan", str(self.plan_path), "--plan-sha256", plan.sha256,
                "--authority", str(self.e.authority_path), "--authority-sha256", _hash(_canonical(authority)),
                "--evidence-directory", str(self.e.directory), "--implementation", "example-scanner=megalinter"]

    def invoke(self, args):
        """Invoke the actual CLI with only the authorized fictional credential."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with (patch.dict(os.environ, {"NOCTIS_SECRET_DD": _TOKEN}, clear=True),
              patch("noctis_lorica.consumer_cli._now", return_value=self.e.now),
              redirect_stdout(stdout), redirect_stderr(stderr)):
            try:
                result = cli.main(args)
            except SystemExit as error:
                result = error.code
        self.assertNotIn(_TOKEN, stdout.getvalue() + stderr.getvalue())
        return result, stdout.getvalue(), stderr.getvalue()

    def reply(self):
        """Provide fictional native receipts and semantic observations, not live evidence."""
        call = self.connection.request.call_args
        method, target = call.args
        path = target.split("?", 1)[0]
        owner = self.d.f.f.f.reader.read().by_id(self.d.project)
        product = {"id": 42, "name": owner.allocated_name, "prod_type": 2}
        engagement = {"id": 7, "name": "nightly", "product": 42, "status": "In Progress",
                      "deduplication_on_engagement": True}
        if path.endswith("/product_types/2/"):
            return response({"id": 2, "name": "Source Repositories"})
        if path.endswith("/products/42/"):
            return response(product)
        if path.endswith("/engagements/7/"):
            return response(engagement)
        if path.endswith("/products/"):
            return response(product, status=201) if method == "POST" else response(_page([]))
        if path.endswith("/engagements/"):
            return response(engagement, status=201) if method == "POST" else response(_page([]))
        if path.endswith("/tests/"):
            return response(_page([]))
        running = self.store.load(self.key)
        attempt = running.current["attempt_id"]
        if method == "POST" and path.endswith("/import/"):
            self.posts += 1
            self.assertEqual(running.state, "running")
            self.assertIn(self.artifact.read_bytes(), call.kwargs["body"])
            self.assertIn(attempt.encode(), call.kwargs["body"])
            return response({"build_id": attempt, "deduplication_complete": True,
                "deduplication_execution_mode": "sync", "product_type_id": 2, "product_id": 42,
                "engagement_id": 7, "test": 30, "test_id": 30, "scan_type": "SARIF"}, status=201)
        if path.endswith("/tests/30/"):
            return response({"id": 30, "engagement": 7, "title": "megalinter-trivy", "test_type": 395,
                "scan_type": "SARIF", "test_type_name": "Trivy (MegaLinter REPOSITORY_TRIVY) Scan (SARIF)",
                "build_id": attempt})
        if path.endswith("/test_imports/"):
            return response(_page([{"id": 9, "test": 30, "build_id": attempt, "type": "import",
                                    "findings_affected": [4]}]))
        if path.endswith("/findings/"):
            return response(_page([{"id": 4, "test": 30, "active": True, "duplicate": False,
                "false_p": False, "is_mitigated": False, "out_of_scope": False,
                "risk_accepted": False, "verified": False}]))
        raise AssertionError("unexpected fictional native endpoint")

    def test_replay_then_equal_generation_refused(self):
        """Deliver exactly the original bytes once, retaining source history and stream freshness."""
        before = self.d.original_bytes()
        candidate = self.prepare()
        args = self.arguments()
        status, _, _ = self.invoke(["consume", *args[1:]])
        self.assertNotEqual(status, 0)
        self.connection.request.assert_not_called()
        # Capture only fictional fixture diagnostics at swallowed failure boundaries.
        # Production diagnostics and authorization behavior remain unchanged.
        import sys
        from collections import deque

        observations = deque(maxlen=40)
        modules = {"consumer_phase", "consumer_runtime", "replay_runtime",
                   "consumer_transport", "defectdojo_readiness", "defectdojo_provision",
                   "defectdojo_engagement", "defectdojo_test", "defectdojo_initial",
                   "defectdojo_reconciliation", "defectdojo_sarif", "remote_operation",
                   "stream_order", "test_replay"}

        def observe(frame, event, arg):
            """Record bounded synthetic exception and disposition diagnostics."""
            module = frame.f_globals.get("__name__", "").rsplit(".", 1)[-1]
            if event == "call":
                if module not in modules:
                    return None
                frame.f_trace_lines = False
                return observe
            if event == "exception":
                kind, error, _ = arg
                if kind.__name__ not in ("StopIteration", "GeneratorExit", "KeyError", "FileNotFoundError"):
                    observations.append((module, frame.f_code.co_name, frame.f_lineno,
                                         kind.__name__, str(error)[:180]))
            elif event == "return" and hasattr(arg, "status") and hasattr(arg, "reason"):
                observations.append((module, frame.f_code.co_name, arg.status, arg.reason))
            return observe

        previous = sys.gettrace()
        try:
            sys.settrace(observe)
            status, output, diagnostic = self.invoke(args)
        finally:
            sys.settrace(previous)
        requests = [(call.args[0], call.args[1].split("?", 1)[0])
                    for call in self.connection.request.call_args_list]
        self.assertEqual((status, diagnostic), (0, ""),
                         f"result={output}; fictional requests={requests}; observations={list(observations)}")
        self.assertEqual(json.loads(output)["mode"], "replay")
        checkpoint = self.store.load(self.key)
        self.assertEqual(checkpoint.state, "success")
        self.assertEqual(checkpoint.header_sha256, candidate.sha256)
        self.assertEqual(checkpoint.current["generation"]["run_id"], self.d.original.run_id)
        self.assertEqual(self.posts, 1)
        self.assertEqual(self.d.original_bytes(), before)
        self.connection.request.reset_mock()
        self.assertNotEqual(self.invoke(args)[0], 0)
        self.connection.request.assert_not_called()
        self.prepare(bound=True)
        status, _, _ = self.invoke(self.arguments())
        self.assertNotEqual(status, 0)
        self.connection.request.assert_not_called()
        self.assertEqual(self.posts, 1)
        self.assertEqual(self.d.original_bytes(), before)

    def test_mapping_revocation_and_tampering(self):
        """Reject changed mappings, withdrawn authority and altered original bytes before requests."""
        candidate = self.prepare()
        value = copy.deepcopy(self.e.value)
        digest = replay_selection_sha256(value)
        value["scope"]["header_sha256"] = "0" * 64
        value["evidence"]["operation_authority"] = "d" * 64
        value["streams"][0]["initialize"]["checkpoint"] = "e" * 64
        self.assertEqual(replay_selection_sha256(value), digest)
        self.e.value["projects"][0]["target_end"] = "2027-01-06"
        self.assertNotEqual(replay_selection_sha256(self.e.value), digest)
        self.assertNotEqual(self.invoke(self.arguments())[0], 0)
        self.e.value["projects"][0]["target_end"] = "2027-01-05"
        args = self.arguments()
        self.e.authority_path.unlink()
        self.assertNotEqual(self.invoke(args)[0], 0)
        args = self.arguments()
        self.artifact.write_bytes(self.artifact.read_bytes() + b" ")
        self.assertNotEqual(self.invoke(args)[0], 0)
        self.connection.request.assert_not_called()
        self.assertFalse((self.d.identity.root / "runs" / candidate.run_id / self.key.filename).exists())
