"""Verify Gitea REST transport using synthetic responses, never live I/O."""

import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.gitea_client import GiteaClient, GiteaClientError, validate_gitea_settings
from test_github_client import response

_TOKEN = "gitea-synthetic-token"
_API = "https://forge.example.invalid:8443/git/api/v1"


def settings() -> dict:
    """Return a fictional self-hosted installation with a path prefix."""
    return {"server_url": "https://forge.example.invalid:8443/git", "api_url": _API,
            "account_identities": {"work": {"login": "team.user", "native_id": "42"}},
            "timeout_seconds": 5, "max_pages": 3}


class GiteaClientTests(unittest.TestCase):
    """Exercise vendor-specific authentication and conservative completion rules."""

    def setUp(self) -> None:
        """Replace HTTPS connections with an inspectable synthetic transport."""
        self.connection = Mock()
        patcher = patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection",
                        return_value=self.connection)
        self.connect = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = GiteaClient(settings(), "work", {"NOCTIS_CREDENTIAL": _TOKEN})

    def authenticate(self) -> None:
        """Verify the configured fictional account."""
        self.connection.getresponse.return_value = response({"login": "team.user", "id": 42})
        self.client.authenticate()

    def test_authentication_and_prefix(self) -> None:
        """Use token header, configured prefix and exact remote identity."""
        with self.assertRaisesRegex(GiteaClientError, "identity_unverified"):
            self.client.get("user/repos")
        self.authenticate()
        self.assertEqual(self.connect.call_args.args, ("forge.example.invalid", 8443))
        self.assertTrue(self.connect.call_args.kwargs["context"].check_hostname)
        self.assertEqual(self.connection.request.call_args.args, ("GET", "/git/api/v1/user"))
        headers = self.connection.request.call_args.kwargs["headers"]
        self.assertEqual(headers["Authorization"], "token " + _TOKEN)
        self.assertNotIn("X-GitHub-Api-Version", headers)
        self.assertNotIn(_TOKEN, repr(self.client))
        self.connection.getresponse.return_value = response({"login": "team.user", "id": 43})
        with self.assertRaisesRegex(GiteaClientError, "identity_mismatch"):
            self.client.authenticate()

    def test_pagination_with_total(self) -> None:
        """Require matching next link, fixed filters and complete total count."""
        self.authenticate()
        link = f'<{_API}/user/repos?limit=50&page=2>; rel="next"'
        self.connection.getresponse.side_effect = [
            response([{"id": 1}], headers=[("Link", link), ("X-Total-Count", "2")]),
            response([{"id": 2}], headers=[("X-Total-Count", "2")]),
        ]
        self.assertEqual(list(self.client.pages("user/repos")), [[{"id": 1}], [{"id": 2}]])
        self.assertEqual(self.connection.request.call_args.args, ("GET", "/git/api/v1/user/repos?limit=50&page=2"))

    def test_no_total_requires_empty_probe(self) -> None:
        """Never assume short or capped pages establish completion."""
        self.authenticate()
        self.connection.getresponse.side_effect = [response([{"id": 1}]), response([{"id": 2}]), response([])]
        self.assertEqual(list(self.client.pages("user/repos")), [[{"id": 1}], [{"id": 2}], []])
        self.connection.getresponse.side_effect = [response([{"id": 1}])] * 3
        with self.assertRaisesRegex(GiteaClientError, "pagination_limit"):
            list(self.client.pages("user/repos"))

    def test_inconsistent_pagination(self) -> None:
        """Deny unsafe links, impossible counts and disappearing count evidence."""
        self.authenticate()
        valid = f'<{_API}/user/repos?limit=50&page=2>; rel="next"'
        for headers in (
            [("X-Total-Count", "2")], [("X-Total-Count", "0")], [("X-Total-Count", "-1")],
            [("X-Total-Count", "1"), ("Link", valid)],
            [("Link", '<https://other.invalid/git/api/v1/user/repos?limit=50&page=2>; rel="next"')],
            [("Link", f'<{_API}/user/repos?limit=50&page=2&sudo=other>; rel="next"')],
        ):
            self.connection.getresponse.return_value = response([{"id": 1}], headers=headers)
            with self.subTest(headers=headers), self.assertRaisesRegex(GiteaClientError, "invalid_pagination"):
                list(self.client.pages("user/repos"))
        self.connection.getresponse.side_effect = [
            response([{"id": 1}], headers=[("X-Total-Count", "2"), ("Link", valid)]), response([{"id": 2}]),
        ]
        with self.assertRaisesRegex(GiteaClientError, "invalid_pagination"):
            list(self.client.pages("user/repos"))

    def test_errors_and_no_impersonation_or_fallback(self) -> None:
        """Reject unapproved credentials, sudo and fixed HTTP/timeout failures."""
        for environment in ({}, {"GITEA_TOKEN": _TOKEN}):
            with self.assertRaisesRegex(GiteaClientError, "credential_unavailable"):
                GiteaClient(settings(), "work", environment)
        with self.assertRaises(GiteaClientError):
            validate_gitea_settings(dict(settings(), api_url="http://forge.invalid/api/v1"))
        self.authenticate()
        before = self.connection.request.call_count
        for query in ({"sudo": "other"}, {"token": _TOKEN}, {"access_token": "other"}):
            with self.assertRaises(GiteaClientError):
                self.client.get("user", query=query)
        self.assertEqual(self.connection.request.call_count, before)
        for status, expected in ((401, "unauthenticated"), (403, "forbidden"), (404, "not_found"),
                                 (503, "server_error"), (302, "redirect_denied"), (429, "rate_limited")):
            self.connection.getresponse.return_value = response(_TOKEN, status=status)
            with self.assertRaisesRegex(GiteaClientError, expected) as error:
                self.client.get("user")
            self.assertNotIn(_TOKEN, str(error.exception))
        self.client = GiteaClient(settings(), "work", {"NOCTIS_CREDENTIAL": _TOKEN})
        self.authenticate()
        self.connection.request.side_effect = TimeoutError(_TOKEN)
        with self.assertRaisesRegex(GiteaClientError, "timeout"):
            self.client.get("user")
        self.assertTrue(all(call.args[0] == "GET" for call in self.connection.request.call_args_list))
