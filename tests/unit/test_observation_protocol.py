"""Exercise synthetic scanner and consumer wire contract fixtures."""

import json
import unittest
from pathlib import Path

from noctis_lorica.observation_protocol import (
    parse_observation_request, parse_observation_response,
)
from noctis_lorica.plugin_protocol import ProtocolValidationError


def _raw(value: object) -> bytes:
    """Encode a fixture as JSON bytes.

    :param value: Synthetic JSON data.
    :returns: Encoded document.
    """
    return json.dumps(value).encode("utf-8")


class ObservationProtocolTests(unittest.TestCase):
    """Verify independent coverage, evidence identity and consumer outcomes."""

    def pair(self, operation: str) -> tuple[dict, dict]:
        """Load a fresh published fixture pair.

        :param operation: Synthetic operation key.
        :returns: Request and response documents.
        """
        path = Path(__file__).resolve().parents[2] / "doc/observation-protocol-v1.example.json"
        example = json.loads(path.read_bytes())[operation]
        return example["request"], example["response"]

    def test_examples(self) -> None:
        """Validate all published request and response pairs, including zero findings."""
        for operation in ("scan", "consume_sarif", "consume_sarif_with_source"):
            request, response = self.pair(operation)
            self.assertEqual(parse_observation_request(_raw(request)), request)
            self.assertEqual(parse_observation_response(_raw(response), request=_raw(request)), response)

    def test_incomplete_coverage(self) -> None:
        """Keep unknown and failed coverage separate from a successful zero count."""
        for status, reason in (("partial", "incomplete"), ("failed", "execution_failed"),
                               ("unknown", "missing_evidence")):
            request, response = self.pair("scan")
            row = response["result"]["analyzers"][0]
            row.update(status=status, reason=reason, findings_count=None)
            with self.assertRaises(ProtocolValidationError):
                parse_observation_response(_raw(response), request=_raw(request))
            response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
            parse_observation_response(_raw(response), request=_raw(request))
            row["findings_count"] = 0
            with self.assertRaises(ProtocolValidationError):
                parse_observation_response(_raw(response), request=_raw(request))

    def test_exclusion_and_failure(self) -> None:
        """Accept legitimate exclusions and explicit failure without invented findings."""
        for status, reason in (("excluded", "policy_exclusion"), ("inapplicable", "not_applicable")):
            request, response = self.pair("scan")
            response["result"]["analyzers"][0].update(status=status, reason=reason, findings_count=None)
            response["result"]["artifacts"] = []
            parse_observation_response(_raw(response), request=_raw(request))
            response.update(outcome="failure", result=None, errors=[{"code": "operation_failed", "retryable": False}])
            self.assertIsNone(parse_observation_response(_raw(response), request=_raw(request))["result"])

    def test_execution_and_expected_coverage(self) -> None:
        """Reject successful execution claims with missing or inconsistent analyzer records."""
        request, response = self.pair("scan")
        result = response["result"]
        result["execution"] = "failed"
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))
        result["execution"] = "completed"
        request["parameters"]["expected_analyzers"].append("missing")
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))

    def test_artifact_references(self) -> None:
        """Reject missing, duplicate, traversing or misattributed individual reports."""
        for changes in ({"path": "../outside"}, {"analyzer_id": "unknown"}, {"role": "aggregate_sarif"}):
            request, response = self.pair("scan")
            response["result"]["artifacts"][0].update(changes)
            with self.assertRaises(ProtocolValidationError):
                parse_observation_response(_raw(response), request=_raw(request))
        request, response = self.pair("scan")
        artifacts = response["result"]["artifacts"]
        artifacts.append(dict(artifacts[0]))
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))
        del artifacts[0:1]
        del artifacts[-1:]
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))

    def test_indeterminate_import(self) -> None:
        """Require explicit incomplete outcome and no newly asserted bindings."""
        request, response = self.pair("consume_sarif")
        response["result"].update(status="indeterminate", bindings=None)
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))
        response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
        parse_observation_response(_raw(response), request=_raw(request))
        response["result"]["bindings"] = request["parameters"]["bindings"]
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))

    def test_consumer_identity(self) -> None:
        """Reject wrong artifact, generation, stream or existing destination IDs."""
        for changes in ({"generation_id": "wrong"}, {"analyzer_id": "other"},
                        {"bindings": {"project": "other", "context": "opaque-engagement", "stream": "opaque-test"}}):
            request, response = self.pair("consume_sarif")
            response["result"].update(changes)
            with self.assertRaises(ProtocolValidationError):
                parse_observation_response(_raw(response), request=_raw(request))
        request, response = self.pair("consume_sarif")
        response["result"]["artifact"]["sha256"] = "f" * 64
        with self.assertRaises(ProtocolValidationError):
            parse_observation_response(_raw(response), request=_raw(request))

    def test_provisioning_and_failure(self) -> None:
        """Accept new confirmed bindings and known failure without assigning IDs."""
        request, response = self.pair("consume_sarif")
        request["parameters"]["bindings"] = {"project": None, "context": None, "stream": None}
        parse_observation_response(_raw(response), request=_raw(request))
        response.update(outcome="failure", result=None, errors=[{"code": "unauthorized", "retryable": False}])
        self.assertIsNone(parse_observation_response(_raw(response), request=_raw(request))["result"])
        request["parameters"]["bindings"]["stream"] = "orphan"
        with self.assertRaises(ProtocolValidationError):
            parse_observation_request(_raw(request))

    def test_optional_source_and_unsupported_capability(self) -> None:
        """Accept source only for the explicitly source-requiring capability."""
        for operation, source in (("consume_sarif", "/source"), ("consume_sarif_with_source", None)):
            request, _ = self.pair(operation)
            request["parameters"]["source_workspace"] = source
            with self.assertRaises(ProtocolValidationError):
                parse_observation_request(_raw(request))
        request, _ = self.pair("consume_sarif")
        request["parameters"]["artifact_root"] = "/unsafe/../root"
        with self.assertRaises(ProtocolValidationError):
            parse_observation_request(_raw(request))
        request["parameters"]["artifact_root"] = "/synthetic/published"
        request["parameters"]["artifact"]["role"] = "aggregate_sarif"
        with self.assertRaises(ProtocolValidationError):
            parse_observation_request(_raw(request))
        request["operation"] = "consume_unknown"
        with self.assertRaises(ProtocolValidationError):
            parse_observation_request(_raw(request))

    def test_invalid_requests(self) -> None:
        """Reject overlapping workspaces, malformed identity and injected fields."""
        for changes in ({"output_root": "/synthetic/source/output"}, {"configuration_digest": "bad"},
                        {"expected_analyzers": ["same", "same"]}, {"project_id": "bad"},
                        {"revision": {"algorithm": "sha1", "oid": "main"}}, {"credential": "synthetic-secret"}):
            request, _ = self.pair("scan")
            request["parameters"].update(changes)
            with self.assertRaises(ProtocolValidationError) as error:
                parse_observation_request(_raw(request))
            self.assertNotIn("synthetic-secret", str(error.exception))
