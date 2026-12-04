"""Verify explicit source authorization against synthetic observations only."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.credentials import OperationContext
from noctis_lorica.deployment_schema import DeploymentSchemaError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.repository_policy import RepositoryPolicyDecision as Decision
from noctis_lorica.repository_policy import evaluate_repository_scope


class RepositoryPolicyTests(unittest.TestCase):
    """Exercise exact scopes, path globs, flags and current policy changes."""

    @staticmethod
    def settings() -> dict:
        """Return a fresh synthetic deployment with explicit account boundaries."""
        root = Path(__file__).resolve().parents[2]
        settings = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        settings["enabled"] = True
        settings["instances"] = [{
            "id": "configured-one", "kind": "forge", "plugin": "synthetic",
            "enabled": True, "required_capabilities": ["discover_repositories"],
            "configuration": {}, "forge_instance_id": "installation-one",
            "accounts": [
                {"id": "personal", "credential_id": "personal-reference",
                 "namespaces": ["Personal", "org/team"],
                 "include": ["Personal/*", "org/*/repo?"],
                 "exclude": ["Personal/secret*", "org/team/repo9"]},
                {"id": "work", "credential_id": "work-reference",
                 "namespaces": ["work"], "include": ["*"], "exclude": []},
            ],
        }]
        return settings

    @staticmethod
    def context(namespace: str = "Personal", account: str = "personal") -> OperationContext:
        """Return an exact synthetic discovery context.

        :param namespace: Requested exact namespace.
        :param account: Explicit configured account.
        :returns: Context without a selected repository native ID.
        """
        return OperationContext(
            "example-deployment", "configured-one", "forge", "discover_repositories",
            "request-1", forge_instance_id="installation-one", account_id=account,
            namespace=namespace,
        )

    def evaluate(self, settings: dict, namespace: str, name: str, *,
                 archived: bool = False, fork: bool = False, private: bool = False,
                 account: str = "personal") -> Decision:
        """Evaluate a synthetic observation using a fresh configuration snapshot.

        :param settings: Decoded deployment.
        :param namespace: Observed and requested namespace.
        :param name: Observed repository basename.
        :param archived: Observed archive attribute.
        :param fork: Observed fork attribute.
        :param private: Observed nonpublic visibility.
        :param account: Selected account identity.
        :returns: Fixed source policy decision.
        """
        return evaluate_repository_scope(
            ForgeConfiguration(settings), self.context(namespace, account),
            source=SourceBinding("installation-one", "42"),
            metadata=SourceMetadata(namespace, name, archived), fork=fork, private=private,
        )

    def test_glob_and_exact_namespace(self) -> None:
        """Exercise whole-path matching and exclusion precedence across cases."""
        cases = (
            ("Personal", "repo", "personal", Decision.ALLOWED),
            ("Personal", "secret-repo", "personal", Decision.EXCLUDED),
            ("Personal", "Secret-repo", "personal", Decision.ALLOWED),
            ("personal", "repo", "personal", Decision.SCOPE_DENIED),
            ("org/team", "repo1", "personal", Decision.ALLOWED),
            ("org/team", "repo9", "personal", Decision.EXCLUDED),
            ("org/team", "repo10", "personal", Decision.NOT_INCLUDED),
            ("org/team", "Repo1", "personal", Decision.NOT_INCLUDED),
            ("org/team/sub", "repo1", "personal", Decision.SCOPE_DENIED),
            ("work", "repo", "personal", Decision.SCOPE_DENIED),
            ("work", "repo", "work", Decision.ALLOWED),
            ("Personal", "repo", "work", Decision.SCOPE_DENIED),
        )
        for namespace, name, account, expected in cases:
            with self.subTest(namespace=namespace, name=name, account=account):
                self.assertEqual(self.evaluate(self.settings(), namespace, name,
                                               account=account), expected)

    def test_flags_and_changed_policy(self) -> None:
        """Require all observed flags to comply with current effective policy."""
        for flag, expected in (("archived", Decision.ARCHIVED), ("fork", Decision.FORK),
                               ("private", Decision.PRIVATE)):
            settings = self.settings()
            with self.subTest(flag=flag):
                self.assertEqual(self.evaluate(settings, "Personal", "repo",
                                               **{flag: True}), expected)
                key = {"archived": "include_archived", "fork": "include_forks",
                       "private": "include_private"}[flag]
                settings["policy"][key] = True
                self.assertEqual(self.evaluate(settings, "Personal", "repo",
                                               **{flag: True}), Decision.ALLOWED)
                settings["policy"][key] = False
                self.assertEqual(self.evaluate(settings, "Personal", "repo",
                                               **{flag: True}), expected)
        settings = self.settings()
        settings["instances"][0]["accounts"][0]["include"] = []
        self.assertEqual(self.evaluate(settings, "Personal", "repo"), Decision.NOT_INCLUDED)
        settings["instances"][0]["accounts"][0]["include"] = ["*"]
        settings["instances"][0]["accounts"][0]["exclude"] = ["*"]
        self.assertEqual(self.evaluate(settings, "Personal", "repo"), Decision.EXCLUDED)
        settings["enabled"] = False
        self.assertEqual(self.evaluate(settings, "Personal", "repo"), Decision.SCOPE_DENIED)

    def test_source_identity_and_unknown_flags(self) -> None:
        """Deny cross-installation, cross-repository and unknown observations."""
        catalog = ForgeConfiguration(self.settings())
        context = self.context()
        source = SourceBinding("installation-one", "42")
        metadata = SourceMetadata("Personal", "repo", False)

        def decide(ctx: OperationContext, binding: SourceBinding = source,
                   observed: SourceMetadata = metadata, fork: bool = False,
                   private: bool = False) -> Decision:
            """Evaluate with explicit test substitutions.

            :param ctx: Selected operation scope.
            :param binding: Observed source identity.
            :param observed: Observed source metadata.
            :param fork: Observed fork flag.
            :param private: Observed visibility flag.
            :returns: Fixed policy decision.
            """
            return evaluate_repository_scope(catalog, ctx, source=binding,
                                             metadata=observed, fork=fork, private=private)

        self.assertEqual(decide(context, SourceBinding("installation-two", "42")),
                         Decision.SCOPE_DENIED)
        self.assertEqual(decide(context, observed=SourceMetadata("work", "repo", False)),
                         Decision.SCOPE_DENIED)
        self.assertEqual(decide(context, fork=None), Decision.INVALID_OBSERVATION)
        self.assertEqual(decide(context, private=0), Decision.INVALID_OBSERVATION)
        resolved = replace(context, operation="resolve_revision", native_id="42")
        self.assertEqual(decide(resolved), Decision.ALLOWED)
        self.assertEqual(decide(resolved, SourceBinding("installation-one", "43")),
                         Decision.SCOPE_DENIED)

    def test_invalid_patterns(self) -> None:
        """Reject unsupported syntax in inclusions and exclusions before matching."""
        for field in ("include", "exclude"):
            for pattern in ("org/[a-z]", "org/[", "org/../*", "/org/*", "org//repo",
                            "org/repo/", "", r"org/\*"):
                settings = self.settings()
                settings["instances"][0]["accounts"][0][field] = [pattern]
                with self.subTest(field=field, pattern=pattern):
                    with self.assertRaises(DeploymentSchemaError):
                        ForgeConfiguration(settings)
