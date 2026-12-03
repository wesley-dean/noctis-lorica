"""Exercise common protocol envelopes without executing a plugin."""

import json
import unittest
from pathlib import Path

from noctis_lorica.plugin_protocol import (
    MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES, ProtocolCompatibilityError,
    ProtocolValidationError, parse_request, parse_response,
)


def _encode(value: object) -> bytes:
    """Encode synthetic JSON data for parser tests.

    :param value: Fixture data.
    :returns: UTF-8 JSON bytes.
    """
    return json.dumps(value).encode("utf-8")


class ProtocolTests(unittest.TestCase):
    """Protect the shared wire contract independently of operation semantics."""

    def setUp(self) -> None:
        """Load the published synthetic example, with no credential values."""
        root = Path(__file__).resolve().parents[2]
        fixture = json.loads((root / "doc/plugin-protocol-v1.example.json").read_bytes())
        self.request = fixture["request"]
        self.response = fixture["response"]
        self.raw = _encode(self.request)

    def test_example_and_outcomes(self) -> None:
        """Accept success, partial and failure with their required result shapes."""
        self.assertEqual(parse_request(self.raw), self.request)
        errors = [{"code": "incomplete", "retryable": False}]
        for outcome, result, reported in (("success", {}, []), ("partial", {}, errors),
                                           ("failure", None, errors)):
            value = dict(self.response, outcome=outcome, result=result, errors=reported)
            with self.subTest(outcome=outcome):
                self.assertEqual(parse_response(_encode(value), request=self.raw), value)
        self.assertEqual(parse_response(_encode(self.response), request=self.raw), self.response)

    def test_versions_and_closed_fields(self) -> None:
        """Reject incompatible versions, invalid representations and extra fields."""
        for value, parser in ((self.request, parse_request),
                              (self.response, lambda data: parse_response(data, request=self.raw))):
            for version in (2, 999):
                with self.assertRaises(ProtocolCompatibilityError):
                    parser(_encode(dict(value, contract_version=version)))
            for version in (True, 1.0, "1", 0, -1, None):
                with self.assertRaises(ProtocolValidationError):
                    parser(_encode(dict(value, contract_version=version)))
            for key in value:
                missing = dict(value)
                del missing[key]
                with self.subTest(key=key), self.assertRaises(ProtocolValidationError):
                    parser(_encode(missing))
            with self.assertRaises(ProtocolValidationError):
                parser(_encode(dict(value, credentials="synthetic-forbidden-value")))

    def test_identifiers_and_correlation(self) -> None:
        """Reject malformed tokens and responses belonging to another request."""
        for key in ("request_id", "instance_id", "operation"):
            for invalid in ("", "UPPER", "a/b", "a\n", "x" * 129, 7):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(ProtocolValidationError):
                    parse_request(_encode(dict(self.request, **{key: invalid})))
            with self.assertRaisesRegex(ProtocolValidationError, "correlation mismatch"):
                parse_response(_encode(dict(self.response, **{key: "different"})), request=self.raw)

    def test_payload_and_error_shapes(self) -> None:
        """Reject invalid payload types, outcomes and noncanonical error shapes."""
        for key in ("configuration", "parameters"):
            for invalid in (None, [], "text", True):
                with self.assertRaises(ProtocolValidationError):
                    parse_request(_encode(dict(self.request, **{key: invalid})))
        error = {"code": "incomplete", "retryable": False}
        for changes in (
            {"outcome": "unknown"}, {"outcome": []}, {"outcome": "partial"},
            {"outcome": "failure", "errors": [error]}, {"result": None},
            {"errors": [error]}, {"errors": None}, {"errors": [error] * 129},
            {"outcome": "partial", "errors": [{"code": "unknown", "retryable": False}]},
            {"outcome": "partial", "errors": [{"code": "incomplete", "retryable": 1}]},
            {"outcome": "partial", "errors": [dict(error, message="synthetic-secret")]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ProtocolValidationError):
                parse_response(_encode(dict(self.response, **changes)), request=self.raw)

    def test_raw_json_and_bounds(self) -> None:
        """Reject ambiguous JSON, unsafe scalars, excessive nesting and oversize bytes."""
        for data in (b"", b"[]", b"\xff", b"\xef\xbb\xbf" + self.raw, self.raw + b"{}",
                     self.raw.replace(b'"operation":', b'"operation":"other", "operation":', 1),
                     _encode(dict(self.request, parameters={"n": float("inf")})),
                     _encode(dict(self.request, parameters={"n": 2**53})),
                     _encode(dict(self.request, parameters={"s": "\ud800"})),
                     _encode(dict(self.request, parameters={"n": 0})).replace(b'"n": 0', b'"n": 1e999')):
            with self.subTest(data=data[:60]), self.assertRaises(ProtocolValidationError):
                parse_request(data)
        nested = {}
        for _ in range(64):
            nested = {"child": nested}
        with self.assertRaises(ProtocolValidationError):
            parse_request(_encode(dict(self.request, parameters=nested)))
        for data, limit, parser in ((self.raw, MAX_REQUEST_BYTES, parse_request),
                                    (_encode(self.response), MAX_RESPONSE_BYTES,
                                     lambda raw: parse_response(raw, request=self.raw))):
            padded = data.ljust(limit, b" ")
            self.assertEqual(parser(padded), parser(data))
            with self.assertRaises(ProtocolValidationError):
                parser(padded + b" ")

    def test_diagnostics_do_not_echo_input(self) -> None:
        """Keep arbitrary malformed values out of application error messages."""
        for data in (b'{"synthetic-secret":', _encode(dict(self.request, operation="synthetic-secret\n"))):
            with self.assertRaises(ProtocolValidationError) as result:
                parse_request(data)
            self.assertNotIn("synthetic-secret", str(result.exception))
