"""Verify forge capability contracts with synthetic, nonsecret documents."""

import json
import unittest
from pathlib import Path

from noctis_lorica.forge_protocol import parse_forge_request, parse_forge_response
from noctis_lorica.plugin_protocol import ProtocolValidationError


def _raw(value: object) -> bytes:
    """Encode a synthetic document.

    :param value: Fixture JSON value.
    :returns: UTF-8 JSON bytes.
    """
    return json.dumps(value).encode("utf-8")


class ForgeProtocolTests(unittest.TestCase):
    """Exercise authorization references, coverage and exact revision checks."""

    def setUp(self) -> None:
        """Load independently documented example pairs for every operation."""
        root = Path(__file__).resolve().parents[2]
        self.examples = json.loads((root / "doc/forge-protocol-v1.example.json").read_bytes())

    def _pair(self, operation: str) -> tuple[dict, dict]:
        """Return one synthetic request and response pair.

        :param operation: Fixture key.
        :returns: Request and response dictionaries.
        """
        example = self.examples[operation]
        return example["request"], example["response"]

    def test_published_examples(self) -> None:
        """Validate all three operation pairs in the published examples."""
        for operation in ("discover_repositories", "resolve_revision", "checkout"):
            request, response = self._pair(operation)
            with self.subTest(operation=operation):
                self.assertEqual(parse_forge_request(_raw(request)), request)
                self.assertEqual(parse_forge_response(_raw(response), request=_raw(request)), response)

    def test_overlapping_accounts_and_opaque_ids(self) -> None:
        """Preserve one source identity across separate account observations."""
        request, response = self._pair("discover_repositories")
        record = response["result"]["repositories"][0]
        record["native_id"] = "0009007199254740993:opaque"
        first = parse_forge_response(_raw(response), request=_raw(request))
        request["parameters"]["scope"]["account_id"] = "other-account"
        response["result"]["scope"]["account_id"] = "other-account"
        request["request_id"] = response["request_id"] = "request-overlap"
        second = parse_forge_response(_raw(response), request=_raw(request))
        def identity(value: dict) -> tuple[str, str]:
            """Extract the structured installation/native identity from a fixture.

            :param value: Validated discovery response fixture.
            :returns: Installation and native repository identifiers.
            """
            result = value["result"]
            return result["scope"]["forge_instance_id"], result["repositories"][0]["native_id"]
        self.assertEqual(identity(first), identity(second))
        self.assertNotEqual(first["result"]["scope"], second["result"]["scope"])
        request["parameters"]["scope"]["forge_instance_id"] = "other-forge"
        response["result"]["scope"]["forge_instance_id"] = "other-forge"
        request["request_id"] = response["request_id"] = "request-other-forge"
        third = parse_forge_response(_raw(response), request=_raw(request))
        self.assertNotEqual(identity(first), identity(third))

    def test_partial_coverage_and_empty_inventory(self) -> None:
        """Distinguish complete empty scope from incomplete paging or failure."""
        request, response = self._pair("discover_repositories")
        records = response["result"]["repositories"]
        response["result"]["repositories"] = []
        self.assertEqual(parse_forge_response(_raw(response), request=_raw(request))["outcome"], "success")
        response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": True}])
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
        response["result"]["coverage"] = "partial"
        self.assertEqual(parse_forge_response(_raw(response), request=_raw(request))["outcome"], "partial")
        response["result"]["repositories"] = records
        self.assertEqual(parse_forge_response(_raw(response), request=_raw(request))["result"]["repositories"], records)
        response.update(outcome="failure", result=None, errors=[{"code": "unauthorized", "retryable": False}])
        self.assertIsNone(parse_forge_response(_raw(response), request=_raw(request))["result"])

    def test_empty_and_unresolved_repository(self) -> None:
        """Do not fabricate an exact revision for empty or unresolved source."""
        request, response = self._pair("discover_repositories")
        record = response["result"]["repositories"][0]
        revision = record["revision"]
        for state in ("empty", "unresolved"):
            record.update(source_state=state, revision=None, default_branch=None)
            parse_forge_response(_raw(response), request=_raw(request))
            record["revision"] = revision
            with self.assertRaises(ProtocolValidationError):
                parse_forge_response(_raw(response), request=_raw(request))
        request, response = self._pair("resolve_revision")
        response["result"].update(source_state="empty", revision=None)
        parse_forge_response(_raw(response), request=_raw(request))

    def test_scope_and_duplicate_rejection(self) -> None:
        """Reject out-of-scope records and duplicate observations in one call."""
        request, response = self._pair("discover_repositories")
        result = response["result"]
        record = result["repositories"][0]
        result["repositories"].append(dict(record))
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
        result["repositories"].pop()
        for key, bad in (("namespace", "outside"), ("canonical_path", "outside/repo"),
                         ("native_id", 123), ("private", 0)):
            original = record[key]
            record[key] = bad
            with self.subTest(key=key), self.assertRaises(ProtocolValidationError):
                parse_forge_response(_raw(response), request=_raw(request))
            record[key] = original
        result["scope"]["account_id"] = "wrong-account"
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))

    def test_checkout_mismatch_and_partial(self) -> None:
        """Require the exact requested revision, workspace and source identity."""
        request, response = self._pair("checkout")
        for key, bad in (("revision", {"algorithm": "sha1", "oid": "b" * 40}),
                         ("workspace", "/elsewhere"), ("native_id", "other")):
            original = response["result"][key]
            response["result"][key] = bad
            with self.subTest(key=key), self.assertRaises(ProtocolValidationError):
                parse_forge_response(_raw(response), request=_raw(request))
            response["result"][key] = original
        response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))

    def test_unsafe_requests_and_urls(self) -> None:
        """Reject unsafe lexical values without interpreting them or reflecting secrets."""
        request, _ = self._pair("checkout")
        params = request["parameters"]
        for key, bad in (("clone_url", "https://user:synthetic-secret@example.invalid/repo"),
                         ("clone_url", "https://example.invalid/repo?token=secret"),
                         ("clone_url", "https://example.invalid/a/../repo"),
                         ("clone_url", "https://example.invalid/%2e/repo"),
                         ("clone_url", "http://example.invalid/repo"),
                         ("workspace", "/a/../b"), ("workspace", "/"),
                         ("revision", {"algorithm": "sha1", "oid": "main"}),
                         ("revision", {"algorithm": "sha1", "oid": "0" * 40}),
                         ("revision", {"algorithm": "sha256", "oid": "a" * 40})):
            original = params[key]
            params[key] = bad
            with self.subTest(key=key), self.assertRaises(ProtocolValidationError) as error:
                parse_forge_request(_raw(request))
            self.assertNotIn("synthetic-secret", str(error.exception))
            params[key] = original
        params["credential"] = "synthetic-secret"
        with self.assertRaises(ProtocolValidationError):
            parse_forge_request(_raw(request))

    def test_sha256_and_nested_namespace(self) -> None:
        """Accept a full SHA-256 identity and nested namespace without normalization."""
        request, response = self._pair("checkout")
        for value in (request["parameters"], response["result"]):
            value["scope"]["namespace"] = "group/nested"
            value["revision"] = {"algorithm": "sha256", "oid": "a" * 64}
        parse_forge_response(_raw(response), request=_raw(request))

    def test_revision_resolution_mismatch(self) -> None:
        """Reject resolution for a different branch or incomplete resolution."""
        request, response = self._pair("resolve_revision")
        response["result"]["branch"] = "other"
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
        response["result"]["branch"] = "main"
        response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))

    def test_unknown_operation_and_scope_shape(self) -> None:
        """Reject unsupported operations and ambiguous scope paths."""
        request, _ = self._pair("discover_repositories")
        for namespace in ("", "../group", "group//nested", "group/", "group\\nested"):
            request["parameters"]["scope"]["namespace"] = namespace
            with self.subTest(namespace=namespace), self.assertRaises(ProtocolValidationError):
                parse_forge_request(_raw(request))
        request["parameters"]["scope"]["namespace"] = "group/nested"
        request["operation"] = "mutate_repository"
        with self.assertRaises(ProtocolValidationError):
            parse_forge_request(_raw(request))


    def test_negotiated_page_evidence(self) -> None:
        """Validate the opt-in shape without weakening legacy closed payloads."""
        request, response = self._pair("discover_repositories")
        request["parameters"]["coverage_detail"] = "pages-v1"
        evidence = {
            "authentication": "verified", "enumeration": "complete", "reason": "completed",
            "pages": [{"number": 1, "outcome": "received", "rows": len(response["result"]["repositories"]), "reason": "completed"}],
        }
        response["result"]["page_evidence"] = evidence
        parse_forge_response(_raw(response), request=_raw(request))
        evidence["pages"][0]["number"] = 2
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
        evidence["pages"][0]["number"] = 1
        del request["parameters"]["coverage_detail"]
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
        request["parameters"]["coverage_detail"] = "pages-v1"
        del response["result"]["page_evidence"]
        with self.assertRaises(ProtocolValidationError):
            parse_forge_response(_raw(response), request=_raw(request))
