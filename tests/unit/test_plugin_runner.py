"""Verify bounded process execution with independently installed synthetic plugins."""

import json
import os
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.credentials import CredentialGrant, OperationContext
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_protocol import ProtocolValidationError
from noctis_lorica.plugin_registry import InstanceBinding, InMemoryPluginRegistry, PluginSelectionError
from noctis_lorica.plugin_runner import (
    InvocationError, InvocationOutputLimit, InvocationTimeout, invoke_plugin,
)


class RunnerTests(unittest.TestCase):
    """Exercise real pipes, deadlines, process groups and explicit environments."""

    def setUp(self) -> None:
        """Allocate trusted synthetic installation and control directories."""
        workspace = tempfile.TemporaryDirectory(prefix="noctis-runner-")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.plugins = self.root / "plugins"
        self.install = self.plugins / "example"
        self.install.mkdir(parents=True, mode=0o700)
        self.control = self.root / "control"
        self.control.mkdir(mode=0o700)
        self.executable = self.install / "plugin"
        doc = Path(__file__).resolve().parents[2] / "doc"
        self.scan = json.loads((doc / "observation-protocol-v1.example.json").read_bytes())["scan"]
        self.forge = json.loads((doc / "forge-protocol-v1.example.json").read_bytes())["discover_repositories"]

    def _run(self, body: str, *, kind: str = "scanner", configured: bool = True,
             context_changes: dict | None = None, **overrides: object) -> dict:
        """Install and execute a fixture using actual discovery and selection.

        :param body: Trusted synthetic Python executable body.
        :param kind: Scanner or forge fixture type.
        :param configured: Whether to bind the installed implementation.
        :param context_changes: Optional mismatch in the authorized context.
        :param overrides: Explicit invocation argument overrides.
        :returns: Validated response from the real process.
        """
        pair = self.scan if kind == "scanner" else self.forge
        request = pair["request"]
        common = {key: request[key] for key in ("instance_id", "operation", "request_id")}
        scope = ({key: request["parameters"][key] for key in ("project_id", "generation_id")}
                 if kind == "scanner" else request["parameters"]["scope"])
        context = OperationContext(deployment_id="example", kind=kind, **common, **scope)
        self.executable.write_text(
            f"#!{sys.executable}\nimport json, os, sys, time\n"
            f"request = json.load(sys.stdin)\nresponse = {pair['response']!r}\n"
            f"assert request == {request!r}\n"
            "assert len(sys.argv) == 1\n"
            "assert os.getcwd().endswith('/control')\n"
            "assert 'UNRELATED_SENTINEL' not in os.environ\n" + body + "\n",
            encoding="utf-8",
        )
        self.executable.chmod(0o700)
        manifest = self.install / "plugin.json"
        manifest.write_text(json.dumps({"schema_version": 1, "id": "example", "name": "Fixture",
            "version": "1", "type": kind, "contract_version": 1, "entrypoint": "plugin",
            "capabilities": [context.operation], "requirements": {"executables": []}}), encoding="utf-8")
        manifest.chmod(0o600)
        registry = InMemoryPluginRegistry(discover_plugins([self.plugins], excluded_roots=[self.control]),
            [InstanceBinding(context.instance_id, "example", kind)] if configured else [])
        arguments = {"working_directory": self.control, "nonsecret": {"LC_ALL": "C"}, "timeout_seconds": 3}
        arguments.update(overrides)
        if kind == "forge":
            class Provider:
                """Resolve an authorized synthetic fixture credential only."""

                def resolve(self, credential_id: str, *, context: OperationContext) -> str:
                    """Return the synthetic value for this fixture's reference.

                    :param credential_id: Requested synthetic reference.
                    :param context: Authorized fixture scope.
                    :returns: Current synthetic credential.
                    :raises ValueError: Unexpected reference.
                    """
                    if credential_id != "example-reference":
                        raise ValueError("wrong reference")
                    return "synthetic-token"

            arguments.update(credential_id="example-reference", grant=CredentialGrant(context, "example-reference"),
                             provider=Provider())
        return invoke_plugin(registry, replace(context, **(context_changes or {})),
                             request, run_identity=capture_run_identity(registry, deployment_id=context.deployment_id,
                                                                        run_id="fixture-run"), **arguments)

    def test_success_and_environment(self) -> None:
        """Receive exact JSON and only the selected credential in real processes."""
        with patch.dict(os.environ, {"UNRELATED_SENTINEL": "secret", "NOCTIS_CREDENTIAL": "parent"}):
            self.assertEqual(self._run("assert 'NOCTIS_CREDENTIAL' not in os.environ\nprint(json.dumps(response))"),
                             self.scan["response"])
            self.assertEqual(self._run("assert os.environ['NOCTIS_CREDENTIAL'] == 'synthetic-token'\n"
                                       "print(json.dumps(response))", kind="forge"), self.forge["response"])

    def test_stderr_and_stdout_concurrent(self) -> None:
        """Drain diagnostic bytes without returning them or deadlocking on stdout."""
        self.assertEqual(self._run("sys.stderr.write('x' * 65536)\nprint(json.dumps(response))"), self.scan["response"])
        for body, limits in (("print('x' * 2000)", {"stdout_limit": 128}),
                             ("sys.stderr.write('x' * 2000)", {"stderr_limit": 128})):
            with self.subTest(body=body), self.assertRaises(InvocationOutputLimit):
                self._run(body, **limits)

    def test_exit_semantics(self) -> None:
        """Reject inconsistent exits and preserve valid explicit failure outcomes."""
        for body in ("print(json.dumps(response)); sys.exit(1)", "sys.exit(7)",
                     "os.kill(os.getpid(), 15)"):
            with self.subTest(body=body), self.assertRaises(InvocationError):
                self._run(body)
        failure = self._run("response.update(outcome='failure', result=None, "
                            "errors=[{'code':'operation_failed','retryable':False}]); "
                            "print(json.dumps(response)); sys.exit(1)")
        self.assertEqual(failure["outcome"], "failure")
        partial = self._run("response['result']['execution']='failed'; "
                            "response.update(outcome='partial', errors=[{'code':'incomplete','retryable':False}]); "
                            "print(json.dumps(response)); sys.exit(1)")
        self.assertEqual(partial["outcome"], "partial")

    def test_invalid_protocol(self) -> None:
        """Reject malformed, mismatched and operation-invalid output."""
        for body in ("print('not-json')", "response['request_id']='other'; print(json.dumps(response))",
                     "response['result']['analyzers']=[]; print(json.dumps(response))"):
            with self.subTest(body=body), self.assertRaises(ProtocolValidationError):
                self._run(body)

    def test_timeout_and_group_cleanup(self) -> None:
        """Bound inherited-pipe waits and stop descendants in the original group."""
        started = time.monotonic()
        with self.assertRaises(InvocationTimeout):
            self._run("child = os.fork()\nif child == 0:\n    time.sleep(30)\n    sys.exit(0)\n"
                      "open('pids', 'w').write(f'{os.getpid()} {child}')\n"
                      "print(json.dumps(response))", timeout_seconds=1)
        self.assertLess(time.monotonic() - started, 5)
        leader, child = map(int, (self.control / "pids").read_text().split())
        self.assertFalse(Path(f"/proc/{leader}").exists())
        deadline = time.monotonic() + 2
        while True:
            try:
                state = Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[0]
            except FileNotFoundError:
                break
            if state == "Z":
                break
            self.assertLess(time.monotonic(), deadline, "descendant still running")
            time.sleep(0.01)

    def test_prelaunch_checks(self) -> None:
        """Do not launch unconfigured or invalid requests or invalid limits."""
        body = "open('executed', 'w').close(); print(json.dumps(response))"
        with self.assertRaises(PluginSelectionError):
            self._run(body, configured=False)
        with self.assertRaises(InvocationError):
            self._run(body, timeout_seconds=True)
        with self.assertRaisesRegex(InvocationError, "context mismatch"):
            self._run(body, context_changes={"request_id": "different"})
        with self.assertRaisesRegex(InvocationError, "scope mismatch"):
            self._run(body, context_changes={"project_id": "33333333-3333-4333-8333-333333333333"})
        self.scan["request"]["parameters"]["expected_analyzers"] = []
        with self.assertRaises(ProtocolValidationError):
            self._run(body)
        self.assertFalse((self.control / "executed").exists())

    def test_process_with_closed_pipes(self) -> None:
        """Enforce the same deadline if a live process closes every pipe."""
        with self.assertRaises(InvocationTimeout):
            self._run("os.close(1); os.close(2); time.sleep(30)", timeout_seconds=1)

    def test_credential_disclosure_boundaries(self) -> None:
        """Discard stderr and reject known credentials in otherwise valid wire data."""
        with patch.dict(os.environ, {"UNRELATED_SENTINEL": "synthetic-unrelated"}):
            result = self._run("sys.stderr.write(os.environ['NOCTIS_CREDENTIAL'])\n"
                               "print(json.dumps(response))", kind="forge")
        self.assertEqual(result, self.forge["response"])
        self.assertNotIn("synthetic-token", json.dumps(result))
        with self.assertRaises(ProtocolValidationError) as caught:
            self._run("response['result']['repositories'][0]['native_id'] = os.environ['NOCTIS_CREDENTIAL']\n"
                      "print(json.dumps(response))", kind="forge")
        self.assertNotIn("synthetic-token", str(caught.exception))
        for configuration in ({"label": "synthetic-token"}, {"Authorization": "Bearer unknown"},
                              {"url": "https://user:unknown@host.invalid/path"}):
            self.forge["request"]["configuration"] = configuration
            with self.subTest(configuration=configuration), self.assertRaises(ProtocolValidationError) as caught:
                self._run("open('executed', 'w').close(); print(json.dumps(response))", kind="forge")
            self.assertNotIn("synthetic-token", str(caught.exception))
            self.assertFalse((self.control / "executed").exists())
