"""Verify content identity across actual plugin invocations and resume."""

import json
import sys
import unittest
from pathlib import Path

from noctis_lorica.credentials import OperationContext
from noctis_lorica.plugin_diagnostics import diagnose_failure
from noctis_lorica.plugin_identity import PluginIdentityError, capture_run_identity, resume_run_identity
from noctis_lorica.plugin_registry import InstanceBinding
from noctis_lorica.plugin_runner import invoke_plugin
from plugin_conformance import installed_plugin


class PluginIdentityTests(unittest.TestCase):
    """Exercise unchanged identities, drift, safe reporting and explicit new runs."""

    def setUp(self) -> None:
        """Prepare synthetic scanner request, manifest and executable bytes."""
        doc = Path(__file__).resolve().parents[2] / "doc"
        pair = json.loads((doc / "observation-protocol-v1.example.json").read_bytes())["scan"]
        self.request, self.response = pair["request"], pair["response"]
        params = self.request["parameters"]
        self.context = OperationContext("fixture", self.request["instance_id"], "scanner", "scan",
                                        self.request["request_id"], project_id=params["project_id"],
                                        generation_id=params["generation_id"])
        self.manifest = json.dumps({"schema_version": 1, "id": "fixture", "name": "Fixture", "version": "1",
                                    "type": "scanner", "contract_version": 1, "entrypoint": "plugin",
                                    "capabilities": ["scan"], "requirements": {"executables": []}}).encode()
        self.executable = (f"#!{sys.executable}\nimport json, sys\njson.load(sys.stdin)\n"
                           f"open('executed', 'w').close()\nprint(json.dumps({self.response!r}))\n").encode()
        self.binding = InstanceBinding(self.context.instance_id, "fixture", "scanner")

    def _capture(self, registry, run_id: str = "run-one"):
        """Capture a synthetic run identity from the actual fixture registry.

        :param registry: Trusted test registry.
        :param run_id: Fixture run ID.
        :returns: Resolved run identity.
        """
        return capture_run_identity(registry, deployment_id="fixture", run_id=run_id)

    def _invoke(self, fixture, registry, identity):
        """Invoke through the actual runtime identity gate.

        :param fixture: Installed fixture.
        :param registry: Trusted fixture registry.
        :param identity: Resolved run identity.
        :returns: Validated response.
        """
        return invoke_plugin(registry, self.context, self.request, run_identity=identity,
                             working_directory=fixture.control, nonsecret={}, timeout_seconds=5)

    def test_unchanged_and_resume(self) -> None:
        """Reuse the original record for repeated successful invocation and resume."""
        with installed_plugin(self.manifest, self.executable) as fixture:
            registry = fixture.registry([self.binding])
            snapshot = self._capture(registry)
            self.assertEqual(self._invoke(fixture, registry, snapshot), self.response)
            recorded = snapshot.record()
            resumed = resume_run_identity(fixture.registry([self.binding]), deployment_id="fixture",
                                          run_id="run-one", recorded=recorded)
            self.assertEqual(resumed, snapshot)
            self.assertEqual(self._invoke(fixture, registry, resumed), self.response)
            for bad in (recorded + b"\n", recorded.replace(b'"run-one"', b'"other"')):
                with self.assertRaises(PluginIdentityError):
                    resume_run_identity(registry, deployment_id="fixture", run_id="run-one", recorded=bad)

    def test_executable_drift_and_explicit_new_run(self) -> None:
        """Reject changed bytes before execution and accept an explicitly new run."""
        with installed_plugin(self.manifest, self.executable) as fixture:
            registry = fixture.registry([self.binding])
            snapshot = self._capture(registry)
            fixture.executable.write_bytes(self.executable + b"# revised\n")
            with self.assertRaises(PluginIdentityError) as error:
                self._invoke(fixture, registry, snapshot)
            self.assertFalse((fixture.control / "executed").exists())
            self.assertEqual(diagnose_failure(error.exception).code, "plugin_identity_changed")
            self.assertNotIn(str(fixture.root), str(error.exception))
            with self.assertRaises(PluginIdentityError):
                resume_run_identity(registry, deployment_id="fixture", run_id="run-one", recorded=snapshot.record())
            fresh = self._capture(fixture.registry([self.binding]), "run-two")
            self.assertNotEqual(fresh.instances, snapshot.instances)
            self.assertEqual(self._invoke(fixture, registry, fresh), self.response)

    def test_manifest_drift(self) -> None:
        """Reject even byte-only manifest changes and different declared versions."""
        with installed_plugin(self.manifest, self.executable) as fixture:
            registry = fixture.registry([self.binding])
            snapshot = self._capture(registry)
            path = fixture.installation / "plugin.json"
            path.write_bytes(self.manifest + b"\n")
            with self.assertRaises(PluginIdentityError):
                self._invoke(fixture, registry, snapshot)
            path.write_bytes(self.manifest.replace(b'"version": "1"', b'"version": "2"'))
            with self.assertRaises(PluginIdentityError):
                self._invoke(fixture, registry, snapshot)
            with self.assertRaises(PluginIdentityError):
                resume_run_identity(fixture.registry([self.binding]), deployment_id="fixture",
                                    run_id="run-one", recorded=snapshot.record())
            self.assertFalse((fixture.control / "executed").exists())

    def test_missing_unsafe_and_wrong_scope(self) -> None:
        """Fail closed for absent identity, wrong deployment and unsafe files."""
        with installed_plugin(self.manifest, self.executable) as fixture:
            registry = fixture.registry([self.binding])
            snapshot = self._capture(registry)
            for invalid in (None, capture_run_identity(registry, deployment_id="other", run_id="run-one"),
                            self._capture(fixture.registry())):
                with self.assertRaises(PluginIdentityError):
                    self._invoke(fixture, registry, invalid)
            fixture.executable.chmod(0o777)
            with self.assertRaises(PluginIdentityError):
                self._invoke(fixture, registry, snapshot)
            fixture.executable.unlink()
            with self.assertRaises(PluginIdentityError):
                self._invoke(fixture, registry, snapshot)
            fixture.executable.symlink_to("plugin.json")
            with self.assertRaises(PluginIdentityError):
                self._invoke(fixture, registry, snapshot)
            self.assertFalse((fixture.control / "executed").exists())
