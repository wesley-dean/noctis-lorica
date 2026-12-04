"""Exercise the preflight CLI and independently scoped synthetic connectivity."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.cli import main
from noctis_lorica.preflight_authority import PreflightAuthority
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.registry_reader import registry_marker
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
REGISTRY = "f5ca3918-ea18-43d3-b5ba-05031525f35a"
TOKEN = "synthetic-fixture-credential"


class PreflightCliTests(unittest.TestCase):
    """Verify real CLI selection, registry reading and safe report rendering."""

    def setUp(self) -> None:
        """Provision protected local fixtures and an independent authority file."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.root, workspace, plugins = (base / name for name in ("storage", "workspace", "plugins"))
        for directory in (self.root, workspace, plugins):
            directory.mkdir(mode=0o700)
        (self.root / MARKER_NAME).write_bytes(storage_marker("fixture", STORAGE))
        identity = preflight_storage(self.root, deployment_id="fixture", storage_id=STORAGE)
        registry = self.root / "registry"
        registry.mkdir(mode=0o700)
        (registry / "projects").mkdir(mode=0o700)
        marker = registry / "identity"
        marker.write_bytes(registry_marker(identity, REGISTRY))
        marker.chmod(0o600)
        installation = plugins / "fixture-forge"
        installation.mkdir(mode=0o700)
        executable = installation / "plugin"
        executable.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
        executable.chmod(0o700)
        manifest = installation / "plugin.json"
        manifest.write_text(json.dumps({"schema_version": 1, "id": "fixture-forge",
            "name": "Fixture", "version": "1", "type": "forge", "contract_version": 1,
            "entrypoint": "plugin", "capabilities": ["discover_repositories"],
            "requirements": {"executables": []}}), encoding="utf-8")
        manifest.chmod(0o600)
        self.config = base / "deployment.json"
        self.authority_file = base / "authority.json"
        self.settings = {"schema_version": 1, "deployment_id": "fixture", "enabled": True,
            "storage": {"root": str(self.root), "workspace_root": str(workspace), "retention_days": 30},
            "plugins": {"search_paths": [str(plugins)], "excluded_roots": []},
            "execution": {"timeout_seconds": 60, "workers": 1},
            "policy": {"include_archived": False, "include_forks": False, "include_private": False,
                       "allowed_consumers": []},
            "instances": [{"id": "forge", "plugin": "fixture-forge", "kind": "forge", "enabled": True,
                "required_capabilities": ["discover_repositories"], "forge_instance_id": "installation",
                "accounts": [{"id": "personal", "credential_id": "reference",
                              "namespaces": ["example"], "include": ["example/*"], "exclude": []}],
                "configuration": {"server_url": "https://forge.example.invalid",
                    "api_url": "https://api.example.invalid/v3",
                    "account_identities": {"personal": {"login": "Alice", "native_id": "42"}},
                    "timeout_seconds": 5, "max_pages": 3}}]}
        self.policy = {"schema_version": 1, "implementations": {"fixture-forge": "github"},
                       "defectdojo_paths": {}, "probes": [
                           {"phase": "discovery", "deployment_id": "fixture", "instance_id": "forge",
                            "plugin_id": "fixture-forge", "kind": "forge", "credential_id": "reference",
                            "forge_instance_id": "installation", "account_id": "personal",
                            "url": "https://api.example.invalid/v3/user", "expected_login": "Alice",
                            "expected_native_id": "42", "environment_name": "NOCTIS_SECRET_FIXTURE"}]}
        self.arguments = ["preflight", "discovery", "--config", str(self.config), "--storage-id", STORAGE,
                          "--registry-id", REGISTRY, "--authority", str(self.authority_file)]

    def invoke(self, *arguments: str) -> tuple[int, str, str]:
        """Write current fixtures, run the CLI with explicit synthetic environment."""
        self.config.write_text(json.dumps(self.settings), encoding="utf-8")
        self.authority_file.write_text(json.dumps(self.policy), encoding="utf-8")
        self.authority_file.chmod(0o600)
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"NOCTIS_SECRET_FIXTURE": TOKEN}, clear=True), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                status = main(list(arguments))
            except SystemExit as error:
                status = error.code
        return status, stdout.getvalue(), stderr.getvalue()

    def test_help_and_offline(self) -> None:
        """Help does not compose resources, and offline checks never resolve secrets."""
        with patch("noctis_lorica.preflight_authority.PreflightAuthority.resolve") as resolve, \
                patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection") as connect:
            status, stdout, stderr = self.invoke("preflight", "--help")
            self.assertEqual((status, stderr), (0, ""))
            self.assertIn("--connectivity", stdout)
            status, stdout, stderr = self.invoke(*self.arguments, "--format", "json")
            self.assertEqual((status, stderr), (0, ""))
            report = json.loads(stdout)
            self.assertEqual(report["connectivity"], "not-requested")
            self.assertTrue(report["passed"])
            self.assertEqual(report["phase"], "discovery")
            self.assertNotIn(TOKEN, stdout)
            resolve.assert_not_called()
            connect.assert_not_called()

    def test_operator_installation_walkthrough(self) -> None:
        """Exercise documented initialization, inspection and local preflight together."""
        from noctis_lorica.registry_initialization import initialize_registry

        fresh = self.root.parent / "fresh-storage"
        fresh.mkdir(mode=0o700)
        (fresh / MARKER_NAME).write_bytes(storage_marker("fixture", STORAGE))
        (fresh / "locks").mkdir(mode=0o700)
        observed = preflight_storage(fresh, deployment_id="fixture", storage_id=STORAGE)
        initialize_registry(
            observed, REGISTRY,
            authorize_empty=lambda identity, target: identity == observed and target == REGISTRY,
        )
        self.settings["storage"]["root"] = str(fresh)
        example = Path(__file__).resolve().parents[2] / "doc" / "deployment-v1.minimal.json"
        with patch("noctis_lorica.preflight_authority.PreflightAuthority.resolve") as resolve, \
                patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection") as connect:
            status, stdout, stderr = self.invoke("config", "show", "--config", str(example), "--workers", "3")
            self.assertEqual((status, stderr), (0, ""))
            self.assertNotIn(TOKEN, stdout)
            status, stdout, stderr = self.invoke(
                "projects", "validate", "--storage-root", str(fresh),
                "--deployment-id", "fixture", "--storage-id", STORAGE,
                "--registry-id", REGISTRY, "--expect-empty", "--format", "json",
            )
            self.assertEqual((status, stderr), (0, ""))
            self.assertEqual(json.loads(stdout)["membership_validation"], "matched")
            status, stdout, stderr = self.invoke(
                "plugins", "list", "--plugin-root", self.settings["plugins"]["search_paths"][0],
                "--exclude-root", str(fresh),
                "--exclude-root", self.settings["storage"]["workspace_root"], "--format", "json",
            )
            self.assertEqual((status, stderr), (0, ""))
            self.assertEqual(json.loads(stdout)["plugins"][0]["id"], "fixture-forge")
            status, stdout, stderr = self.invoke(*self.arguments, "--format", "json")
            self.assertEqual((status, stderr), (0, ""))
            report = json.loads(stdout)
            self.assertTrue(report["passed"])
            self.assertEqual(report["connectivity"], "not-requested")
            self.assertNotIn(TOKEN, stdout)
            resolve.assert_not_called()
            connect.assert_not_called()

    def test_requested_connectivity_and_denial(self) -> None:
        """Only the independently matching target may retrieve a credential or call HTTPS."""
        with patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection") as connect:
            connection = connect.return_value
            response = Mock(status=200)
            body = b'{"login":"Alice","id":42}'
            response.getheaders.return_value = [("Content-Type", "application/json")]
            response.read.side_effect = lambda limit: body[:limit]
            connection.getresponse.return_value = response
            status, stdout, stderr = self.invoke(*self.arguments, "--connectivity", "--format", "json")
            self.assertEqual((status, stderr), (0, ""))
            self.assertEqual(json.loads(stdout)["connectivity"], "checks-reported")
            self.assertEqual(connection.request.call_args.args, ("GET", "/v3/user"))
            self.policy["probes"][0]["url"] = "https://other.example.invalid/v3/user"
            connect.reset_mock()
            with patch("noctis_lorica.preflight_authority.PreflightAuthority.resolve") as resolve:
                status, stdout, stderr = self.invoke(*self.arguments, "--connectivity", "--format", "json")
                self.assertEqual(status, 1)
                self.assertFalse(json.loads(stdout)["passed"])
                self.assertIn("authorize this exact read-only probe", stdout)
                self.assertIn("required preflight checks failed", stderr)
                self.assertNotIn("other.example.invalid", stdout + stderr)
                self.assertNotIn(TOKEN, stdout + stderr)
                resolve.assert_not_called()
                connect.assert_not_called()

    def test_failed_local_and_invalid_configuration(self) -> None:
        """Do not confuse failed prerequisites or configuration with empty success."""
        self.settings["enabled"] = False
        status, stdout, stderr = self.invoke(*self.arguments, "--connectivity", "--format", "json")
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(stdout)["connectivity"], "not-reached")
        self.assertIn("required preflight checks failed", stderr)
        self.settings["schema_version"] = 2
        status, stdout, stderr = self.invoke(*self.arguments, "--format", "json")
        self.assertEqual(status, 3)
        self.assertEqual(json.loads(stdout)["exit_status"], 3)
        self.assertNotIn(str(self.config), stdout + stderr)
        status, stdout, stderr = self.invoke("preflight", "secret-phase")
        self.assertEqual((status, stdout), (2, ""))
        self.assertNotIn("secret-phase", stderr)

    def test_authority_duplicate_and_unrelated_lookup(self) -> None:
        """Reject ambiguous binding metadata without consulting any secret."""
        environment = {}
        authority = PreflightAuthority(self.policy, environment=environment)
        self.assertEqual(authority.implementations, {"fixture-forge": "github"})
        self.policy["probes"].append(dict(self.policy["probes"][0]))
        with self.assertRaises(ConfigurationError):
            PreflightAuthority(self.policy, environment=environment)
        self.assertEqual(environment, {})
