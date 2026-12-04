"""Verify typed forge configuration and explicit scope using synthetic data."""

import json
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.credentials import (
    CredentialAuthorizationError, CredentialGrant, OperationContext,
    build_child_environment,
)
from noctis_lorica.deployment_schema import DeploymentSchemaError
from noctis_lorica.environment_credentials import EnvironmentCredentialProvider
from noctis_lorica.forge_configuration import ForgeConfiguration, ForgeConfigurationError
from noctis_lorica.project_registry import SourceBinding


class ForgeConfigurationTests(unittest.TestCase):
    """Exercise overlapping installations and account scopes without remote I/O."""

    @staticmethod
    def fixture() -> dict:
        """Build four fictional installations and two accounts per installation.

        :returns: Fresh decoded deployment with repeated account names.
        """
        root = Path(__file__).resolve().parents[2]
        settings = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        settings["enabled"] = True
        for plugin in ("github", "gitea"):
            for number in (1, 2):
                identity = f"{plugin}-{number}"
                settings["instances"].append({
                    "id": f"configured-{identity}", "plugin": plugin, "kind": "forge",
                    "enabled": True, "required_capabilities": ["discover_repositories"],
                    "forge_instance_id": identity,
                    "configuration": {
                        "server_url": f"https://{plugin}.example.invalid",
                        "api_url": f"https://{plugin}.example.invalid/api/{number}",
                    },
                    "accounts": [{
                        "id": account, "credential_id": f"{identity}-{account}",
                        "namespaces": [f"{account}/team"], "include": ["*"], "exclude": [],
                    } for account in ("personal", "work")],
                })
        return settings

    @staticmethod
    def validate_settings(plugin: str, kind: str, settings: dict) -> None:
        """Represent a closed, independently trusted synthetic endpoint schema.

        This fixture permits only the declared fictional endpoints; it does
        not represent the future GitHub or Gitea implementation schema.

        :param plugin: Synthetic implementation ID.
        :param kind: Declared plugin kind.
        :param settings: Independent integration settings.
        :raises ValueError: Unknown synthetic implementation or endpoint.
        """
        host = f"https://{plugin}.example.invalid"
        if (kind != "forge" or plugin not in ("github", "gitea")
                or settings.keys() != {"server_url", "api_url"}
                or settings["server_url"] != host
                or settings["api_url"] not in (host + "/api/1", host + "/api/2")):
            raise ValueError("invalid synthetic endpoints")

    def catalog(self, settings: dict) -> ForgeConfiguration:
        """Construct the validated boundary with the synthetic collaborator.

        :param settings: Decoded fixture.
        :returns: Independent validated configuration snapshot.
        """
        return ForgeConfiguration(settings, validate_plugin_settings=self.validate_settings)

    @staticmethod
    def context(installation: str = "github-1", account: str = "personal") -> OperationContext:
        """Construct a fictional explicit invocation context.

        :param installation: Stable installation ID.
        :param account: Installation-local account ID.
        :returns: Context for a fictional source revision resolution.
        """
        return OperationContext(
            "example-deployment", f"configured-{installation}", "forge",
            "resolve_revision", "request-1", forge_instance_id=installation,
            account_id=account, namespace=f"{account}/team", native_id="42",
        )

    def test_four_installations_and_overlapping_native_ids(self) -> None:
        """Keep account and native identity scopes independent of endpoints."""
        catalog = self.catalog(self.fixture())
        self.assertEqual(len(catalog.instances), 4)
        bindings = set()
        for instance in catalog.instances:
            installation = instance["forge_instance_id"]
            for name in ("personal", "work"):
                context = self.context(installation, name)
                selected, account = catalog.select(context)
                self.assertEqual(selected, instance)
                self.assertEqual(account["credential_id"], f"{installation}-{name}")
                bindings.add(SourceBinding(installation, context.native_id))
        self.assertEqual(len(bindings), 4)
        self.assertEqual(catalog.instances[0]["configuration"]["server_url"],
                         catalog.instances[1]["configuration"]["server_url"])
        self.assertNotEqual(catalog.instances[0]["forge_instance_id"],
                            catalog.instances[1]["forge_instance_id"])

    def test_invalid_declarations(self) -> None:
        """Reuse the deployment schema for duplicate and malformed identities."""
        for field in ("id", "forge_instance_id"):
            settings = self.fixture()
            settings["instances"][1][field] = settings["instances"][0][field]
            with self.subTest(field=field), self.assertRaises(DeploymentSchemaError):
                self.catalog(settings)
        settings = self.fixture()
        accounts = settings["instances"][0]["accounts"]
        accounts[1]["id"] = accounts[0]["id"]
        with self.assertRaises(DeploymentSchemaError):
            self.catalog(settings)
        settings = self.fixture()
        settings["instances"][0]["accounts"][0]["credential_id"] = "Bearer synthetic-secret"
        with self.assertRaises(DeploymentSchemaError) as error:
            self.catalog(settings)
        self.assertNotIn("synthetic-secret", str(error.exception))
        settings = self.fixture()
        settings["instances"][0]["configuration"]["api_url"] = (
            "https://user:synthetic-secret@example.invalid/api"
        )
        with self.assertRaises(DeploymentSchemaError) as error:
            self.catalog(settings)
        self.assertNotIn("synthetic-secret", str(error.exception))
        with self.assertRaises(DeploymentSchemaError):
            ForgeConfiguration(self.fixture())

    def test_cross_scope_and_disable_denial(self) -> None:
        """Reject inconsistent references without choosing an alternative account."""
        catalog = self.catalog(self.fixture())
        context = self.context()
        for change in (
            {"deployment_id": "another"}, {"instance_id": "configured-gitea-1"},
            {"forge_instance_id": "github-2"}, {"account_id": "work"},
            {"account_id": "missing"}, {"namespace": "personal"},
        ):
            with self.subTest(change=change), self.assertRaises(ForgeConfigurationError):
                catalog.select(replace(context, **change))
        for key in ("deployment", "instance"):
            settings = self.fixture()
            target = settings if key == "deployment" else settings["instances"][0]
            target["enabled"] = False
            catalog = self.catalog(settings)
            self.assertEqual(len(catalog.instances), 4)
            with self.subTest(key=key), self.assertRaises(ForgeConfigurationError):
                catalog.select(context)

    def test_snapshot_and_returned_records_are_independent(self) -> None:
        """Prevent caller-side mutation from silently changing selected credentials."""
        settings = self.fixture()
        catalog = self.catalog(settings)
        settings["instances"][0]["accounts"][0]["credential_id"] = "changed"
        catalog.instances[0]["accounts"][0]["credential_id"] = "changed-again"
        instance, account = catalog.select(self.context())
        instance["configuration"].clear()
        account["credential_id"] = "changed-third"
        selected, account = catalog.select(self.context())
        self.assertTrue(selected["configuration"])
        self.assertEqual(account["credential_id"], "github-1-personal")
        self.assertNotIn("github-1-personal", repr(catalog))

    def test_exact_credential_reference_and_grant(self) -> None:
        """Compose the existing scoped builder without resolving an unrelated grant."""
        catalog = self.catalog(self.fixture())
        context = self.context()
        _, account = catalog.select(context)
        reference = account["credential_id"]
        grant = CredentialGrant(context, reference)
        provider = EnvironmentCredentialProvider(
            grant=grant, bindings={reference: "NOCTIS_SECRET_SELECTED"},
            environment={"NOCTIS_SECRET_SELECTED": "synthetic-value",
                         "NOCTIS_SECRET_OTHER": "unrelated-value"},
        )
        wrong = CredentialGrant(context, "github-2-personal")
        with self.assertRaises(CredentialAuthorizationError):
            build_child_environment(context, nonsecret={}, credential_id=reference,
                                    grant=wrong, provider=provider)
        result = build_child_environment(context, nonsecret={}, credential_id=reference,
                                         grant=grant, provider=provider)
        self.assertEqual(dict(result), {"NOCTIS_CREDENTIAL": "synthetic-value"})
