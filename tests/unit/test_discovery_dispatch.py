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
        "entrypoint": "plugin", "capabilities": ["discover_repositories"],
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
if scope["namespace"] == "broken":
    sys.exit(2)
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
print(json.dumps(dict(response, outcome="partial" if partial else "success",
    result={"scope": scope, "coverage": "partial" if partial else "complete", "repositories": [row]},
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
