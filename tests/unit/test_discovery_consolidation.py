"""Verify deterministic grouping of independently admitted normalized observations."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_consolidation import ConsolidationError, consolidate_discovery
from noctis_lorica.discovery_dispatch import DiscoveryAttempt, DiscoveryDispatch
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import SourceBinding


def _row(native="42", name="repo", namespace="org", **changes):
    """Return synthetic normalized repository evidence with explicit attributes."""
    return dict({
        "native_id": native, "namespace": namespace, "name": name,
        "canonical_path": namespace + "/" + name,
        "clone_url": "https://forge.example.invalid/" + namespace + "/" + name + ".git",
        "default_branch": "main", "source_state": "resolved",
        "revision": {"algorithm": "sha1", "oid": "a" * 40},
        "archived": False, "fork": False, "private": False,
    }, **changes)


class DiscoveryConsolidationTests(unittest.TestCase):
    """Exercise pure consolidation without credential or registry side effects."""

    def setUp(self) -> None:
        """Configure two installations, overlapping accounts and exact namespaces."""
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings["enabled"] = True
        self.settings["instances"] = [
            {
                "id": instance, "plugin": "synthetic", "kind": "forge", "enabled": True,
                "required_capabilities": ["discover_repositories"], "configuration": {},
                "forge_instance_id": installation,
                "accounts": [
                    {"id": account, "credential_id": account + "-ref",
                     "namespaces": ["org", "other"], "include": ["*"], "exclude": []}
                    for account in ("alpha", "beta")
                ],
            }
            for instance, installation in (("first", "forge-one"), ("second", "forge-two"))
        ]

    def attempt(self, account="alpha", instance="first", namespace="org",
                rows=None, outcome="success"):
        """Construct one independently admitted synthetic attempt."""
        installation = "forge-one" if instance == "first" else "forge-two"
        context = OperationContext(
            "example-deployment", instance, "forge", "discover_repositories",
            "-".join((instance, account, namespace)),
            forge_instance_id=installation, account_id=account, namespace=namespace,
        )
        return DiscoveryAttempt(context, outcome, "fixture", tuple([_row()] if rows is None else rows))

    def consolidate(self, *attempts):
        """Invoke the pure boundary with a fresh configuration snapshot."""
        return consolidate_discovery(ForgeConfiguration(self.settings), DiscoveryDispatch(attempts))

    def test_overlapping_accounts_and_distinct_installations(self) -> None:
        """Deduplicate exact stable identities, independent of traversal order."""
        first, second, third = self.attempt(), self.attempt("beta"), self.attempt(instance="second")
        result = self.consolidate(third, second, first)
        self.assertTrue(result.complete)
        self.assertEqual(result, self.consolidate(first, second, third))
        self.assertEqual([item.source for item in result.sources],
                         [SourceBinding("forge-one", "42"), SourceBinding("forge-two", "42")])
        self.assertEqual(result.sources[0].access, (first.context, second.context))
        self.assertEqual(result.sources[1].access, (third.context,))
        self.assertEqual(result.sources[0].observation(), _row())
        first.repositories[0]["revision"]["oid"] = "b" * 40
        self.assertEqual(result.sources[0].revision_oid, "a" * 40)
        copy = result.sources[0].observation()
        copy["revision"]["oid"] = "c" * 40
        self.assertEqual(result.sources[0].revision_oid, "a" * 40)

    def test_conflicts_withhold_only_affected_identity(self) -> None:
        """Do not choose arbitrary metadata, branch or revision on disagreement."""
        independent = _row("43", "independent")
        first = self.attempt(rows=[_row(), independent])
        for changed in (
            _row(name="renamed"),
            _row(namespace="other"),
            _row(revision={"algorithm": "sha1", "oid": "b" * 40}),
            _row(source_state="unresolved", revision=None),
            _row(default_branch="develop"),
            _row(clone_url="https://another.example.invalid/org/repo.git"),
        ):
            with self.subTest():
                second = self.attempt("beta", namespace=changed["namespace"], rows=[changed])
                result = self.consolidate(first, second)
                self.assertEqual(result, self.consolidate(second, first))
                self.assertFalse(result.complete)
                self.assertEqual([item.source.native_id for item in result.sources], ["43"])
                self.assertEqual(result.conflicts[0].source, SourceBinding("forge-one", "42"))
                self.assertEqual(result.conflicts[0].reason, "conflicting_observations")

    def test_revoked_access_reference_not_admitted(self) -> None:
        """Do not merge access that current declared policy has denied."""
        first, second = self.attempt(), self.attempt("beta")
        self.settings["instances"][0]["accounts"][1]["include"] = []
        result = self.consolidate(first, second)
        self.assertFalse(result.complete)
        self.assertEqual(result.sources[0].access, (first.context,))
        self.assertEqual([(item.reason, item.count) for item in result.rejected], [("not_included", 1)])
        self.assertFalse(result.conflicts)
        self.assertNotIn("repo", repr(result.rejected))

    def test_rename_and_recreated_path_remain_distinct(self) -> None:
        """Use native identity rather than matching or historical path names."""
        result = self.consolidate(self.attempt(rows=[_row(name="renamed"), _row("99")]))
        self.assertTrue(result.complete)
        self.assertEqual([item.metadata.name for item in result.sources], ["renamed", "repo"])

    def test_partial_and_invalid_observations(self) -> None:
        """Preserve incomplete outcome even when independent rows survive."""
        first = self.attempt(outcome="partial")
        second = self.attempt("beta", rows=[_row("43", "bad", private=None)])
        result = self.consolidate(first, second)
        self.assertFalse(result.complete)
        self.assertFalse(result.dispatch_complete)
        self.assertEqual(len(result.sources), 1)
        self.assertEqual(result.rejected[0].reason, "invalid_observation")
        self.assertEqual(result.rejected[0].count, 1)

    def test_shared_invalid_dispatch_and_duplicate_rows(self) -> None:
        """Reject mixed attempts and withhold duplicate source rows."""
        first = self.attempt()
        for invalid in (
            replace(first, context=replace(first.context, deployment_id="another")),
            replace(first, outcome="excluded"),
            replace(first, outcome="failure"),
        ):
            with self.subTest(), self.assertRaises(ConsolidationError):
                self.consolidate(invalid)
        with self.assertRaises(ConsolidationError):
            self.consolidate(first, replace(first, context=replace(first.context, request_id="another")))
        result = self.consolidate(replace(first, repositories=(_row(), _row())))
        self.assertFalse(result.complete)
        self.assertEqual(result.sources, ())
        self.assertEqual(len(result.conflicts), 1)
