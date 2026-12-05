"""Exercise scoped multipart encoding with original fixtures and synthetic HTTPS."""

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient, DefectDojoClientError
from noctis_lorica.adapters.defectdojo_multipart import MultipartEvidenceError, _encode
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif, _PARSERS
from noctis_lorica.adapters.defectdojo_stream import StreamKey
from noctis_lorica.checkpoint import CheckpointKey, advance_checkpoint, new_checkpoint
from noctis_lorica.errors import ApplicationError
from noctis_lorica.scan_manifest import GenerationIdentity
from test_defectdojo_client import _TOKEN, _PREFIX, response, settings
from test_megalinter_coverage import _copy_reports

_TIME = "2026-12-05T12:00:00.000000Z"
_TRIVY = "REPOSITORY_TRIVY"
_SEMGREP = "REPOSITORY_SEMGREP"


class MultipartSubmissionTests(unittest.TestCase):
    """Check local framing, original bytes and conservative remote outcomes."""

    def setUp(self):
        """Prepare original report bytes and synthetic scope and checkpoint evidence."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        _copy_reports("findings", self.root / "reports")
        self.generation = GenerationIdentity("deployment", str(uuid4()), str(uuid4()),
                                             "scanner-one", str(uuid4()))
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.connection.getresponse.return_value = response({"deduplication_complete": False}, status=201)

    def inputs(self, analyzer=_TRIVY, *, recurring=False, native="30"):
        """Construct synthetic original-selection metadata and running intent."""
        path = "sarif/" + analyzer + ".sarif"
        data = (self.root / "reports" / path).read_bytes()
        stream = StreamKey("dojo", self.generation.project_id, "scanner-one", analyzer)
        selected = SelectedSarif(self.generation, "a" * 64, analyzer, path,
                                 hashlib.sha256(data).hexdigest(), "sha1", "b" * 40,
                                 _PARSERS[analyzer][1], 3 if analyzer == _TRIVY else 0, data)
        key = CheckpointKey("deployment", str(uuid4()), "consume", "consume_sarif",
                            project_id=stream.project_id, instance_id=stream.consumer_instance_id,
                            scanner_instance_id=stream.scanner_instance_id, analyzer_id=analyzer)
        pending = new_checkpoint(key, "c" * 64, _TIME)
        evidence = {"run_id": self.generation.run_id,
                    "generation_id": self.generation.generation_id,
                    "manifest_sha256": selected.manifest_sha256, "artifact_path": path,
                    "artifact_sha256": selected.sha256}
        running = advance_checkpoint(pending, dict(
            pending.current, state="running", reason="started", attempt_id=str(uuid4()),
            generation=evidence, bindings={"project": "10", "context": "20",
                                           "stream": native if recurring else None}))
        return dict(selected=selected, stream=stream, generation=self.generation,
                    running=running, observed_version="3.5.400", recurring=recurring)

    @staticmethod
    def client(*, configuration=None, allowed=None):
        """Create an explicitly scoped client using fictional credentials."""
        return DefectDojoClient(settings() if configuration is None else configuration,
                                {"NOCTIS_CREDENTIAL": _TOKEN},
                                allowed_endpoints=(("POST", "import/"), ("POST", "reimport/"))
                                if allowed is None else allowed)

    def parts(self):
        """Decode the actual emitted MIME framing independently."""
        request = self.connection.request.call_args
        headers = request.kwargs["headers"]
        body = request.kwargs["body"]
        message = BytesParser(policy=policy.default).parsebytes(
            b"Content-Type: " + headers["Content-Type"].encode("ascii") + b"\r\n\r\n" + body)
        self.assertTrue(message.is_multipart())
        self.assertFalse(message.defects)
        fields = {}
        for part in message.iter_parts():
            self.assertFalse(part.defects)
            name = part.get_param("name", header="Content-Disposition")
            self.assertNotIn(name, fields)
            fields[name] = part
        return request, fields

    def test_initial_and_recurring_match_empirical_policy(self):
        """Check actual multipart field names, exact bytes, and observed modes."""
        source = Path(__file__).resolve().parents[1] / "fixtures/empirical/defectdojo/observations.jsonl"
        journal = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines()]
        intents = [row["fields"] for row in journal if row["event"] == "mutation_intent"
                   and row["path"] in ("import-scan/", "reimport-scan/")]
        for analyzer, recurring, reference in ((_TRIVY, False, intents[0]),
                                               (_SEMGREP, True, intents[6])):
            with self.subTest(analyzer=analyzer, recurring=recurring):
                args = self.inputs(analyzer, recurring=recurring)
                client = self.client()
                accepted = client.submit_sarif(**args)
                self.assertEqual(accepted.status, 201)
                self.assertIs(accepted.payload["deduplication_complete"], False)
                request, parts = self.parts()
                self.assertEqual(request.args, ("POST", _PREFIX + ("reimport/" if recurring else "import/")))
                self.assertEqual(request.kwargs["headers"]["Authorization"], "Token " + _TOKEN)
                self.assertTrue(self.connect.call_args.kwargs["context"].check_hostname)
                file = parts.pop("file")
                self.assertEqual(file.get_filename(), "report.sarif")
                self.assertEqual(file.get_payload(decode=True), args["selected"].data)
                expected = dict(reference, build_id=args["running"].current["attempt_id"])
                if recurring:
                    expected["test"] = 30
                else:
                    expected["engagement"] = 20
                self.assertEqual({k: v.get_payload(decode=True).decode("ascii") for k, v in parts.items()},
                                 {k: str(v).lower() if type(v) is bool else str(v)
                                  for k, v in expected.items()})
                calls = self.connection.request.call_count
                with self.assertRaises(DefectDojoClientError):
                    client.submit_sarif(**args)
                self.assertEqual(self.connection.request.call_count, calls)

    def test_reject_inconsistent_evidence_without_http(self):
        """Reject invalid scope, policy, artifact and operation before connection."""
        args = self.inputs()
        selected = args["selected"]
        for changes in ({"selected": None}, {"selected": replace(selected, data=b"x")},
                        {"selected": replace(selected, data=b"x" * (16 * 1024 * 1024 + 1))},
                        {"selected": replace(selected, manifest_sha256="d" * 64)},
                        {"selected": replace(selected, path="megalinter-report.sarif")},
                        {"stream": replace(args["stream"], consumer_instance_id="other")},
                        {"observed_version": "3.5.401"}, {"recurring": True},
                        {"running": None}):
            with self.subTest(change=tuple(changes)), self.assertRaises(DefectDojoClientError) as error:
                self.client().submit_sarif(**dict(args, **changes))
            self.assertEqual(error.exception.outcome, "local_failure")
        for overrides in ({"minimum_severity": "Low"}, {"close_old_findings": True},
                          {"push_to_jira": True}):
            with self.assertRaises(ApplicationError):
                self.client(configuration=dict(settings(), **overrides)).submit_sarif(**args)
        with self.assertRaises(DefectDojoClientError):
            self.client(allowed=(("POST", "reimport/"),)).submit_sarif(**args)
        with self.assertRaises(DefectDojoClientError):
            self.client().submit_sarif(**self.inputs(recurring=True, native="03"))
        self.connect.assert_not_called()

    def test_boundary_collision_and_invalid_metadata(self):
        """Avoid collision with original bytes and bound framing before I/O."""
        data = b"noctis-" + b"a" * 48
        with patch("noctis_lorica.adapters.defectdojo_multipart.secrets.token_hex",
                   side_effect=["a" * 48, "b" * 48]) as choose:
            body, media = _encode({"verified": False}, data)
            self.assertEqual(choose.call_count, 2)
            self.assertIn("noctis-" + "b" * 48, media)
            self.assertIn(data, body)
        with patch("noctis_lorica.adapters.defectdojo_multipart.secrets.token_hex",
                   return_value="a" * 48) as choose:
            with self.assertRaises(MultipartEvidenceError):
                _encode({}, data)
            self.assertEqual(choose.call_count, 8)
        for fields in ({"x": "line\r\nbreak"}, {"x": "x" * 129}, {"bad-name": "x"}):
            with self.assertRaises(MultipartEvidenceError):
                _encode(fields, b"{}")
        self.connect.assert_not_called()

    def test_observed_rejection_and_uncertainty_no_retry(self):
        """Observe one HTTP attempt without inferring no-effect or retrying."""
        args = self.inputs()
        for status, outcome in ((400, "http_rejection"), (403, "http_rejection"),
                                (429, "http_rejection"), (408, "indeterminate"),
                                (500, "indeterminate"), (302, "indeterminate")):
            with self.subTest(status=status):
                client = self.client()
                self.connection.getresponse.return_value = response({}, status=status)
                calls = self.connection.request.call_count
                with self.assertRaises(DefectDojoClientError) as error:
                    client.submit_sarif(**args)
                self.assertEqual(error.exception.outcome, outcome)
                with self.assertRaises(DefectDojoClientError):
                    client.submit_sarif(**args)
                self.assertEqual(self.connection.request.call_count, calls + 1)
        for failure in (TimeoutError(_TOKEN), response(raw=b"{", status=201)):
            client = self.client()
            self.connection.getresponse.side_effect = [failure]
            calls = self.connection.request.call_count
            with self.assertRaises(DefectDojoClientError) as error:
                client.submit_sarif(**args)
            self.assertEqual(error.exception.outcome, "indeterminate")
            self.assertNotIn(_TOKEN, str(error.exception))
            self.assertEqual(self.connection.request.call_count, calls + 1)
