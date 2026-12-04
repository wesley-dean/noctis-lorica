"""Exercise independent multi-forge dispatch through real synthetic subprocesses."""

import json
import os
import sys
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.credentials import CredentialGrant
from noctis_lorica.discovery_dispatch import DiscoveryDispatchError, dispatch_discovery
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding
from noctis_lorica.plugin_runner import InvocationCleanupError
from plugin_conformance import installed_plugin


def _manifest(plugin_id: str) -> bytes:
    """Build a synthetic manifest with an arbitrary implementation identifier.

    :param plugin_id: Fictional plugin identifier.
    :returns: Encoded manifest.
    """
    return json.dumps({
        "schema_version": 1, "id": plugin_id, "name": "Synthetic forge",
        "version": "1", "type": "forge", "contract_version": 1,
        "entrypoint": "plugin", "capabilities": ["discover_repositories"] + (
            ["discovery_pages_v1"] if plugin_id == "first" else []),
        "requirements": {"executables": []},
    }).encode()


def _executable(plugin_id: str) -> bytes:
    """Build a standalone trusted fixture that verifies exact credential isolation.

    :param plugin_id: Fictional implementation identifier.
    :returns: Executable script bytes using the current test interpreter.
    """
    return ("#!" + sys.executable + "\n" + """
import json
import os
import sys

request = json.load(sys.stdin)
scope = request["parameters"]["scope"]
expected = "synthetic-value-" + request["instance_id"] + "-" + scope["account_id"]
assert os.environ["NOCTIS_CREDENTIAL"] == expected
assert "UNRELATED_SENTINEL" not in os.environ
assert expected not in json.dumps(request)
assert request["configuration"] == {}
assert request["operation"] == "discover_repositories"
assert request["instance_id"].startswith(PLUGIN_ID + "-")
detailed = request["parameters"].get("coverage_detail") == "pages-v1"
assert detailed == (PLUGIN_ID == "first")
if scope["namespace"] == "broken":
    if not detailed:
        sys.exit(2)
    response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    result = {"scope": scope, "coverage": "partial", "repositories": [],
              "page_evidence": {"authentication": "failed", "enumeration": "not_started",
                                "reason": "authentication_failed", "pages": []}}
    print(json.dumps(dict(response, outcome="partial", result=result,
                          errors=[{"code": "unauthorized", "retryable": False}])))
    sys.exit(1)
row = {
    "native_id": "42", "namespace": scope["namespace"], "name": "repo",
    "canonical_path": scope["namespace"] + "/repo",
    "clone_url": "https://forge.example.invalid/" + scope["namespace"] + "/repo.git",
    "default_branch": "main", "source_state": "resolved",
    "revision": {"algorithm": "sha1", "oid": "a" * 40},
    "archived": False, "fork": False, "private": True,
}
partial = scope["namespace"] == "partial"
response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
rows = [] if scope["namespace"] == "empty" else [row]
result = {"scope": scope, "coverage": "partial" if partial else "complete", "repositories": rows}
if detailed:
    pages = [{"number": 1, "outcome": "received", "rows": len(rows), "reason": "completed"}]
    if partial:
        pages.append({"number": 2, "outcome": "failed", "rows": None, "reason": "rate_limited"})
    result["page_evidence"] = {
        "authentication": "verified", "enumeration": "incomplete" if partial else "complete",
        "reason": "rate_limited" if partial else "completed", "pages": pages,
    }
print(json.dumps(dict(response, outcome="partial" if partial else "success", result=result,
    errors=[{"code": "incomplete", "retryable": False}] if partial else [])))
sys.exit(1 if partial else 0)
""".replace("PLUGIN_ID", repr(plugin_id))).encode()


class DiscoveryDispatchTests(unittest.TestCase):
    """Validate explicit dispatch, failure isolation and shared failure boundaries."""

    def setUp(self) -> None:
        """Install two fictional implementations and configure independent accounts."""
        stack = ExitStack()
        self.addCleanup(stack.close)
        fixtures = [stack.enter_context(installed_plugin(_manifest(name), _executable(name)))
                    for name in ("first", "second")]
        self.working = fixtures[0].control
        document = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(document.read_bytes())
        self.settings["enabled"] = True
        self.settings["policy"]["include_private"] = True
        for plugin, number in (("first", "one"), ("first", "two"), ("second", "one"), ("second", "off")):
            instance = plugin + "-" + number
            self.settings["instances"].append({
                "id": instance, "plugin": plugin, "kind": "forge", "enabled": number != "off",
                "required_capabilities": ["discover_repositories"], "configuration": {},
                "forge_instance_id": "installation-" + instance, "timeout_seconds": 5,
                "accounts": [
                    {"id": name, "credential_id": instance + "-" + name,
                     "namespaces": namespaces, "include": ["*"], "exclude": []}
                    for name, namespaces in (("personal", ["org", "broken"]), ("work", ["partial"]))
                ],
            })
        observations = discover_plugins([item.search_root for item in fixtures],
                                        excluded_roots=[item.control for item in fixtures])
        self.registry = InMemoryPluginRegistry(observations, [
            InstanceBinding(item["id"], item["plugin"], "forge")
            for item in self.settings["instances"] if item["enabled"]
        ])
        self.identity = capture_run_identity(self.registry, deployment_id="example-deployment", run_id="test-run")
        self.provider = Mock()
        self.provider.resolve.side_effect = self.resolve
        self.authorize = Mock(side_effect=lambda context, request, ref: CredentialGrant(context, ref))
        self.authorize_observation = Mock(return_value=True)

    @staticmethod
    def resolve(credential_id: str, *, context) -> str | None:
        """Provide only the exact synthetic per-account value.

        :param credential_id: Explicit requested reference.
        :param context: Exact scoped attempt.
        :returns: Fictional credential, or None on mismatch.
        """
        expected = context.instance_id + "-" + context.account_id
        return "synthetic-value-" + expected if credential_id == expected else None

    def dispatch(self):
        """Run the real dispatcher with trusted synthetic collaborators.

        :returns: Scoped dispatch results.
        """
        return dispatch_discovery(
            ForgeConfiguration(self.settings), self.registry, run_identity=self.identity,
            working_directory=self.working, nonsecret={"LC_ALL": "C"},
            provider=self.provider, authorize=self.authorize,
            authorize_observation=self.authorize_observation,
        )

    def test_independent_attempts_and_partial_results(self) -> None:
        """Continue after localized failure with exact credentials and distinct scopes."""
        with patch.dict(os.environ, {"NOCTIS_CREDENTIAL": "ambient-value", "UNRELATED_SENTINEL": "ambient"}):
            result = self.dispatch()
        self.assertEqual(len(result.attempts), 12)
        self.assertEqual([item.outcome for item in result.attempts],
                         ["success", "failure", "partial"] * 3 + ["excluded"] * 3)
        self.assertFalse(result.complete)
        self.assertEqual(self.authorize.call_count, 9)
        self.assertEqual(self.provider.resolve.call_count, 9)
        self.assertEqual(len({item.context.request_id for item in result.attempts}), 12)
        valid = [item for item in result.attempts if item.repositories]
        self.assertEqual(len(valid), 6)
        self.assertEqual({item.repositories[0]["native_id"] for item in valid}, {"42"})
        self.assertEqual(len({item.context.forge_instance_id for item in valid}), 3)
        for item in result.attempts:
            self.assertNotIn("synthetic-value", repr(item))
        self.assertEqual(result.attempts[1].repositories, ())

    def test_denied_or_mismatched_grant(self) -> None:
        """Never resolve credentials for unauthorized or inconsistent grants."""
        self.authorize.side_effect = lambda context, request, ref: (
            None if context.account_id == "personal" else CredentialGrant(context, "wrong-reference")
        )
        result = self.dispatch()
        self.assertFalse(result.complete)
        self.assertEqual([item.reason for item in result.attempts],
                         ["authorization_denied"] * 9 + ["instance_disabled"] * 3)
        self.provider.resolve.assert_not_called()

    def test_shared_failure_stops(self) -> None:
        """Stop on shared cleanup failure or mismatched deployment identity."""
        with patch("noctis_lorica.discovery_dispatch.invoke_plugin",
                   side_effect=InvocationCleanupError("synthetic cleanup failure")) as invoke:
            with self.assertRaises(InvocationCleanupError):
                self.dispatch()
            invoke.assert_called_once()
        self.identity = replace(self.identity, deployment_id="another")
        self.authorize.reset_mock()
        with self.assertRaises(DiscoveryDispatchError):
            self.dispatch()
        self.authorize.assert_not_called()

    def test_complete_and_disabled(self) -> None:
        """Distinguish successful enabled attempts from configured exclusions."""
        for item in self.settings["instances"]:
            for account in item["accounts"]:
                account["namespaces"] = ["org"]
        result = self.dispatch()
        self.assertTrue(result.complete)
        self.assertEqual([item.outcome for item in result.attempts],
                         ["success"] * 6 + ["excluded"] * 2)
        self.settings["enabled"] = False
        self.authorize.reset_mock()
        result = self.dispatch()
        self.assertTrue(result.complete)
        self.assertTrue(all(item.outcome == "excluded" for item in result.attempts))
        self.authorize.assert_not_called()


    def test_prequery_exclusions_and_scope_boundaries(self) -> None:
        """Skip wholly excluded namespaces before any grant or plugin call."""
        for instance in self.settings["instances"]:
            instance["accounts"][0]["exclude"] = ["broken/*"]
            instance["accounts"][1]["include"] = []
        result = self.dispatch()
        self.assertTrue(result.complete)
        self.assertEqual([item.reason for item in result.attempts],
                         ["completed", "namespace_excluded", "namespace_not_included"] * 3
                         + ["instance_disabled"] * 3)
        self.assertEqual(self.provider.resolve.call_count, 3)
        self.assertEqual({call.kwargs["context"].namespace
                          for call in self.provider.resolve.call_args_list}, {"org"})
        self.assertEqual({call.args[0].namespace for call in self.authorize.call_args_list}, {"org"})
        self.assertEqual(self.authorize_observation.call_count, 3)

    def test_repository_exclusions_and_partial_coverage(self) -> None:
        """Keep policy skips distinct from failure and omit all rejected row details."""
        self.settings["policy"]["include_private"] = False
        self.settings["instances"][0]["accounts"][0]["exclude"] = ["org/repo"]
        result = self.dispatch()
        self.assertFalse(result.complete)
        first, failed, partial = result.attempts[:3]
        self.assertEqual(first.outcome, "success")
        self.assertEqual(first.repositories, ())
        self.assertEqual([(item.reason, item.count) for item in first.exclusions],
                         [("excluded", 1)])
        self.assertEqual(failed.outcome, "failure")
        self.assertEqual(partial.outcome, "partial")
        self.assertEqual(partial.repositories, ())
        self.assertEqual([(item.reason, item.count) for item in partial.exclusions],
                         [("private", 1)])
        self.assertTrue(all(not item.repositories for item in result.attempts))
        self.authorize_observation.assert_not_called()
        self.assertNotIn("repo.git", repr(first.exclusions))

    def test_independent_retention_denial_is_incomplete(self) -> None:
        """Do not retain row metadata on denied or non-Boolean authority."""
        self.authorize_observation.side_effect = lambda context, row: (
            False if context.account_id == "personal" else 1
        )
        result = self.dispatch()
        self.assertFalse(result.complete)
        self.assertTrue(all(not item.repositories for item in result.attempts))
        self.assertEqual(result.attempts[0].outcome, "partial")
        self.assertEqual(result.attempts[0].exclusions[0].reason, "retention_denied")
        self.assertEqual(result.attempts[2].exclusions[0].reason, "retention_denied")
        self.assertEqual(self.authorize_observation.call_count, 6)

    def test_authorizer_cannot_mutate_admitted_rows(self) -> None:
        """Give the retention collaborator an independent row copy."""
        def authorize(context, row):
            """Alter the copy without changing the trusted result."""
            row["name"] = "altered"
            return True

        self.authorize_observation.side_effect = authorize
        result = self.dispatch()
        self.assertEqual(result.attempts[0].repositories[0]["name"], "repo")


    def test_scope_coverage_missing_and_complete_empty(self) -> None:
        """Distinguish missing attempts, successful empty scopes and incomplete work."""
        from noctis_lorica.discovery_coverage import summarize_discovery_coverage
        from noctis_lorica.discovery_dispatch import DiscoveryDispatch

        result = self.dispatch()
        summary = summarize_discovery_coverage(ForgeConfiguration(self.settings), result)
        self.assertFalse(summary.complete)
        self.assertEqual([scope.status for account in summary.accounts for scope in account.namespaces],
                         ["complete", "failed", "partial"] * 3 + ["excluded"] * 3)
        self.assertEqual(summary.accounts[0].namespaces[0].page_evidence.pages[0].rows, 1)
        self.assertEqual(summary.accounts[0].namespaces[1].page_evidence.authentication, "failed")
        self.assertEqual(summary.accounts[0].namespaces[1].error_codes, ("unauthorized",))
        self.assertEqual(summary.accounts[1].namespaces[0].page_evidence.pages[1].reason, "rate_limited")
        self.assertIsNone(summary.accounts[4].namespaces[0].page_evidence)
        self.assertEqual(len(result.attempts[0].repositories), 1)
        self.assertEqual(len(result.attempts[2].repositories), 1)
        self.settings["instances"][0]["accounts"][0]["namespaces"] = ["empty", "broken"]
        result = self.dispatch()
        summary = summarize_discovery_coverage(
            ForgeConfiguration(self.settings), DiscoveryDispatch((result.attempts[0],)))
        self.assertEqual(summary.accounts[0].namespaces[0].status, "complete_empty")
        self.assertEqual(summary.accounts[0].namespaces[0].page_evidence.pages[0].rows, 0)
        self.assertEqual(summary.accounts[0].namespaces[1].status, "missing")
        self.assertFalse(summary.complete)
