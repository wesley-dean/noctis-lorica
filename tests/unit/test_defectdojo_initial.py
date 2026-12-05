"""Exercise initial import composition with actual local intent and synthetic HTTPS."""

import hashlib
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_initial import InitialImporter, InitialImportError
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif, _PARSERS
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.scan_manifest import GenerationIdentity
from test_defectdojo_client import response, settings
from test_defectdojo_empirical import _events
from test_megalinter_coverage import _copy_reports
import test_defectdojo_test


def _page(rows):
    """Return one synthetic complete page."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class InitialImportTests(unittest.TestCase):
    """Compose the real transport, verifier, registry and durable wrapper."""

    def setUp(self):
        """Prepare resolved parents, original fixture bytes and pending delivery."""
        self.t = test_defectdojo_test.NativeTestBindingTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.f = self.t.f
        self.plan = self.t.plan
        self.importer = InitialImporter(self.t.bindings, self.t.wrapper)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / "reports"
        _copy_reports("findings", root)
        path = self.t.generation["artifact_path"]
        data = (root / path).read_bytes()
        generation = self.t.generation
        key = self.t.key
        self.generation = GenerationIdentity(key.deployment_id, generation["run_id"],
                                             key.project_id, key.scanner_instance_id,
                                             generation["generation_id"])
        self.selected = SelectedSarif(
            self.generation, generation["manifest_sha256"], key.analyzer_id, path,
            hashlib.sha256(data).hexdigest(), "sha1", "b" * 40,
            _PARSERS[key.analyzer_id][1], 3, data)
        self.authorize = Mock(return_value=True)
        self.freshness = Mock(return_value=True)
        self.candidate = Mock(return_value=True)
        self.authenticate = Mock(return_value=True)
        self.posts = 0
        self.occupied = False
        self.failure = None
        self.records = self.f.fixture.reader.read().records
        journal = _events("observations.jsonl")
        self.original = next(row["response"] for row in journal
                             if row["event"] == "import_response" and row["label"] == "trivy-initial")
        self.f.connection.getresponse.side_effect = self.reply

    def reply(self):
        """Route fake responses from actual request targets and durable attempt."""
        call = self.f.connection.request.call_args
        method, target = call.args
        path = target.split("?", 1)[0]
        if path.endswith("/product_types/2/"):
            return response(self.f.type_row)
        if path.endswith("/products/42/"):
            return response(self.f.product_row)
        if path.endswith("/engagements/7/"):
            return response(self.t.e.row)
        if path.endswith("/tests/"):
            return response(_page([self.t.row] if self.occupied else []))
        running = self.t.store.load(self.t.key)
        attempt = running.current["attempt_id"]
        if method == "POST":
            self.posts += 1
            self.assertEqual(running.state, "running")
            self.assertIn(attempt.encode(), call.kwargs["body"])
            self.assertIn(self.selected.data, call.kwargs["body"])
            self.assertEqual(self.f.fixture.reader.read().records, self.records)
            if self.failure == "timeout":
                raise TimeoutError("synthetic private detail")
            if self.failure == "rejected":
                return response({}, status=400)
            payload = dict(self.original, build_id=attempt, product_id=42, engagement_id=7,
                           test=30, test_id=30)
            if self.failure == "incomplete":
                payload["deduplication_complete"] = False
            return response(payload, status=201)
        if path.endswith("/tests/30/"):
            return response(dict(self.t.row, build_id=attempt,
                                 engagement=8 if self.failure == "wrong-test" else 7))
        if path.endswith("/test_imports/"):
            return response(_page([{"id": 9, "test": 30, "build_id": attempt,
                                    "type": "import", "findings_affected": [4]}]))
        if path.endswith("/findings/"):
            return response(_page([{"id": 4, "test": 30, "active": True, "duplicate": False,
                                    "false_p": False, "is_mitigated": False, "out_of_scope": False,
                                    "risk_accepted": False, "verified": False}]))
        raise AssertionError("unexpected fixture endpoint")

    def execute(self, **changes):
        """Invoke the composed operation with independent synthetic guards."""
        args = dict(expected_sha256=self.t.pending.sha256, settings=settings(),
                    selected=self.selected, generation=self.generation,
                    observed_version="3.5.400", test_type_id=395,
                    authorize=self.authorize, freshness=self.freshness,
                    authorize_candidate=self.candidate, verify_submission=self.authenticate)
        args.update(changes)
        return self.importer.execute(self.plan, self.t.key, **args)

    def test_confirmed_initial(self):
        """Publish exact native binding before terminal success."""
        outcome = self.execute()
        self.assertEqual(outcome.state, "success")
        self.assertEqual(outcome.current["bindings"], {"project": "42", "context": "7", "stream": "30"})
        self.assertEqual(outcome.current["remote_operation_id"], "9")
        self.assertEqual(self.posts, 1)
        self.assertIn(ConsumerBinding("dd", "stream", "30", "scanner", self.plan.stream.analyzer_id),
                      self.f.fixture.reader.read().records[0].consumer_bindings)
        with self.assertRaises(InitialImportError):
            self.execute(expected_sha256=outcome.sha256, retry=True)
        self.assertEqual(self.posts, 1)

    def assert_uncertain(self, failure):
        """Check ambiguity retains intent and prevents another submission."""
        self.failure = failure
        outcome = self.execute()
        self.assertEqual(outcome.state, "indeterminate")
        self.assertEqual(self.posts, 1)
        self.assertEqual(self.f.fixture.reader.read().records, self.records)
        with self.assertRaises(InitialImportError):
            self.execute(expected_sha256=outcome.sha256, retry=True)
        self.assertEqual(self.posts, 1)

    def test_timeout(self):
        """Lost response is not no-effect."""
        self.assert_uncertain("timeout")

    def test_rejected(self):
        """Observed rejection is not proof of no-effect."""
        self.assert_uncertain("rejected")

    def test_incomplete(self):
        """HTTP 201 without completed deduplication cannot publish."""
        self.assert_uncertain("incomplete")

    def test_wrong_test(self):
        """Unexpected native association blocks confirmation."""
        self.assert_uncertain("wrong-test")

    def test_publication_failure(self):
        """A confirmed response without durable binding is unresolved."""
        with patch("noctis_lorica.registry_mutation.publish_record",
                   side_effect=ApplicationError("synthetic publication failure")):
            self.assert_uncertain(None)

    def test_occupied_title(self):
        """Do not adopt or create a Test when the candidate title is occupied."""
        self.occupied = True
        outcome = self.execute()
        self.assertEqual(outcome.state, "failed")
        self.assertEqual(self.posts, 0)
        self.assertEqual(self.f.fixture.reader.read().records, self.records)

    def test_denied_freshness(self):
        """Do not submit if independent freshness denies the exact intent."""
        self.freshness.return_value = False
        self.assertEqual(self.execute().state, "failed")
        self.assertEqual(self.posts, 0)

    def test_missing_artifact(self):
        """Reject absent or inconsistent individual bytes before any request."""
        for selected in (None, replace(self.selected, data=b""),
                         replace(self.selected, sha256="d" * 64)):
            with self.assertRaises(InitialImportError):
                self.execute(selected=selected)
        self.assertEqual(self.t.store.load(self.t.key), self.t.pending)
        self.assertEqual(self.posts, 0)
        self.f.factory.assert_not_called()
