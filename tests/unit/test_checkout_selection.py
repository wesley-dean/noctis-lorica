"""Verify current deterministic checkout-reference selection without secret retrieval."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from noctis_lorica.checkout_selection import CheckoutSelectionError, select_checkout_access
from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import SourceBinding, SourceMetadata


class CheckoutSelectionTests(unittest.TestCase):
    """Exercise explicit preference, current scope and independent authority."""

    def setUp(self) -> None:
        """Provide fictional deployment and consistent admitted observations."""
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings["enabled"] = True
        self.settings["instances"] = [{
            "id": "configured", "plugin": "synthetic", "kind": "forge", "enabled": True,
            "required_capabilities": ["discover_repositories"], "configuration": {},
            "forge_instance_id": "installation", "accounts": [
                {"id": name, "credential_id": name + "-ref", "namespaces": ["org"],
                 "include": ["*"], "exclude": []}
                for name in ("beta", "alpha", "unobserved")
            ],
        }]
        access = tuple(OperationContext(
            "example-deployment", "configured", "forge", "discover_repositories", name + "-discovery",
            forge_instance_id="installation", account_id=name, namespace="org",
        ) for name in ("alpha", "beta"))
        self.source = ConsolidatedSource(
            SourceBinding("installation", "42"), SourceMetadata("org", "repo", False),
            "https://forge.example.invalid/org/repo.git", "main", "resolved", "sha1", "a" * 40,
            False, False, access,
        )
        self.authorize = Mock(return_value=True)

    def select(self, **kwargs):
        """Select a reference with fresh effective settings and synthetic authority.

        :param kwargs: Explicit request options.
        :returns: Selected checkout reference.
        """
        return select_checkout_access(
            ForgeConfiguration(self.settings), self.source,
            request_id="checkout-attempt", authorize=self.authorize, **kwargs,
        )

    def test_order_and_explicit_override(self) -> None:
        """Use current declaration order rather than lexical discovery order."""
        selected = self.select()
        self.assertEqual(selected.context.account_id, "beta")
        self.assertEqual(selected.context.operation, "checkout")
        self.assertEqual(selected.context.native_id, "42")
        self.assertEqual(selected.credential_id, "beta-ref")
        self.assertNotIn("beta-ref", repr(selected))
        self.assertEqual(self.select(account_override="alpha").credential_id, "alpha-ref")
        accounts = self.settings["instances"][0]["accounts"]
        accounts.reverse()
        self.assertEqual(self.select().credential_id, "alpha-ref")

    def test_authorized_fallback_and_override_denial(self) -> None:
        """Consider only independently admitted candidates after an explicit denial."""
        self.authorize.side_effect = lambda context, *args: context.account_id == "alpha"
        self.assertEqual(self.select().credential_id, "alpha-ref")
        self.assertEqual([call.args[0].account_id for call in self.authorize.call_args_list],
                         ["beta", "alpha"])
        self.authorize.reset_mock()
        with self.assertRaisesRegex(CheckoutSelectionError, "^no authorized checkout reference$"):
            self.select(account_override="beta")
        self.authorize.assert_called_once()
        self.authorize.reset_mock()
        with self.assertRaises(CheckoutSelectionError):
            self.select(account_override="unobserved")
        self.authorize.assert_not_called()

    def test_removed_access_and_current_restrictions(self) -> None:
        """Never use a removed, excluded or disabled access scope."""
        accounts = self.settings["instances"][0]["accounts"]
        accounts.pop(0)
        self.assertEqual(self.select().credential_id, "alpha-ref")
        accounts[0]["exclude"] = ["org/*"]
        self.authorize.reset_mock()
        with self.assertRaises(CheckoutSelectionError):
            self.select()
        self.authorize.assert_not_called()
        accounts[0]["exclude"] = []
        self.settings["instances"][0]["enabled"] = False
        with self.assertRaises(CheckoutSelectionError):
            self.select()
        self.authorize.assert_not_called()

    def test_current_reference_and_no_authorized_fallback(self) -> None:
        """Check rotated reference declarations; never probe unobserved credentials."""
        self.settings["instances"][0]["accounts"][0]["credential_id"] = "new-ref"
        self.authorize.side_effect = lambda context, source, settings, reference: reference == "new-ref"
        self.assertEqual(self.select().credential_id, "new-ref")
        self.authorize.reset_mock()
        self.authorize.side_effect = None
        self.authorize.return_value = False
        with self.assertRaises(CheckoutSelectionError):
            self.select()
        self.assertEqual([call.args[3] for call in self.authorize.call_args_list],
                         ["new-ref", "alpha-ref"])

    def test_unavailable_authority_does_not_fallback(self) -> None:
        """Distinguish explicit denial from uncertain or malformed authority."""
        for value in (None, 1, "yes"):
            with self.subTest():
                self.authorize.reset_mock()
                self.authorize.return_value = value
                with self.assertRaises(CheckoutSelectionError):
                    self.select()
                self.authorize.assert_called_once()
        self.authorize.reset_mock()
        self.authorize.side_effect = RuntimeError("sensitive provider detail")
        with self.assertRaisesRegex(CheckoutSelectionError, "^checkout authority unavailable$"):
            self.select()
        self.authorize.assert_called_once()

    def test_invalid_observation_and_scope(self) -> None:
        """Reject unresolved revisions, mixed deployment and duplicate access evidence."""
        original = self.source
        for invalid in (
            replace(original, source_state="unresolved", revision_algorithm=None, revision_oid=None),
            replace(original, source_state="empty", revision_algorithm=None, revision_oid=None),
            replace(original, access=(replace(original.access[0], deployment_id="other"),)),
            replace(original, access=(replace(original.access[0], forge_instance_id="other"),)),
            replace(original, access=(original.access[0], original.access[0])),
        ):
            with self.subTest():
                self.source = invalid
                with self.assertRaises(CheckoutSelectionError):
                    self.select()
        self.authorize.assert_not_called()
