"""Exercise the GitHub REST client with synthetic transport fixtures only."""

import json
import pickle
import ssl
import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.github_client import GitHubClient, GitHubClientError, validate_github_settings

_CREDENTIAL = "synthetic-credential-value"
_API = "https://api.example.invalid/api/v3"


def settings() -> dict:
    """Return explicit fictional endpoint and account declarations."""
    return {"server_url": "https://forge.example.invalid", "api_url": _API,
            "account_identities": {"personal": {"login": "Alice", "native_id": "42"},
                                   "work": {"login": "Bob", "native_id": "43"}},
            "timeout_seconds": 5, "max_pages": 3}


def response(payload: object = None, *, status: int = 200, headers: list | None = None,
             raw: bytes | None = None) -> Mock:
    """Build one synthetic HTTP response with no real network transport."""
    result = Mock(status=status)
    result.getheaders.return_value = [("Content-Type", "application/json")] + (headers or [])
    body = json.dumps(payload).encode() if raw is None else raw
    result.read.side_effect = lambda limit: body[:limit]
    return result


class GitHubClientTests(unittest.TestCase):
    """Verify identity, transport and pagination boundaries without live I/O."""

    def setUp(self) -> None:
        """Replace the network connection with an inspectable fixture."""
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = settings()
        self.client = GitHubClient(self.settings, "personal", {"NOCTIS_CREDENTIAL": _CREDENTIAL})

    def authenticate(self) -> None:
        """Authenticate against the expected fictional remote user."""
        self.connection.getresponse.return_value = response({"login": "Alice", "id": 42})
        self.client.authenticate()

    def test_explicit_identity_and_tls(self) -> None:
        """Require exact login and user ID; verify HTTPS and scoped header."""
        with self.assertRaisesRegex(GitHubClientError, "identity_unverified"):
            self.client.get("user/repos")
        self.connect.assert_not_called()
        self.authenticate()
        args, kwargs = self.connect.call_args
        self.assertEqual(args, ("api.example.invalid", None))
        self.assertEqual(kwargs["timeout"], 5)
        self.assertTrue(kwargs["context"].check_hostname)
        self.assertEqual(kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ("GET", "/api/v3/user"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer " + _CREDENTIAL)
        self.assertNotIn(_CREDENTIAL, repr(self.client))
        with self.assertRaises(TypeError):
            pickle.dumps(self.client)
        for wrong in ({"login": "Bob", "id": 42}, {"login": "Alice", "id": 43},
                      {"login": "Alice", "id": True}):
            self.connection.getresponse.return_value = response(wrong)
            with self.assertRaisesRegex(GitHubClientError, "identity_mismatch"):
                self.client.authenticate()
            with self.assertRaisesRegex(GitHubClientError, "identity_unverified"):
                self.client.get("user/repos")

    def test_configuration_and_credential_rejection(self) -> None:
        """Reject unsafe endpoints, missing accounts, and ambient fallback."""
        for url in ("http://forge.invalid", "https://user:pass@forge.invalid", "https://forge.invalid/a/../b",
                    "https://forge.invalid/?token=secret", "https://forge.invalid:0", "https://forge.invalid/%2e"):
            with self.subTest(url=url), self.assertRaises(GitHubClientError):
                validate_github_settings(dict(self.settings, api_url=url))
        for environment in ({}, {"GITHUB_TOKEN": _CREDENTIAL}, {"NOCTIS_CREDENTIAL": "bad\r\nheader"}):
            with self.assertRaisesRegex(GitHubClientError, "credential_unavailable"):
                GitHubClient(self.settings, "personal", environment)
        with self.assertRaisesRegex(GitHubClientError, "unknown_account"):
            GitHubClient(self.settings, "missing", {"NOCTIS_CREDENTIAL": _CREDENTIAL})
        self.connect.assert_not_called()

    def test_status_and_transport_classification(self) -> None:
        """Classify failures without raw HTTP data, redirects or automatic retries."""
        for status, headers, expected in ((401, [], "unauthenticated"), (403, [], "forbidden"),
                (403, [("X-RateLimit-Remaining", "0")], "rate_limited"),
                (403, [("Retry-After", "30")], "rate_limited"), (429, [], "rate_limited"),
                (404, [], "not_found"), (503, [], "server_error"),
                (302, [("Location", "https://elsewhere.invalid")], "redirect_denied")):
            client = GitHubClient(self.settings, "personal", {"NOCTIS_CREDENTIAL": _CREDENTIAL})
            self.connection.getresponse.return_value = response(_CREDENTIAL, status=status, headers=headers)
            before = self.connection.request.call_count
            with self.subTest(status=status, expected=expected), self.assertRaisesRegex(GitHubClientError, expected) as error:
                client.authenticate()
            self.assertNotIn(_CREDENTIAL, str(error.exception))
            self.assertEqual(self.connection.request.call_count, before + 1)
        for failure, expected in ((ssl.SSLError(_CREDENTIAL), "tls_failure"),
                                  (TimeoutError(_CREDENTIAL), "timeout"), (OSError(_CREDENTIAL), "transport_failure")):
            self.connection.request.side_effect = failure
            with self.assertRaisesRegex(GitHubClientError, expected) as error:
                self.client.authenticate()
            self.assertNotIn(_CREDENTIAL, str(error.exception))

    def test_pagination(self) -> None:
        """Follow sequential same-origin links and preserve exact query filters."""
        self.authenticate()
        link = f'<{_API}/user/repos?per_page=100&page=2&type=owner>; rel="next"'
        self.connection.getresponse.side_effect = [response([{"id": 1}], headers=[("Link", link)]), response([])]
        self.assertEqual(list(self.client.pages("user/repos", query={"type": "owner"})), [[{"id": 1}], []])
        self.assertEqual(self.connection.request.call_args.args[1], "/api/v3/user/repos?type=owner&per_page=100&page=2")
        self.assertEqual(self.connection.request.call_count, 3)

    def test_invalid_links_and_rate_exhaustion(self) -> None:
        """Never follow cross-origin, changed-path, altered-filter or cyclic links."""
        for url in ("https://other.invalid/api/v3/user/repos?per_page=100&page=2",
                    f"{_API}/orgs/other/repos?per_page=100&page=2",
                    f"{_API}/user/repos?per_page=100&page=1",
                    f"{_API}/user/repos?per_page=100&page=2&type=all",
                    f"{_API}/user/repos?per_page=100&page=2&page=3"):
            self.authenticate()
            self.connection.getresponse.return_value = response([], headers=[("Link", f'<{url}>; rel="next"')])
            before = self.connection.request.call_count
            with self.subTest(url=url), self.assertRaisesRegex(GitHubClientError, "invalid_pagination"):
                list(self.client.pages("user/repos"))
            self.assertEqual(self.connection.request.call_count, before + 1)
        self.authenticate()
        self.connection.getresponse.return_value = response([], headers=[
            ("Link", f'<{_API}/user/repos?per_page=100&page=2>; rel="next"'), ("X-RateLimit-Remaining", "0")])
        before = self.connection.request.call_count
        with self.assertRaisesRegex(GitHubClientError, "rate_limited"):
            list(self.client.pages("user/repos"))
        self.assertEqual(self.connection.request.call_count, before + 1)

    def test_bounds_and_malformed_response(self) -> None:
        """Reject malformed JSON, disclosed credentials, incomplete bodies and page bounds."""
        self.authenticate()
        for fixture in (response(raw=b'{"id":1,"id":2}'), response(raw=b'{"id":NaN}'),
                        response({"message": _CREDENTIAL}), response({}, headers=[("Content-Length", "100")])):
            self.connection.getresponse.return_value = fixture
            with self.assertRaises(GitHubClientError):
                self.client.get("user")
        self.connection.getresponse.return_value = response({}, headers=[("Content-Length", "999999999")])
        with self.assertRaisesRegex(GitHubClientError, "response_too_large"):
            self.client.get("user")
        self.settings["max_pages"] = 1
        client = GitHubClient(self.settings, "personal", {"NOCTIS_CREDENTIAL": _CREDENTIAL})
        self.connection.getresponse.return_value = response({"login": "Alice", "id": 42})
        client.authenticate()
        self.connection.getresponse.return_value = response([], headers=[("Link", f'<{_API}/user/repos?per_page=100&page=2>; rel="next"')])
        with self.assertRaisesRegex(GitHubClientError, "pagination_limit"):
            list(client.pages("user/repos"))
