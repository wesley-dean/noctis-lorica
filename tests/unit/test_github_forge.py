"""Verify GitHub normalized discovery and revision using synthetic REST responses."""

import json
import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.github_client import GitHubClientError
from noctis_lorica.adapters.github_forge import execute_request
from noctis_lorica.forge_protocol import parse_forge_response

_SERVER = "https://forge.example.invalid"
_TOKEN = "synthetic-credential-value"
_NATIVE = 900719925474099312345


def repository(namespace="Alice", name="repo", native=_NATIVE, branch="main", **changes):
    """Return a fictional REST repository with exact metadata."""
    return dict({
        "id": native, "owner": {"login": namespace}, "name": name,
        "full_name": namespace + "/" + name, "clone_url": _SERVER + "/" + namespace + "/" + name + ".git",
        "default_branch": branch, "archived": False, "fork": False,
        "private": False, "visibility": "public",
    }, **changes)


def request(namespace="Alice", operation="discover_repositories", **parameters):
    """Construct a valid fictional wire request with explicit configuration."""
    return json.dumps({
        "contract_version": 1, "request_id": "attempt-1", "instance_id": "configured-forge",
        "operation": operation, "configuration": {
            "server_url": _SERVER, "api_url": "https://api.example.invalid",
            "account_identities": {"personal": {"login": "Alice", "native_id": "42"}},
            "timeout_seconds": 5, "max_pages": 3,
        }, "parameters": dict({"scope": {"forge_instance_id": "forge", "account_id": "personal",
                                          "namespace": namespace}}, **parameters),
    }).encode()


class GitHubForgeTests(unittest.TestCase):
    """Exercise real wire validation and adapter logic with a mocked REST client."""

    def setUp(self):
        """Replace transport construction so no live service is contacted."""
        self.client = Mock()
        patcher = patch("noctis_lorica.adapters.github_forge.GitHubClient", return_value=self.client)
        self.constructor = patcher.start()
        self.addCleanup(patcher.stop)

    def invoke(self, document):
        """Return the validated correlated result and actual adapter exit status."""
        response, status = execute_request(document, {"NOCTIS_CREDENTIAL": _TOKEN})
        self.assertNotIn(_TOKEN.encode(), response)
        return parse_forge_response(response, request=document), status

    def test_personal_large_id_and_revision(self):
        """Preserve a large exact native ID and normalize the default branch."""
        raw = repository(private=True, visibility="private", archived=True, fork=True)
        self.client.pages.side_effect = [iter([[raw]]), iter([[{"name": "main", "commit": {"sha": "a" * 40}}]])]
        self.client.get.side_effect = [raw, raw]
        response, status = self.invoke(request())
        self.assertEqual(status, 0)
        self.assertEqual(response["outcome"], "success")
        record = response["result"]["repositories"][0]
        self.assertEqual(record["native_id"], str(_NATIVE))
        self.assertEqual(record["revision"], {"algorithm": "sha1", "oid": "a" * 40})
        self.assertTrue(all(record[key] for key in ("private", "archived", "fork")))
        self.client.authenticate.assert_called_once()
        self.assertEqual(self.client.pages.call_args_list[0].args, ("user/repos",))

    def test_org_empty_and_unresolved(self):
        """Distinguish confirmed empty branches from a missing default branch."""
        empty = repository("Team", "empty", 1, branch=None)
        missing = repository("Team", "missing", 2, branch="main")
        self.client.get.side_effect = [{"login": "Team", "type": "Organization"}, empty, empty, missing, missing]
        self.client.pages.side_effect = [
            iter([[empty, missing]]), iter([[]]), iter([[{"name": "other", "commit": {"sha": "b" * 40}}]]),
        ]
        response, status = self.invoke(request("Team"))
        self.assertEqual(status, 1)
        self.assertEqual(response["outcome"], "partial")
        self.assertEqual([r["source_state"] for r in response["result"]["repositories"]], ["empty", "unresolved"])
        self.assertEqual(self.client.pages.call_args_list[0].args, ("orgs/Team/repos",))

    def test_unsafe_namespace_clone_and_partial_page(self):
        """Drop unsafe metadata and retain valid independent observations after page failure."""
        raw = repository()
        foreign = repository("Other", "foreign", 2)
        unsafe = repository(name="unsafe", native=3, clone_url="https://user:secret@forge.example.invalid/Alice/unsafe.git")

        def failed_pages():
            """Yield a trusted synthetic first page, then fail the next page."""
            yield [raw, foreign, unsafe]
            raise GitHubClientError("rate_limited")

        self.client.pages.side_effect = [
            failed_pages(), iter([[{"name": "main", "commit": {"sha": "a" * 40}}]]),
        ]
        self.client.get.side_effect = [raw, raw]
        response, status = self.invoke(request())
        self.assertEqual(status, 1)
        self.assertEqual(response["result"]["coverage"], "partial")
        self.assertEqual([r["name"] for r in response["result"]["repositories"]], ["repo"])
        self.assertEqual(self.client.get.call_count, 2)

    def test_recreation_and_duplicate_identity(self):
        """Reject observable identity change and fail an ambiguous repeated ID."""
        raw = repository()
        recreated = repository(native=7)
        self.client.pages.side_effect = [iter([[raw]])]
        self.client.get.return_value = recreated
        response, status = self.invoke(request())
        self.assertEqual(status, 1)
        self.assertEqual(response["result"]["repositories"], [])
        self.client.pages.side_effect = [iter([[raw]])]
        self.client.get.return_value = repository("Other")
        response, status = self.invoke(request())
        self.assertEqual(status, 1)
        self.assertEqual(response["result"]["repositories"], [])
        self.client.pages.side_effect = [iter([[raw, repository(name="renamed")]]), iter([[]])]
        self.client.get.side_effect = [raw, raw]
        response, status = self.invoke(request())
        self.assertEqual(status, 1)
        self.assertEqual(response["outcome"], "failure")
        self.assertIsNone(response["result"])

    def test_resolve_exact_source_and_failure(self):
        """Resolve only the exact requested repository and branch."""
        raw = repository()
        document = request(operation="resolve_revision", native_id=str(_NATIVE),
                           clone_url=raw["clone_url"], branch="main")
        self.client.get.side_effect = [raw, raw, raw]
        self.client.pages.return_value = iter([[{"name": "main", "commit": {"sha": "c" * 40}}]])
        response, status = self.invoke(document)
        self.assertEqual(status, 0)
        self.assertEqual(response["result"]["revision"]["oid"], "c" * 40)
        self.client.get.side_effect = [repository(native=7)]
        response, status = self.invoke(document)
        self.assertEqual(status, 1)
        self.assertIsNone(response["result"])

    def test_nested_and_other_personal_namespaces(self):
        """Reject nested GitHub scopes and avoid public-user fallback."""
        response, status = self.invoke(request("org/team"))
        self.assertEqual(status, 1)
        self.constructor.assert_not_called()
        self.client.get.return_value = {"login": "Other", "type": "User"}
        response, status = self.invoke(request("Other"))
        self.assertEqual(status, 1)
        self.client.pages.assert_not_called()

    def test_failed_revision_is_not_empty(self):
        """A 404 or denied revision lookup cannot establish an empty repository."""
        raw = repository()
        self.client.pages.side_effect = [iter([[raw]]), GitHubClientError("not_found")]
        self.client.get.return_value = raw
        response, status = self.invoke(request())
        self.assertEqual(status, 1)
        self.assertEqual(response["result"]["repositories"][0]["source_state"], "unresolved")
        self.assertIsNone(response["result"]["repositories"][0]["revision"])
