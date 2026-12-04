"""Exercise DefectDojo settings without remote access or real credentials."""

import json
import unittest
from pathlib import Path

from noctis_lorica.adapters.defectdojo_configuration import (
    DefectDojoSettingsError, parse_defectdojo_settings, validate_defectdojo_settings,
)
from noctis_lorica.deployment_schema import DeploymentSchemaError, validate_deployment


class DefectDojoConfigurationTests(unittest.TestCase):
    """Verify the closed settings schema and existing deployment composition."""

    @staticmethod
    def settings() -> dict:
        """Return fresh fictional settings with a custom deployment and API prefix."""
        return {
            "server_url": "https://dojo.example.invalid:8443/security",
            "api_path": "/custom/api/v2/",
            "import_path": "scans/import/",
            "reimport_path": "scans/reimport/",
            "product_type": "Source Repositories",
            "engagement": "nightly-security",
            "timeout_seconds": 30,
        }

    @staticmethod
    def validate_plugin(plugin: str, kind: str, settings: dict) -> None:
        """Select the trusted fixture implementation explicitly.

        :param plugin: Configured implementation ID.
        :param kind: Configured plugin kind.
        :param settings: Independent decoded configuration.
        :raises ValueError: Unexpected implementation.
        """
        if (plugin, kind) != ("defectdojo", "consumer"):
            raise ValueError("unexpected implementation")
        validate_defectdojo_settings(settings)

    def deployment(self) -> dict:
        """Build two independently configured destinations using the core schema."""
        root = Path(__file__).resolve().parents[2]
        data = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        data["enabled"] = True
        for identifier in ("dojo-one", "dojo-two"):
            data["instances"].append({
                "id": identifier, "plugin": "defectdojo", "kind": "consumer",
                "enabled": True, "required_capabilities": ["consume_sarif"],
                "credential_id": identifier + "-reference",
                "configuration": self.settings(),
            })
            data["policy"]["allowed_consumers"].append(identifier)
        return data

    def test_defaults_and_custom_paths(self) -> None:
        """Keep paths and names exact and materialize independent safe defaults."""
        data = self.settings()
        parsed = parse_defectdojo_settings(data)
        self.assertEqual(parsed, dict(data, minimum_severity="Info",
                                      verified=False, close_old_findings=False))
        self.assertNotIn("verified", data)
        parsed["engagement"] = "other"
        self.assertEqual(data["engagement"], "nightly-security")
        validate_defectdojo_settings(dict(data, verified=False, close_old_findings=False,
                                          minimum_severity="Low"))

    def test_multiple_instances_and_reference_validation(self) -> None:
        """Use existing instance IDs and distinct external credential references."""
        data = self.deployment()
        validate_deployment(data, validate_plugin_settings=self.validate_plugin)
        data["instances"][1]["configuration"]["api_path"] = "/alternate/"
        validate_deployment(data, validate_plugin_settings=self.validate_plugin)
        for invalid in ("", None, "invalid reference"):
            with self.subTest(invalid=invalid):
                data["instances"][1]["credential_id"] = invalid
                with self.assertRaises(DeploymentSchemaError):
                    validate_deployment(data, validate_plugin_settings=self.validate_plugin)
        del data["instances"][1]["credential_id"]
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(data, validate_plugin_settings=self.validate_plugin)

    def test_unsafe_urls_and_paths(self) -> None:
        """Reject authority injection, traversal, ambiguity and insecure transport."""
        cases = {
            "server_url": (
                "http://dojo.example.invalid", "https://user:secret@dojo.example.invalid",
                "https://dojo.example.invalid?token=secret", "https://dojo.example.invalid/#x",
                "https://dojo.example.invalid/%2e%2e", "https://dojo.example.invalid/../x",
                "https://dojo.example.invalid:0", "https://dojo.example.invalid:65536",
                "https://dojo.example.invalid/", "https://dojo.example.invalid\\x",
                "https://dojo.example.invalid//x", "https://-dojo.example.invalid",
                "https://dojo.example.invalid\n",
            ),
            "api_path": ("//evil.invalid/", "/api/../v2/", "/api/%2f/", "api/v2/",
                         "/api/v2", "/", "/api//v2/", "/api/v2/?x=1/"),
            "import_path": ("https://evil.invalid/x", "/absolute/", "../import",
                            "scan/%2e%2e", "scan?token=secret", "scan//import", ""),
            "reimport_path": ("scans/import", "scans/import/", "//evil.invalid/"),
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(field=key, value=value):
                    with self.assertRaises(DefectDojoSettingsError) as error:
                        parse_defectdojo_settings(dict(self.settings(), **{key: value}))
                    self.assertNotIn("secret", str(error.exception))

    def test_invalid_fields_and_policies(self) -> None:
        """Fail closed on unsupported types, secret fields and premature policies."""
        cases = {
            "timeout_seconds": (0, -1, 301, True, 1.0, "30", None),
            "verified": (True, 0, None, "false"),
            "close_old_findings": (True, 0, None, "false"),
            "minimum_severity": ("Unknown", "info", None, []),
            "product_type": ("", " padded", "x" * 256, "a\nb"),
            "engagement": ("", None, "Authorization: synthetic-secret"),
            "token": ("synthetic-secret",),
            "credential_id": ("some-reference",),
            "verify_tls": (False, True),
            "auto_create_context": (True,),
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(field=key, value=value):
                    with self.assertRaises(DefectDojoSettingsError):
                        parse_defectdojo_settings(dict(self.settings(), **{key: value}))
        for key in self.settings():
            data = self.settings()
            del data[key]
            with self.subTest(missing=key), self.assertRaises(DefectDojoSettingsError):
                parse_defectdojo_settings(data)
        for timeout in (1, 300):
            validate_defectdojo_settings(dict(self.settings(), timeout_seconds=timeout))

    def test_deployment_rejects_invalid_vendor_settings(self) -> None:
        """Use the independently trusted collaborator rather than a permissive core."""
        data = self.deployment()
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(data)
        data["instances"][0]["configuration"] = {}
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(data, validate_plugin_settings=self.validate_plugin)
        data["instances"][0]["configuration"] = dict(self.settings(), close_old_findings=True)
        with self.assertRaises(DeploymentSchemaError):
            validate_deployment(data, validate_plugin_settings=self.validate_plugin)
