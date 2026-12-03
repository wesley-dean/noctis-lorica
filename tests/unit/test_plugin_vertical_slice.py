"""Demonstrate independently installed synthetic plugins through actual runtime ports."""

import hashlib
import json
import os
import shutil
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.credentials import CredentialGrant, OperationContext
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_manifest import ManifestCompatibilityError
from noctis_lorica.plugin_registry import InstanceBinding, InMemoryPluginRegistry
from noctis_lorica.plugin_runner import invoke_plugin
from plugin_conformance import SYNTHETIC_CREDENTIAL, installed_plugin

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "plugins"
_CAPABILITIES = {"forge": ["discover_repositories", "resolve_revision", "checkout"],
                 "scanner": ["scan"], "consumer": ["consume_sarif"]}


class SyntheticProvider:
    """Return only the test credential for the exact fixture attempt."""

    def __init__(self, context: OperationContext) -> None:
        """Bind this fake provider to one synthetic operation.

        :param context: Exact synthetic context.
        """
        self.context = context

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Return a fictional value if scope and reference match.

        :param credential_id: Synthetic reference.
        :param context: Requested scope.
        :returns: Synthetic credential or None.
        """
        return SYNTHETIC_CREDENTIAL if credential_id == "fixture-reference" and context == self.context else None


def _manifest(kind: str, plugin_id: str, *, version: int = 1) -> bytes:
    """Create a fixture manifest independent of the core registry.

    :param kind: Fixture kind.
    :param plugin_id: Arbitrary implementation ID.
    :param version: Contract version, including incompatible fixtures.
    :returns: Literal JSON bytes.
    """
    return json.dumps({"schema_version": 1, "id": plugin_id, "name": "Synthetic " + kind,
                       "version": "1", "type": kind, "contract_version": version,
                       "entrypoint": "plugin", "capabilities": _CAPABILITIES[kind],
                       "requirements": {"executables": []}}).encode("utf-8")


def _executable(kind: str) -> bytes:
    """Use the test interpreter explicitly without importing the core in the child.

    :param kind: Fixture executable name.
    :returns: Standalone executable bytes with a pinned test interpreter path.
    """
    source = (_FIXTURES / (kind + ".py")).read_bytes()
    return ("#!" + sys.executable + "\n").encode("utf-8") + source.split(b"\n", 1)[1]


class PluginVerticalSliceTests(unittest.TestCase):
    """Exercise a complete fictional observation and import with unknown IDs."""

    def test_unknown_plugins(self) -> None:
        """Discover multiple unknown implementations and pass actual fixture files between them."""
        for suffix in ("first", "replacement"):
            with self.subTest(suffix=suffix), ExitStack() as stack:
                fixtures = {kind: stack.enter_context(installed_plugin(
                    _manifest(kind, suffix + "-" + kind), _executable(kind))) for kind in _CAPABILITIES}
                observations = discover_plugins([f.search_root for f in fixtures.values()],
                                                excluded_roots=[f.control for f in fixtures.values()])
                registry = InMemoryPluginRegistry(observations, [InstanceBinding(
                    kind + "-instance", suffix + "-" + kind, kind) for kind in fixtures])
                self.assertEqual({r.manifest.plugin_id for r in registry.inventory()},
                                 {suffix + "-" + kind for kind in fixtures})
                self._exercise(registry, fixtures)
            self.assertTrue(all(not f.root.exists() for f in fixtures.values()))

    def _exercise(self, registry: InMemoryPluginRegistry, fixtures: dict) -> None:
        """Execute the fictional phases with dynamically propagated evidence.

        :param registry: Registry of discovered fixture implementations.
        :param fixtures: Private temporary installations and work directories.
        """
        run_identity = capture_run_identity(registry, deployment_id="fixture-deployment", run_id="fixture-run")

        def run(kind: str, operation: str, params: dict, scope: dict, sequence: int) -> dict:
            """Invoke one selected fixture through the actual runtime adapter.

            :param kind: Selected configured kind.
            :param operation: Declared operation.
            :param params: Synthetic request parameters.
            :param scope: Corresponding synthetic authorization scope.
            :param sequence: Unique attempt number within the test.
            :returns: Validated successful result.
            """
            context = OperationContext("fixture-deployment", kind + "-instance", kind,
                                       operation, f"attempt-{sequence}", **scope)
            request = {"contract_version": 1, "request_id": context.request_id,
                       "instance_id": context.instance_id, "operation": operation,
                       "configuration": {}, "parameters": params}
            auth = {} if kind == "scanner" else {"credential_id": "fixture-reference",
                   "grant": CredentialGrant(context, "fixture-reference"), "provider": SyntheticProvider(context)}
            with patch.dict(os.environ, {"NOCTIS_CREDENTIAL": "parent", "UNRELATED_SENTINEL": "parent"}):
                response = invoke_plugin(registry, context, request, run_identity=run_identity,
                                         working_directory=fixtures[kind].control,
                                         nonsecret={"LC_ALL": "C"}, timeout_seconds=5, **auth)
            self.assertEqual(response["outcome"], "success")
            return response["result"]

        scope = {"forge_instance_id": "fixture-forge", "account_id": "fixture-account", "namespace": "group"}
        discovered = run("forge", "discover_repositories", {"scope": scope}, scope, 1)
        self.assertEqual(discovered["coverage"], "complete")
        repo = discovered["repositories"][0]
        repo_scope = dict(scope, native_id=repo["native_id"])
        common = {"scope": scope, "native_id": repo["native_id"], "clone_url": repo["clone_url"]}
        resolved = run("forge", "resolve_revision", dict(common, branch=repo["default_branch"]), repo_scope, 2)
        source = fixtures["forge"].control / "source"
        source.mkdir()
        checked = run("forge", "checkout", dict(common, revision=resolved["revision"], workspace=str(source)), repo_scope, 3)
        identity = {"project_id": "11111111-1111-4111-8111-111111111111",
                    "generation_id": "22222222-2222-4222-8222-222222222222", "revision": checked["revision"]}
        project_scope = {key: identity[key] for key in ("project_id", "generation_id")}
        output = fixtures["scanner"].control / "output"
        output.mkdir()
        scanned = run("scanner", "scan", dict(identity, source_workspace=checked["workspace"],
                      output_root=str(output), configuration_digest="c" * 64,
                      expected_analyzers=["FIXTURE_ANALYZER"]), project_scope, 4)
        self.assertEqual(scanned["analyzers"][0]["findings_count"], 0)
        # Simulate publication in a test-owned tree, not production persistence.
        published = fixtures["consumer"].control / "published"
        shutil.copytree(output, published)
        self.assertEqual((published / "auxiliary.txt").read_bytes(), (output / "auxiliary.txt").read_bytes())
        shutil.rmtree(source)
        shutil.rmtree(output)
        reference = scanned["artifacts"][0]
        artifact = {"path": reference["path"], "role": reference["role"],
                    "sha256": hashlib.sha256((published / reference["path"]).read_bytes()).hexdigest()}
        stream = {"scanner_instance_id": "scanner-instance", "analyzer_id": reference["analyzer_id"]}
        consumed = run("consumer", "consume_sarif", dict(identity, **stream, artifact=artifact,
                       artifact_root=str(published), source_workspace=None,
                       bindings={"project": None, "context": None, "stream": None}), dict(project_scope, **stream), 5)
        self.assertEqual(consumed["status"], "confirmed")
        self.assertEqual(consumed["bindings"], {"project": "fixture-product", "context": "fixture-engagement", "stream": "fixture-test"})
        self.assertEqual(consumed["artifact"], artifact)

    def test_incompatible_contract(self) -> None:
        """Reject an unknown implementation with an incompatible contract before launch."""
        with installed_plugin(_manifest("forge", "incompatible-fixture", version=2), _executable("forge")) as fixture:
            with self.assertRaises(ManifestCompatibilityError):
                fixture.registry()
        self.assertFalse(fixture.root.exists())
