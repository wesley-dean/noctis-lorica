"""Verify scoped DefectDojo transport with synthetic HTTP responses."""

import json
import pickle
import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient, DefectDojoClientError

_TOKEN = "dojo-synthetic-token"
_BASE = "https://dojo.example.invalid:8443/security"
_PREFIX = "/security/custom/api/"


def settings() -> dict:
    """Return a fictional configured deployment with a custom API prefix."""
    return {"server_url": _BASE, "api_path": "/custom/api/",
            "import_path": "import/", "reimport_path": "reimport/",
            "product_type": "Source Repositories", "engagement": "nightly",
            "timeout_seconds": 5}


def response(payload=None, *, status=200, raw=None, headers=None) -> Mock:
    """Construct a bounded synthetic HTTP response with explicit framing."""
    body = json.dumps(payload).encode() if raw is None else raw
    if status == 204 and raw is None:
        body = b""
    result = Mock()
    result.status = status
    result.getheaders.return_value = (
        [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
        if headers is None else headers)
    result.read.side_effect = lambda limit: body[:limit]
    return result


class DefectDojoClientTests(unittest.TestCase):
    """Exercise exact scope, guarded JSON and conservative HTTP outcomes."""

    def setUp(self) -> None:
        """Replace HTTPS connection creation before invoking any client method."""
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = self.new_client()

    @staticmethod
    def new_client(**kwargs) -> DefectDojoClient:
        """Create an authorized synthetic client with narrow exact paths."""
        return DefectDojoClient(settings(), {"NOCTIS_CREDENTIAL": _TOKEN},
                                allowed_endpoints=(("GET", "products/"),
                                                   ("POST", "products/")), **kwargs)

    def test_get_tls_and_scope(self) -> None:
        """Preserve the deployment prefix and exact method/path authorization."""
        self.connection.getresponse.return_value = response({"id": 42})
        self.assertEqual(self.client.get("products/", query={"name": "a b"}), {"id": 42})
        self.assertEqual(self.connect.call_args.args, ("dojo.example.invalid", 8443))
        tls = self.connect.call_args.kwargs["context"]
        self.assertTrue(tls.check_hostname)
        self.assertEqual(tls.verify_mode, 2)
        self.assertEqual(self.connection.request.call_args.args,
                         ("GET", _PREFIX + "products/?name=a+b"))
        self.assertEqual(self.connection.request.call_args.kwargs["headers"]["Authorization"],
                         "Token " + _TOKEN)
        self.assertNotIn(_TOKEN, repr(self.client))
        with self.assertRaises(TypeError):
            pickle.dumps(self.client)
        calls = self.connection.request.call_count
        for path in ("products", "products/../", "//other.invalid/", "import/"):
            with self.subTest(path=path), self.assertRaises(DefectDojoClientError):
                self.client.get(path)
        for query in ({"token": _TOKEN}, {"name": _TOKEN}, {"bad-key": "value"}):
            with self.subTest(query=query), self.assertRaises(DefectDojoClientError):
                self.client.get("products/", query=query)
        with self.assertRaises(DefectDojoClientError):
            self.client.post("import/", {})
        self.assertEqual(self.connection.request.call_count, calls)

    def test_credential_and_scope_rejection(self) -> None:
        """Reject absent scoped credentials and malformed endpoint declarations."""
        for env in ({}, {"DD_TOKEN": _TOKEN}, {"NOCTIS_CREDENTIAL": "a\nb"}):
            with self.subTest(env=env), self.assertRaises(DefectDojoClientError):
                DefectDojoClient(settings(), env, allowed_endpoints=(("GET", "products/"),))
        for scope in ((), (("DELETE", "products/"),), (("POST", "../x"),),
                      (("GET", "products/"), ("GET", "products/"))):
            with self.subTest(scope=scope), self.assertRaises(DefectDojoClientError):
                DefectDojoClient(settings(), {"NOCTIS_CREDENTIAL": _TOKEN},
                                 allowed_endpoints=scope)
        self.connect.assert_not_called()

    def test_http_rejection_and_ambiguity(self) -> None:
        """Distinguish observed rejection, read failure and uncertain mutation."""
        for status, code in ((401, "unauthenticated"), (403, "forbidden"),
                             (404, "not_found"), (429, "rate_limited")):
            for method in ("GET", "POST"):
                self.client = self.new_client()
                bad = response({"secret": _TOKEN}, status=status)
                self.connection.getresponse.return_value = bad
                with self.subTest(status=status, method=method):
                    with self.assertRaisesRegex(DefectDojoClientError, code) as error:
                        if method == "GET":
                            self.client.get("products/")
                        else:
                            self.client.post("products/", {"name": "example"})
                    self.assertEqual(error.exception.outcome, "http_rejection")
                    self.assertEqual(error.exception.status, status)
                    self.assertNotIn(_TOKEN, str(error.exception))
                    bad.read.assert_not_called()
                if status == 429:
                    calls = self.connection.request.call_count
                    with self.assertRaisesRegex(DefectDojoClientError, "rate_limited"):
                        self.client.get("products/")
                    self.assertEqual(self.connection.request.call_count, calls)
        for status in (302, 408, 500, 503):
            self.client = self.new_client()
            self.connection.getresponse.return_value = response({}, status=status)
            with self.subTest(status=status), self.assertRaises(DefectDojoClientError) as error:
                self.client.post("products/", {})
            self.assertEqual(error.exception.outcome, "indeterminate")
            self.assertEqual(error.exception.status, status)
            with self.assertRaises(DefectDojoClientError) as error:
                self.client.get("products/")
            self.assertEqual(error.exception.outcome, "read_failure")

    def test_acceptance_and_timeout(self) -> None:
        """Treat even asynchronous or empty acceptance as unconfirmed completion."""
        for status in (200, 201, 202, 204):
            with self.subTest(status=status):
                self.connection.getresponse.return_value = response({"id": 4}, status=status)
                result = self.client.post("products/", {"name": "example"})
                self.assertEqual(result.status, status)
                self.assertEqual(result.payload, None if status == 204 else {"id": 4})
                self.assertNotIn("payload", repr(result))
        self.connection.getresponse.side_effect = TimeoutError(_TOKEN)
        before = self.connection.request.call_count
        with self.assertRaisesRegex(DefectDojoClientError, "timeout") as error:
            self.client.post("products/", {"name": "example"})
        self.assertEqual(error.exception.outcome, "indeterminate")
        self.assertNotIn(_TOKEN, str(error.exception))
        self.assertEqual(self.connection.request.call_count, before + 1)

    def test_invalid_response_and_request(self) -> None:
        """Fail closed on malformed framing, JSON or credential disclosures."""
        cases = (
            response(raw=b"{"), response(raw=b'{"id":1,"id":2}'),
            response(raw=b'{"value":1e999}'), response({"value": _TOKEN}),
            response({"token": "other"}),
            response({}, headers=[("Content-Type", "text/html")]),
            response({}, headers=[("Content-Type", "application/json"),
                                  ("Content-Length", "999999999")]),
            response({}, headers=[("Content-Type", "application/json"),
                                  ("Content-Length", "2"), ("Transfer-Encoding", "chunked")]),
            response({}, headers=[("Content-Type", "application/json"),
                                  ("Content-Length", "3")]),
        )
        for bad in cases:
            self.connection.getresponse.return_value = bad
            with self.assertRaises(DefectDojoClientError) as error:
                self.client.get("products/")
            self.assertEqual(error.exception.outcome, "read_failure")
            with self.assertRaises(DefectDojoClientError) as error:
                self.client.post("products/", {})
            self.assertEqual(error.exception.outcome, "indeterminate")
            self.assertNotIn(_TOKEN, str(error.exception))
        calls = self.connection.request.call_count
        for body in ({"name": _TOKEN}, {"token": "other"}, {"value": float("inf")}, []):
            with self.assertRaises(DefectDojoClientError) as error:
                self.client.post("products/", body)
            self.assertEqual(error.exception.outcome, "local_failure")
        self.assertEqual(self.connection.request.call_count, calls)

    def test_pagination(self) -> None:
        """Validate count, sequential offset, fixed filters and terminal evidence."""
        first = [{"id": n} for n in range(100)]
        link = _BASE + "/custom/api/products/?name=example&limit=100&offset=100"
        self.connection.getresponse.side_effect = [
            response({"count": 101, "next": link, "previous": None, "results": first}),
            response({"count": 101, "next": None, "previous": link, "results": [{"id": 100}]}),
        ]
        self.assertEqual(list(self.client.pages("products/", query={"name": "example"})),
                         [first, [{"id": 100}]])
        self.assertEqual(self.connection.request.call_args.args,
                         ("GET", _PREFIX + "products/?name=example&limit=100&offset=100"))
        self.connection.getresponse.side_effect = None
        for next_link in (link.replace("dojo.example.invalid", "evil.invalid"),
                          link.replace("offset=100", "offset=0"),
                          link.replace("name=example", "name=other"),
                          link + "&token=other", None):
            self.connection.getresponse.return_value = response(
                {"count": 101, "next": next_link, "previous": None, "results": first})
            with self.subTest(link=next_link), self.assertRaises(DefectDojoClientError):
                list(self.client.pages("products/", query={"name": "example"}))
        self.connection.getresponse.return_value = response(
            {"count": 0, "next": None, "previous": None, "results": []})
        self.assertEqual(list(self.client.pages("products/")), [[]])
