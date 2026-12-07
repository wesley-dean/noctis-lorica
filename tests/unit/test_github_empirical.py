"""Check selected GitHub.com empirical observations without remote I/O."""

import json
import unittest
from pathlib import Path

from noctis_lorica.credentials import OperationContext
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope

_ROOT = Path(__file__).resolve().parents[2]


class GitHubEmpiricalTests(unittest.TestCase):
    """Preserve the actual bounded observation and policy invariants."""

    def setUp(self) -> None:
        """Load the selected transcription, never a full remote response."""
        self.evidence = json.loads(
            (_ROOT / "tests/fixtures/empirical/github/observations.json").read_text(encoding="utf-8")
        )

    def test_discovery_and_checkout_correlation(self) -> None:
        """Require complete observed paging and exact repeat/checkout identity."""
        first = self.evidence["discovery"]
        repeat = self.evidence["repeat"]
        self.assertEqual((first["exit_status"], first["outcome"], first["coverage"]),
                         (0, "success", "complete"))
        self.assertEqual(first["page_evidence"], repeat["page_evidence"])
        pages = first["page_evidence"]
        self.assertEqual((pages["authentication"], pages["enumeration"], pages["reason"]),
                         ("verified", "complete", "completed"))
        self.assertEqual([page["rows"] for page in pages["pages"]], [100, 71])
        self.assertEqual(sum(page["rows"] for page in pages["pages"]), first["total_observed"])
        self.assertEqual(first["missing_targets"], [])
        self.assertIs(first["native_ids_match"], True)
        self.assertIs(repeat["exact_expected_selection"], True)
        self.assertEqual(repeat["policy_decisions"], {"not_included": 168, "allowed": 3})
        selected = {}
        for record in first["selected"]:
            validate_repository_observation(record, namespace="wesley-dean")
            self.assertEqual(record["source_state"], "resolved")
            self.assertFalse(record["private"] or record["fork"] or record["archived"])
            self.assertNotIn(record["native_id"], selected)
            selected[record["native_id"]] = record["revision"]["oid"]
        self.assertEqual(len(selected), 3)
        self.assertEqual(selected, repeat["allowed_revisions"])
        self.assertEqual(selected, {row["native_id"]: row["oid"] for row in self.evidence["checkout"]})
        self.assertEqual([row["reported_result"] for row in self.evidence["checkout"]], ["PASS"] * 3)

    def test_selected_repository_policy(self) -> None:
        """Evaluate actual selected rows and one explicitly synthetic denied control."""
        records = self.evidence["discovery"]["selected"]
        deployment = json.loads((_ROOT / "doc/deployment-v1.minimal.json").read_text(encoding="utf-8"))
        deployment["deployment_id"] = "yaoguai-mvp"
        deployment["enabled"] = True
        deployment["instances"] = [{
            "id": "github-personal", "kind": "forge", "plugin": "github",
            "enabled": True, "required_capabilities": ["discover_repositories"],
            "configuration": {}, "forge_instance_id": "github-com",
            "accounts": [{
                "id": "personal", "credential_id": "github-readonly",
                "namespaces": ["wesley-dean"],
                "include": [row["canonical_path"] for row in records], "exclude": [],
            }],
        }]
        catalog = ForgeConfiguration(deployment)
        context = OperationContext(
            "yaoguai-mvp", "github-personal", "forge", "discover_repositories",
            "empirical-policy", forge_instance_id="github-com", account_id="personal",
            namespace="wesley-dean",
        )
        for row in records:
            self.assertEqual(evaluate_repository_scope(
                catalog, context, source=SourceBinding("github-com", row["native_id"]),
                metadata=SourceMetadata(row["namespace"], row["name"], row["archived"]),
                fork=row["fork"], private=row["private"],
            ), RepositoryPolicyDecision.ALLOWED)
        self.assertEqual(evaluate_repository_scope(
            catalog, context, source=SourceBinding("github-com", "synthetic-denied"),
            metadata=SourceMetadata("wesley-dean", "synthetic-denied", False),
            fork=False, private=False,
        ), RepositoryPolicyDecision.NOT_INCLUDED)
