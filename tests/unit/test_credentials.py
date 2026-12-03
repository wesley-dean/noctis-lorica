"""Exercise scoped environment construction using exclusively synthetic secrets."""

import json
import os
import pickle
import unittest
from dataclasses import replace
from unittest.mock import patch

from noctis_lorica.credentials import (
    CREDENTIAL_ENVIRONMENT_NAME, ChildEnvironment, CredentialAuthorizationError, CredentialGrant,
    CredentialUnavailableError, EnvironmentValidationError, OperationContext,
    build_child_environment,
)


class FakeProvider:
    """Record requests and return the current synthetic value or failure."""

    def __init__(self, value: str | None = "synthetic-value") -> None:
        """Initialize fake state.

        :param value: Synthetic credential or unavailable marker.
        """
        self.value = value
        self.calls = []

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Return the current test value and record the requested context.

        :param credential_id: Requested synthetic reference.
        :param context: Exact operation context passed by the builder.
        :returns: Current synthetic value.
        """
        self.calls.append((credential_id, context))
        return self.value


class CredentialTests(unittest.TestCase):
    """Verify deny-first scope checks and independent environment construction."""

    def setUp(self) -> None:
        """Construct separate synthetic forge, scanner and consumer contexts."""
        self.forge = OperationContext(
            "deployment-one", "forge-one", "forge", "discover_repositories", "request-one",
            forge_instance_id="installation-one", account_id="personal", namespace="group/nested",
        )
        self.scanner = OperationContext(
            "deployment-one", "scanner-one", "scanner", "scan", "request-two",
            project_id="11111111-1111-4111-8111-111111111111",
            generation_id="22222222-2222-4222-8222-222222222222",
        )
        self.consumer = replace(self.scanner, instance_id="consumer-one", kind="consumer",
                                operation="consume_sarif", request_id="request-three",
                                scanner_instance_id="scanner-one", analyzer_id="EXAMPLE_ANALYZER")
        self.provider = FakeProvider()
        self.nonsecret = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}

    def build(self, context: OperationContext, reference: str = "forge-personal",
              **changes: object) -> ChildEnvironment:
        """Build from an exact fixture grant, with explicit overrides for negatives.

        :param context: Fixture operation context.
        :param reference: Synthetic external credential reference.
        :param changes: Test-only builder argument overrides.
        :returns: Sensitive fixture child environment.
        """
        kwargs = {"nonsecret": self.nonsecret, "credential_id": reference,
                  "grant": CredentialGrant(context, reference), "provider": self.provider}
        kwargs.update(changes)
        return build_child_environment(context, **kwargs)

    def test_forge_and_consumer_scope(self) -> None:
        """Resolve exactly the requested reference with the complete context."""
        for context, reference in ((self.forge, "forge-personal"), (self.consumer, "dd-local")):
            env = self.build(context, reference)
            self.assertEqual(dict(env), dict(self.nonsecret, NOCTIS_CREDENTIAL="synthetic-value"))
            self.assertEqual(self.provider.calls[-1], (reference, context))
        self.assertEqual(len(self.provider.calls), 2)

    def test_scope_mismatches_precede_resolution(self) -> None:
        """Deny different deployments, attempts, instances, accounts and scopes."""
        for change in ({"deployment_id": "other"}, {"request_id": "other"},
                       {"instance_id": "other"}, {"forge_instance_id": "other"},
                       {"account_id": "other"}, {"namespace": "other"},
                       {"operation": "checkout", "native_id": "123"}):
            with self.subTest(change=change), self.assertRaises(CredentialAuthorizationError):
                self.build(self.forge, grant=CredentialGrant(replace(self.forge, **change), "forge-personal"))
        for change in ({"project_id": "33333333-3333-4333-8333-333333333333"},
                       {"generation_id": "33333333-3333-4333-8333-333333333333"},
                       {"operation": "consume_sarif_with_source"}, {"scanner_instance_id": "other"},
                       {"analyzer_id": "other"}):
            with self.assertRaises(CredentialAuthorizationError):
                self.build(self.consumer, "dd-local", grant=CredentialGrant(
                    replace(self.consumer, **change), "dd-local"))
        for changes in ({"grant": None}, {"credential_id": None}, {"provider": None},
                        {"grant": CredentialGrant(self.forge, "other-reference")},
                        {"grant": CredentialGrant(self.consumer, "forge-personal")}):
            with self.assertRaises(CredentialAuthorizationError):
                self.build(self.forge, **changes)
        self.assertEqual(self.provider.calls, [])

    def test_scanner_has_no_credentials_or_parent_environment(self) -> None:
        """Reject credential requests and never inherit unrelated parent values."""
        with patch.dict(os.environ, {"UNRELATED_SENTINEL": "synthetic-parent",
                                     CREDENTIAL_ENVIRONMENT_NAME: "synthetic-parent-secret"}):
            env = build_child_environment(self.scanner, nonsecret=self.nonsecret, provider=self.provider)
            self.assertEqual(dict(env), self.nonsecret)
            self.assertEqual(self.provider.calls, [])
            self.assertNotIn("UNRELATED_SENTINEL", self.build(self.forge))
            self.assertEqual(self.build(self.forge)[CREDENTIAL_ENVIRONMENT_NAME], "synthetic-value")
        calls = len(self.provider.calls)
        with self.assertRaises(CredentialAuthorizationError):
            CredentialGrant(self.scanner, "forge-personal")
        with self.assertRaises(CredentialAuthorizationError):
            build_child_environment(self.scanner, nonsecret={}, credential_id="forge-personal", provider=self.provider)
        with self.assertRaises(CredentialAuthorizationError):
            build_child_environment(self.scanner, nonsecret={}, grant=CredentialGrant(self.consumer, "dd-local"), provider=self.provider)
        self.assertEqual(len(self.provider.calls), calls)
        self.assertEqual(dict(build_child_environment(self.scanner, nonsecret={})), {})

    def test_explicit_environment_allowlist(self) -> None:
        """Reject arbitrary names, direct credential injection and unsafe paths."""
        for values in ({"GITHUB_TOKEN": "synthetic-secret"}, {"LD_PRELOAD": "/tmp/example"},
                       {CREDENTIAL_ENVIRONMENT_NAME: "synthetic-secret"}, {"PATH": ":/bin"},
                       {"PATH": "/bin:relative"}, {"HOME": "/a/../b"}, {"TMPDIR": "/"},
                       {"LANG": "C\x00"}, {"LANG": "C;extra"}, {"LC_ALL": 1}):
            with self.subTest(values=values), self.assertRaises(EnvironmentValidationError) as error:
                self.build(self.forge, nonsecret=values)
            self.assertNotIn("synthetic-secret", str(error.exception))
        self.assertEqual(self.provider.calls, [])
        values = {"HOME": "/synthetic/home", "TMPDIR": "/synthetic/tmp", "LC_ALL": "C"}
        env = build_child_environment(self.scanner, nonsecret=values)
        values.clear()
        self.assertEqual(len(env), 3)

    def test_missing_invalid_and_rotated_credentials(self) -> None:
        """Fail affected work without fallback; resolve fresh values on each attempt."""
        for value in (None, "", "synthetic\x00value", "synthetic\nvalue", "\ud800", "x" * 16385):
            self.provider.value = value
            with self.assertRaisesRegex(CredentialUnavailableError, "required credential unavailable"):
                self.build(self.forge)
        self.provider.value = "synthetic-first"
        first = self.build(self.forge)
        self.provider.value = "synthetic-rotated"
        second = self.build(replace(self.forge, request_id="retry-attempt"))
        self.assertEqual(first[CREDENTIAL_ENVIRONMENT_NAME], "synthetic-first")
        self.assertEqual(second[CREDENTIAL_ENVIRONMENT_NAME], "synthetic-rotated")

    def test_provider_exception_is_not_reflected(self) -> None:
        """Suppress provider exception data, including its implicit cause."""
        with patch.object(self.provider, "resolve", side_effect=RuntimeError("synthetic-secret")):
            with self.assertRaises(CredentialUnavailableError) as error:
                self.build(self.forge)
        self.assertNotIn("synthetic-secret", str(error.exception))
        self.assertIsNone(error.exception.__context__)

    def test_invalid_contexts(self) -> None:
        """Reject malformed references, unsupported operations and mixed scopes."""
        for changes in ({"kind": "unknown"}, {"operation": "mutate_repository"},
                        {"namespace": "*"}, {"namespace": "a/../b"}, {"account_id": None},
                        {"request_id": "Bad ID"}, {"native_id": "unexpected"},
                        {"operation": "checkout"}, {"project_id": self.scanner.project_id}):
            with self.subTest(changes=changes), self.assertRaises(CredentialAuthorizationError):
                replace(self.forge, **changes)
        with self.assertRaises(CredentialAuthorizationError):
            replace(self.consumer, project_id="not-a-uuid")
        with self.assertRaises(CredentialAuthorizationError):
            replace(self.consumer, analyzer_id=None)
        with self.assertRaises(CredentialAuthorizationError):
            replace(self.scanner, scanner_instance_id="other")
        with self.assertRaises(CredentialAuthorizationError):
            CredentialGrant(self.forge, "raw secret value")
        checkout = replace(self.forge, operation="checkout", native_id="000123:opaque")
        self.assertEqual(self.build(checkout)[CREDENTIAL_ENVIRONMENT_NAME], "synthetic-value")

    def test_sensitive_mapping_representation(self) -> None:
        """Avoid casual representation and direct JSON or pickle serialization."""
        env = self.build(self.consumer, "dd-local")
        self.assertNotIn("synthetic-value", repr(env))
        self.assertNotIn("synthetic-value", str(env))
        with self.assertRaises(TypeError):
            json.dumps(env)
        with self.assertRaises(TypeError):
            pickle.dumps(env)
        self.assertEqual(env[CREDENTIAL_ENVIRONMENT_NAME], "synthetic-value")
