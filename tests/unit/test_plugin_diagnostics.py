"""Verify normalized categories, safe context and incomplete attempt semantics."""

import json
import sys
import unittest
from pathlib import Path

from noctis_lorica import plugin_diagnostics as diagnostics
from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_discovery import PluginUnavailableError, UnsafeInstallationError
from noctis_lorica.plugin_manifest import ManifestCompatibilityError, ManifestValidationError
from noctis_lorica.plugin_registry import (
    DuplicatePluginIDError, MissingPluginError, MissingInstanceError, IncompatibleSelectionError,
    InstanceBinding,
)
from noctis_lorica.plugin_runner import (
    InvalidPluginResponseError, IncompatiblePluginResponseError, InvocationTimeout,
    InvocationOutputLimit, InvocationExitError, InvocationCleanupError,
)

from plugin_conformance import installed_plugin


class PluginDiagnosticTests(unittest.TestCase):
    """Assert safe classification and explicit completion without fallback."""

    def test_failure_categories(self) -> None:
        """Classify concrete failures and discard arbitrary text and causes."""
        context = diagnostics.DiagnosticContext("known-plugin", "known-instance", "scan")
        cases = ((ManifestCompatibilityError, "incompatible_manifest"),
                 (ManifestValidationError, "invalid_manifest"),
                 (DuplicatePluginIDError, "duplicate_plugin"),
                 (MissingPluginError, "missing_plugin"), (MissingInstanceError, "missing_instance"),
                 (IncompatibleSelectionError, "incompatible_plugin"),
                 (PluginUnavailableError, "missing_installation"), (UnsafeInstallationError, "unsafe_installation"),
                 (InvalidPluginResponseError, "invalid_response"), (IncompatiblePluginResponseError, "incompatible_response"),
                 (InvocationTimeout, "timeout"), (InvocationOutputLimit, "output_limit"),
                 (InvocationExitError, "invalid_exit"), (InvocationCleanupError, "cleanup_failed"),
                 (ApplicationError, "execution_failed"))
        for error_type, expected in cases:
            with self.subTest(error_type=error_type):
                error = error_type("synthetic-secret\nraw diagnostic")
                error.__cause__ = ValueError("hidden cause")
                result = diagnostics.diagnose_failure(error, context=context)
                self.assertEqual(result.code, expected)
                self.assertEqual(result.context, context)
                self.assertNotIn("synthetic-secret", repr(result))
                self.assertNotIn("hidden cause", repr(result))
                self.assertTrue(result.message)

    def test_context_boundaries(self) -> None:
        """Reject unsafe identifier forms and allow unknown context fields."""
        for value in ("x\n", "https://example.invalid", "", "A", "a" * 129, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                diagnostics.DiagnosticContext(instance_id=value)
        self.assertIsNone(diagnostics.diagnose_failure(ApplicationError()).context)
        self.assertIsNone(diagnostics.DiagnosticContext(operation="scan").plugin_id)
        with self.assertRaises(ValueError):
            diagnostics.diagnose_failure(ApplicationError(), context="secret")
        with self.assertRaises(ValueError):
            diagnostics.report_attempt(lambda: self.fail("unexpected invocation"), context="secret")

    def test_explicit_response_outcomes(self) -> None:
        """Preserve validated response outcomes, hiding response data in repr."""
        for outcome, code in (("success", None), ("partial", "partial_result"), ("failure", "plugin_failure")):
            with self.subTest(outcome=outcome):
                response = {"outcome": outcome, "result": {"sensitive": "synthetic-secret"}}
                result = diagnostics.report_attempt(lambda: response)
                self.assertEqual(result.outcome, outcome)
                self.assertEqual(result.complete, outcome == "success")
                self.assertIs(result.response, response)
                self.assertEqual(result.diagnostic.code if result.diagnostic else None, code)
                self.assertNotIn("synthetic-secret", repr(result))
        invalid = diagnostics.report_attempt(lambda: {"outcome": "unknown"})
        self.assertFalse(invalid.complete)
        self.assertIsNone(invalid.response)
        self.assertEqual(invalid.diagnostic.code, "invalid_response")

    def test_local_failure_and_independent_attempt(self) -> None:
        """Capture one typed failure without retrying or blocking a later safe attempt."""
        calls = []

        def fail() -> dict:
            """Record one synthetic timeout and raise its typed error."""
            calls.append("failed")
            raise InvocationTimeout("synthetic-secret")

        first = diagnostics.report_attempt(fail)
        self.assertEqual(first.diagnostic.code, "timeout")
        self.assertIsNone(first.response)
        self.assertFalse(first.complete)
        second = diagnostics.report_attempt(lambda: {"outcome": "success"})
        self.assertTrue(second.complete)
        self.assertEqual(calls, ["failed"])

    def test_unexpected_failure_propagates(self) -> None:
        """Do not disguise unexpected or process-control exceptions as plugin outcomes."""
        for error in (RuntimeError("unexpected"), KeyboardInterrupt()):
            def fail() -> dict:
                """Raise the fixture exception."""
                raise error
            with self.assertRaises(type(error)):
                diagnostics.report_attempt(fail)

    def test_actual_discovery_categories(self) -> None:
        """Exercise typed missing and unsafe installation failures at their source."""
        manifest = json.dumps({"schema_version": 1, "id": "fixture", "name": "Fixture",
                               "version": "1", "type": "scanner", "contract_version": 1,
                               "entrypoint": "plugin", "capabilities": ["scan"],
                               "requirements": {"executables": []}}).encode("utf-8")
        with installed_plugin(manifest, b"#!/bin/sh\nexit 1\n") as fixture:
            with self.assertRaises(MissingPluginError):
                fixture.registry([InstanceBinding("instance", "missing", "scanner")])
            fixture.executable.chmod(0o777)
            with self.assertRaises(UnsafeInstallationError):
                fixture.registry()
            fixture.executable.unlink()
            with self.assertRaises(PluginUnavailableError):
                fixture.registry()

    def test_actual_invocation_reports(self) -> None:
        """Normalize real validated partial outcomes and rejected responses/exits."""
        doc = Path(__file__).resolve().parents[2] / "doc"
        pair = json.loads((doc / "observation-protocol-v1.example.json").read_bytes())["scan"]
        request = pair["request"]
        params = request["parameters"]
        scope = OperationContext("fixture-deployment", request["instance_id"], "scanner", "scan",
                                 request["request_id"], project_id=params["project_id"],
                                 generation_id=params["generation_id"])
        context = diagnostics.DiagnosticContext("fixture", scope.instance_id, scope.operation)
        manifest = json.dumps({"schema_version": 1, "id": "fixture", "name": "Fixture",
                               "version": "1", "type": "scanner", "contract_version": 1,
                               "entrypoint": "plugin", "capabilities": ["scan"],
                               "requirements": {"executables": []}}).encode("utf-8")
        cases = (("print('not-json')", "failure", "invalid_response"),
                 ("response['contract_version']=2; print(json.dumps(response))", "failure", "incompatible_response"),
                 ("sys.exit(7)", "failure", "invalid_exit"),
                 ("response['result']['execution']='failed'; response.update(outcome='partial', "
                  "errors=[{'code':'incomplete','retryable':False}]); print(json.dumps(response)); sys.exit(1)",
                  "partial", "partial_result"),
                 ("print(json.dumps(response))", "success", None))
        for body, expected, code in cases:
            with self.subTest(expected=expected, code=code):
                executable = (f"#!{sys.executable}\nimport json, sys\njson.load(sys.stdin)\n"
                              f"response = {pair['response']!r}\n" + body + "\n").encode("utf-8")
                with installed_plugin(manifest, executable) as fixture:
                    result = diagnostics.report_attempt(
                        lambda: fixture.invoke(scope, request, plugin_id="fixture"), context=context)
                self.assertEqual(result.outcome, expected)
                self.assertEqual(result.diagnostic.code if result.diagnostic else None, code)
                self.assertEqual(result.complete, expected == "success")
                if result.diagnostic:
                    self.assertEqual(result.diagnostic.context, context)
                self.assertEqual(result.response is None, expected == "failure")

    def test_known_value_context_suppression(self) -> None:
        """Drop even lexical identifiers containing a known credential."""
        context = diagnostics.DiagnosticContext("synthetic-secret", "instance", "scan")
        error = InvocationTimeout("Authorization: Bearer synthetic-secret")
        result = diagnostics.diagnose_failure(error, context=context, known_credentials=("synthetic-secret",))
        self.assertIsNone(result.context)
        self.assertEqual(result.code, "timeout")
        self.assertNotIn("synthetic-secret", repr(result))
        attempt = diagnostics.report_attempt(lambda: {"outcome": "partial"}, context=context,
                                             known_credentials=("synthetic-secret",))
        self.assertIsNone(attempt.diagnostic.context)
        self.assertEqual(attempt.diagnostic.code, "partial_result")
