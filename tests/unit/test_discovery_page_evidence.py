"""Verify negotiated page traces through both reference wire adapters."""

import json
import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.github_client import GitHubClientError
from noctis_lorica.adapters.gitea_client import GiteaClientError
from noctis_lorica.adapters.github_forge import execute_request as github_execute
from noctis_lorica.adapters.gitea_forge import execute_request as gitea_execute
from noctis_lorica.forge_protocol import parse_forge_response
from test_github_forge import request as github_request, repository as github_repository
from test_gitea_forge import request as gitea_request, repository as gitea_repository


class DiscoveryPageEvidenceTests(unittest.TestCase):
    """Exercise real wire validation with bounded synthetic client iterators."""

    def test_complete_empty_and_failed_next_page(self) -> None:
        """Retain truthful page positions and distinguish complete empty coverage."""
        for module, execute, request, error, repository in (
            ("github_forge", github_execute, github_request, GitHubClientError, github_repository),
            ("gitea_forge", gitea_execute, gitea_request, GiteaClientError, gitea_repository),
        ):
            with self.subTest(module=module):
                document = json.loads(request())
                document["parameters"]["coverage_detail"] = "pages-v1"
                raw = json.dumps(document).encode()
                client = Mock()
                name = "GitHubClient" if module == "github_forge" else "GiteaClient"
                with patch("noctis_lorica.adapters." + module + "." + name, return_value=client):
                    client.pages.return_value = iter([[]])
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    result = parse_forge_response(response, request=raw)["result"]
                    self.assertEqual(status, 0)
                    self.assertEqual(result["page_evidence"]["enumeration"], "complete")
                    self.assertEqual(result["page_evidence"]["pages"][0]["rows"], 0)

                    item = repository(branch=None) if module == "github_forge" else repository(branch=None, empty=True)

                    def partial():
                        """Simulate a received page followed by a rate-limited request."""
                        yield [item]
                        raise error("rate_limited")

                    client.get.return_value = item
                    client.pages.side_effect = [partial(), iter([[]])] if module == "github_forge" else [partial()]
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    result = parse_forge_response(response, request=raw)["result"]
                    self.assertEqual(status, 1)
                    self.assertEqual(result["coverage"], "partial")
                    self.assertEqual(len(result["repositories"]), 1)
                    self.assertEqual(result["page_evidence"]["pages"][0]["rows"], 1)
                    self.assertEqual(result["page_evidence"]["reason"], "rate_limited")
                    self.assertEqual(result["page_evidence"]["pages"][-1],
                                     {"number": 2, "outcome": "failed", "rows": None,
                                      "reason": "rate_limited"})
                    client.authenticate.side_effect = error("unauthenticated")
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    result = parse_forge_response(response, request=raw)["result"]
                    self.assertEqual(status, 1)
                    self.assertEqual(result["page_evidence"]["authentication"], "failed")
                    self.assertEqual(result["page_evidence"]["enumeration"], "not_started")
                    self.assertEqual(result["page_evidence"]["pages"], [])
