"""Verify both reference checkout wire operations with synthetic REST evidence."""

import unittest
from unittest.mock import Mock, patch

from noctis_lorica.adapters.github_forge import execute_request as github_execute
from noctis_lorica.adapters.gitea_forge import execute_request as gitea_execute
from noctis_lorica.forge_protocol import parse_forge_response
from test_github_forge import repository as github_repository, request as github_request
from test_gitea_forge import repository as gitea_repository, request as gitea_request


class ForgeCheckoutTests(unittest.TestCase):
    """Exercise exact request correlation and pre/post native identity checks."""

    def test_exact_checkout_and_recreated_repository(self) -> None:
        """Both adapters refuse changed native identity without changing the revision."""
        for module, client_name, execute, request, repository in (
            ("github_forge", "GitHubClient", github_execute, github_request, github_repository),
            ("gitea_forge", "GiteaClient", gitea_execute, gitea_request, gitea_repository),
        ):
            with self.subTest(module=module):
                item = repository()
                revision = {"algorithm": "sha1", "oid": "a" * 40}
                raw = request(operation="checkout", native_id=str(item["id"]),
                              clone_url=item["clone_url"], revision=revision,
                              workspace="/private/attempt/source")
                target = "noctis_lorica.adapters." + module
                client = Mock()
                with patch(target + "." + client_name, return_value=client), \
                        patch(target + ".GitWorkspace") as git:
                    client.get.side_effect = [item, item]
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    parsed = parse_forge_response(response, request=raw)
                    self.assertEqual(status, 0)
                    self.assertEqual(parsed["result"]["revision"], revision)
                    self.assertNotIn(b"fictional-long-credential", response)
                    git.return_value.retrieve.assert_called_once_with(
                        item["clone_url"], revision, login="Alice", credential="fictional-long-credential",
                    )
                    git.reset_mock()
                    client.get.side_effect = [repository(native=7)]
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    self.assertEqual(status, 1)
                    self.assertIsNone(parse_forge_response(response, request=raw)["result"])
                    git.assert_not_called()
                    client.get.side_effect = [item, repository(native=7)]
                    response, status = execute(raw, {"NOCTIS_CREDENTIAL": "fictional-long-credential"})
                    self.assertEqual(status, 1)
                    self.assertIsNone(parse_forge_response(response, request=raw)["result"])
                    git.return_value.retrieve.assert_called_once()
