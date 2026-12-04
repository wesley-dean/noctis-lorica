"""Exercise explicit environment bindings with synthetic scoped credentials."""

import json
import os
import pickle
import unittest
from collections.abc import Mapping
from dataclasses import replace
from unittest.mock import patch

from noctis_lorica.credentials import (
    CredentialGrant, CredentialUnavailableError, OperationContext, build_child_environment,
)
from noctis_lorica.environment_credentials import EnvironmentBindingError, EnvironmentCredentialProvider


class ObservedEnvironment(Mapping):
    """Record exact reads and reject any attempt to enumerate the environment."""

    def __init__(self, values: dict) -> None:
        """Retain mutable synthetic values and a read history.

        :param values: Explicit synthetic environment mapping.
        """
        self.values = values
        self.reads = []

    def __getitem__(self, key: str) -> str:
        """Return only a requested synthetic value and record its name."""
        self.reads.append(key)
        return self.values[key]

    def __iter__(self):
        """Reject any enumeration of the synthetic environment."""
        raise AssertionError("environment enumeration prohibited")

    def __len__(self) -> int:
        """Reject any attempt to inspect the entire environment size."""
        raise AssertionError("environment size inspection prohibited")


class EnvironmentCredentialTests(unittest.TestCase):
    """Verify deny-first lookup, explicit mapping, rotation and safe failures."""

    def setUp(self) -> None:
        """Create independent synthetic forge and consumer scopes."""
        self.forge = OperationContext("deployment-one", "forge-one", "forge", "discover_repositories",
                                      "attempt-one", forge_instance_id="installation-one",
                                      account_id="personal", namespace="group")
        self.consumer = OperationContext("deployment-one", "consumer-one", "consumer", "consume_sarif",
                                         "attempt-two", project_id="11111111-1111-4111-8111-111111111111",
                                         generation_id="22222222-2222-4222-8222-222222222222",
                                         scanner_instance_id="scanner-one", analyzer_id="EXAMPLE")
        self.scanner = replace(self.consumer, instance_id="scanner-one", kind="scanner", operation="scan",
                               scanner_instance_id=None, analyzer_id=None)
        self.bindings = {"forge-personal": "NOCTIS_SECRET_FORGE", "dd-local": "NOCTIS_SECRET_DD"}
        self.environment = ObservedEnvironment({"NOCTIS_SECRET_FORGE": "synthetic-forge",
                                                "NOCTIS_SECRET_DD": "synthetic-dd",
                                                "UNRELATED_TOKEN": "synthetic-unrelated"})

    def provider(self, context=None, reference="forge-personal", **kwargs):
        """Construct one explicitly bound provider for a synthetic grant."""
        values = {"grant": CredentialGrant(self.forge if context is None else context, reference),
                  "bindings": self.bindings, "environment": self.environment}
        values.update(kwargs)
        return EnvironmentCredentialProvider(**values)

    def build(self, context, reference, provider):
        """Resolve one authorized child environment through the actual builder."""
        return build_child_environment(context, nonsecret={}, credential_id=reference,
                                       grant=CredentialGrant(context, reference), provider=provider)

    def test_separate_bindings_and_rotation(self) -> None:
        """Read only the selected names, retaining current values on fresh attempts."""
        provider = self.provider()
        self.assertEqual(self.environment.reads, [])
        first = self.build(self.forge, "forge-personal", provider)
        self.environment.values["NOCTIS_SECRET_FORGE"] = "synthetic-rotated"
        retry = replace(self.forge, request_id="retry")
        second = self.build(retry, "forge-personal", self.provider(retry))
        consumer = self.build(self.consumer, "dd-local", self.provider(self.consumer, "dd-local"))
        self.assertEqual(dict(first), {"NOCTIS_CREDENTIAL": "synthetic-forge"})
        self.assertEqual(dict(second), {"NOCTIS_CREDENTIAL": "synthetic-rotated"})
        self.assertEqual(dict(consumer), {"NOCTIS_CREDENTIAL": "synthetic-dd"})
        self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_FORGE", "NOCTIS_SECRET_FORGE", "NOCTIS_SECRET_DD"])

    def test_denied_context_never_reads(self) -> None:
        """Reject mismatched grants, references and scanner work before lookup."""
        provider = self.provider()
        for context in (replace(self.forge, deployment_id="other"), replace(self.forge, request_id="other"),
                        replace(self.forge, account_id="other"), replace(self.forge, namespace="other"),
                        self.consumer, self.scanner):
            self.assertIsNone(provider.resolve("forge-personal", context=context))
        self.assertIsNone(provider.resolve("dd-local", context=self.forge))
        self.assertEqual(dict(build_child_environment(self.scanner, nonsecret={}, provider=provider)), {})
        self.assertEqual(self.environment.reads, [])

    def test_missing_and_invalid_values(self) -> None:
        """Fail with existing fixed error and no ambient fallback or secret echo."""
        with patch.dict(os.environ, {"NOCTIS_SECRET_FORGE": "synthetic-ambient"}):
            for provider in (self.provider(bindings={}), self.provider(environment={}),
                             self.provider(environment={"NOCTIS_SECRET_FORGE": ""}),
                             self.provider(environment={"NOCTIS_SECRET_FORGE": "synthetic-secret\n"}),
                             self.provider(environment={"NOCTIS_SECRET_FORGE": 123})):
                with self.assertRaises(CredentialUnavailableError) as caught:
                    self.build(self.forge, "forge-personal", provider)
                self.assertNotIn("synthetic-", str(caught.exception))
        self.assertEqual(self.environment.reads, [])

    def test_binding_validation_and_copy(self) -> None:
        """Reject invalid metadata, aliases and later mapping mutation."""
        for bindings in ({"forge-personal": "PATH"}, {"forge-personal": "NOCTIS_CREDENTIAL"},
                         {"forge-personal": "NOCTIS_SECRET_bad"}, {"BAD": "NOCTIS_SECRET_A"},
                         {"forge-personal": "NOCTIS_SECRET_A", "dd-local": "NOCTIS_SECRET_A"}):
            with self.assertRaises(EnvironmentBindingError):
                self.provider(bindings=bindings)
        provider = self.provider()
        self.bindings["forge-personal"] = "NOCTIS_SECRET_DD"
        self.assertEqual(provider.resolve("forge-personal", context=self.forge), "synthetic-forge")

    def test_lookup_error_and_serialization(self) -> None:
        """Suppress lookup failures and reject accidental serialization."""
        provider = self.provider()
        with patch.object(ObservedEnvironment, "__getitem__", side_effect=RuntimeError("synthetic-secret")):
            with self.assertRaises(CredentialUnavailableError) as caught:
                self.build(self.forge, "forge-personal", provider)
        self.assertNotIn("synthetic-secret", str(caught.exception))
        self.assertIsNone(caught.exception.__context__)
        self.assertNotIn("NOCTIS_SECRET_FORGE", repr(provider))
        self.assertNotIn("synthetic-", repr(provider))
        with self.assertRaises(TypeError):
            pickle.dumps(provider)
        with self.assertRaises(TypeError):
            json.dumps(provider)
