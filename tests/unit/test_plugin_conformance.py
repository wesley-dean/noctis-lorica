"""Exercise the reusable conformance fixture through real offline execution."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.credentials import OperationContext
from noctis_lorica.plugin_manifest import ManifestCompatibilityError, ManifestValidationError
from noctis_lorica.plugin_protocol import ProtocolValidationError
from noctis_lorica.plugin_registry import PluginSelectionError
from noctis_lorica.plugin_runner import InvocationOutputLimit
from plugin_conformance import SYNTHETIC_CREDENTIAL, installed_plugin


class ConformanceTests(unittest.TestCase):
    """Check compatibility, real invocation, failure diagnostics and cleanup."""

    def setUp(self) -> None:
        """Load the synthetic scanner and forge examples from the checkout."""
        doc = Path(__file__).resolve().parents[2] / "doc"
        self.scan = json.loads((doc / "observation-protocol-v1.example.json").read_bytes())["scan"]
        self.forge = json.loads((doc / "forge-protocol-v1.example.json").read_bytes())["discover_repositories"]

    def _manifest(self, kind: str, operation: str, **changes: object) -> bytes:
        """Produce a literal synthetic manifest with a previously unknown ID.

        :param kind: Plugin kind.
        :param operation: Declared capability.
        :param changes: Test-only manifest overrides.
        :returns: Synthetic manifest bytes.
        """
        value = {"schema_version": 1, "id": "unknown-conformance-plugin", "name": "Fixture",
                 "version": "1", "type": kind, "contract_version": 1,
                 "entrypoint": "bin/plugin", "capabilities": [operation],
                 "requirements": {"executables": []}}
        value.update(changes)
        return json.dumps(value).encode("utf-8")

    def _context(self, kind: str, request: dict) -> OperationContext:
        """Build a synthetic authorized context from fixture data.

        :param kind: Synthetic plugin kind.
        :param request: Known valid synthetic request.
        :returns: Context for the fixture attempt only.
        """
        params = request["parameters"]
        scope = params["scope"] if kind == "forge" else {
            key: params[key] for key in ("project_id", "generation_id")}
        return OperationContext("conformance", request["instance_id"], kind,
                                request["operation"], request["request_id"], **scope)

    def _executable(self, pair: dict, body: str) -> bytes:
        """Construct trusted synthetic executable bytes, never real plugin code.

        :param pair: Published synthetic request and response pair.
        :param body: Test-owned executable statements.
        :returns: Python script bytes with an explicit interpreter.
        """
        return (f"#!{sys.executable}\nimport json, os, sys\n"
                f"assert json.load(sys.stdin) == {pair['request']!r}\n"
                f"response = {pair['response']!r}\n" + body + "\n").encode("utf-8")

    def test_compatible_scanner_and_cleanup(self) -> None:
        """Inspect inert metadata, execute the fixture, and remove its tree."""
        manifest = self._manifest("scanner", "scan")
        executable = self._executable(self.scan, "assert 'NOCTIS_CREDENTIAL' not in os.environ\n"
                                      "assert 'UNRELATED_SENTINEL' not in os.environ\n"
                                      "open('executed', 'w').close()\nprint(json.dumps(response))")
        with patch.dict(os.environ, {"NOCTIS_CREDENTIAL": "parent", "UNRELATED_SENTINEL": "parent"}):
            with installed_plugin(manifest, executable, entrypoint="bin/plugin") as fixture:
                self.assertEqual(fixture.executable.read_bytes(), executable)
                self.assertEqual(fixture.registry().inventory()[0].manifest.plugin_id,
                                 "unknown-conformance-plugin")
                self.assertFalse((fixture.control / "executed").exists())
                result = fixture.invoke(self._context("scanner", self.scan["request"]),
                                        self.scan["request"], plugin_id="unknown-conformance-plugin")
                self.assertEqual(result, self.scan["response"])
                self.assertTrue((fixture.control / "executed").exists())
        self.assertFalse(fixture.root.exists())

    def test_forge_receives_only_synthetic_credential(self) -> None:
        """Exercise the authenticated path without a real provider or secret."""
        manifest = self._manifest("forge", "discover_repositories")
        executable = self._executable(self.forge,
                                      f"assert os.environ['NOCTIS_CREDENTIAL'] == {SYNTHETIC_CREDENTIAL!r}\n"
                                      "print(json.dumps(response))")
        with installed_plugin(manifest, executable, entrypoint="bin/plugin") as fixture:
            self.assertEqual(fixture.invoke(self._context("forge", self.forge["request"]),
                                           self.forge["request"], plugin_id="unknown-conformance-plugin"),
                             self.forge["response"])

    def test_incompatible_manifest_and_cleanup(self) -> None:
        """Pass malformed and incompatible bytes through actual discovery."""
        for manifest, error in ((b"{", ManifestValidationError),
                                (self._manifest("scanner", "scan", contract_version=2),
                                 ManifestCompatibilityError)):
            with self.subTest(error=error), self.assertRaises(error):
                with installed_plugin(manifest, b"#!/bin/sh\nexit 99\n") as fixture:
                    fixture.registry()
            self.assertFalse(fixture.root.exists())

    def test_incompatible_capability(self) -> None:
        """Reject a manifest without the requested capability before execution."""
        manifest = self._manifest("scanner", "different")
        with installed_plugin(manifest, b"#!/bin/sh\ntouch executed\n", entrypoint="bin/plugin") as fixture:
            with self.assertRaises(PluginSelectionError):
                fixture.invoke(self._context("scanner", self.scan["request"]), self.scan["request"],
                               plugin_id="unknown-conformance-plugin")
            self.assertFalse((fixture.control / "executed").exists())

    def test_response_failures_and_cleanup(self) -> None:
        """Expose typed production failure categories and remove failed fixtures."""
        manifest = self._manifest("scanner", "scan")
        for body, error, limits in (("print('not-json')", ProtocolValidationError, {}),
                                    ("print('x' * 1000)", InvocationOutputLimit, {"stdout_limit": 32})):
            with self.subTest(error=error), self.assertRaises(error) as failure:
                with installed_plugin(manifest, self._executable(self.scan, body), entrypoint="bin/plugin") as fixture:
                    fixture.invoke(self._context("scanner", self.scan["request"]), self.scan["request"],
                                   plugin_id="unknown-conformance-plugin", **limits)
            self.assertFalse(fixture.root.exists())
            self.assertNotIn(str(fixture.root), str(failure.exception))
            self.assertNotIn("not-json", str(failure.exception))

    def test_fixture_path_rejection(self) -> None:
        """Reject unsafe fixture installation paths before creating files."""
        for entrypoint in ("/absolute", "../escape", "bin/../escape", "bin//plugin", "plugin.json", "plugin.json/child"):
            with self.subTest(entrypoint=entrypoint), self.assertRaises(ValueError):
                with installed_plugin(b"{}", b"", entrypoint=entrypoint):
                    self.fail("unsafe fixture path accepted")
