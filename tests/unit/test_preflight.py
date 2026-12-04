"""Verify extended preflight using real local state and synthetic HTTP only."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.preflight_connectivity import ReferenceConnectivity
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.local_preflight import LocalCheck, run_preflight_checks
from noctis_lorica.preflight import ProbeScope, check_extended
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
REGISTRY = "f5ca3918-ea18-43d3-b5ba-05031525f35a"


class ExtendedPreflightTests(unittest.TestCase):
    """Exercise actual registry read validation, local paths and phase selection."""

    def setUp(self) -> None:
        """Prepare protected synthetic storage, registry and configuration."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "storage"
        self.workspace = self.base / "workspace"
        self.yaml = self.base / "central.yml"
        self.location = self.base / "deployment.json"
        for path in (self.root, self.workspace):
            path.mkdir(mode=0o700)
        self.yaml.write_text("fixture: true\n", encoding="utf-8")
        self.yaml.chmod(0o600)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings["enabled"] = True
        self.settings["storage"].update(root=str(self.root), workspace_root=str(self.workspace))
        for instance in self.settings["instances"]:
            instance["configuration"] = {}
        marker = self.root / MARKER_NAME
        marker.write_bytes(storage_marker(self.settings["deployment_id"], STORAGE))
        identity = preflight_storage(self.root, deployment_id=self.settings["deployment_id"], storage_id=STORAGE)
        registry = self.root / "registry"
        registry.mkdir(mode=0o700)
        self.projects = registry / "projects"
        self.projects.mkdir(mode=0o700)
        marker = registry / "identity"
        marker.write_bytes(registry_marker(identity, REGISTRY))
        marker.chmod(0o600)
        self.probe = Mock(return_value=True)

    def run_phase(self, phase: str, *, requested: bool = True, **kwargs):
        """Run the real extended checks with inert synthetic plugin observations."""
        self.location.write_text(json.dumps(self.settings), encoding="utf-8")
        options = {
            "registry_reader": lambda identity: JsonRegistryReader(identity, registry_id=REGISTRY),
            "scanner_path": lambda instance: self.yaml,
            "check_connectivity": requested, "probe": self.probe,
        }
        options.update(kwargs)
        return run_preflight_checks(
            phase, self.location, storage_id=STORAGE, loader=JsonDeploymentLoader(),
            check_plugins=lambda *_: (LocalCheck("plugins", True, "synthetic"),),
            check_additional=lambda settings, phase, identity: check_extended(settings, phase, identity, **options),
        )

    def test_phase_scope_and_opt_in(self) -> None:
        """Do not consult disabled accounts, unrelated phases or offline probes."""
        self.assertTrue(self.run_phase("discovery", requested=False).passed)
        self.probe.assert_not_called()
        for phase, expected in (("discovery", ["personal", "work"]),
                                ("scan", ["personal", "work"]), ("consume", [None])):
            self.probe.reset_mock()
            report = self.run_phase(phase)
            self.assertTrue(report.passed)
            scopes = [call.args[0] for call in self.probe.call_args_list]
            self.assertEqual([scope.account_id for scope in scopes], expected)
            self.assertTrue(all(scope.phase == phase for scope in scopes))
            self.assertNotIn("forge-two", repr(report))
            self.assertNotIn(str(self.base), repr(report))

    def test_registry_corruption_and_missing(self) -> None:
        """Reject corrupt observed records and absent expected state before network."""
        bad = self.projects / "f5ca3918-ea18-43d3-b5ba-05031525f35a.json"
        bad.write_text("{", encoding="utf-8")
        bad.chmod(0o600)
        report = self.run_phase("discovery")
        self.assertEqual(report.exit_status, 1)
        self.assertEqual(report.checks[-1].code, "registry")
        self.probe.assert_not_called()
        self.assertEqual(bad.read_text(encoding="utf-8"), "{")
        bad.unlink()
        self.projects.rmdir()
        self.assertFalse(self.run_phase("consume").passed)
        self.probe.assert_not_called()

    def test_scanner_yaml_and_missing_probe(self) -> None:
        """A missing or unsafe YAML stops scan probes, not unrelated phases."""
        self.yaml.unlink()
        self.assertFalse(self.run_phase("scan").passed)
        self.probe.assert_not_called()
        self.assertTrue(self.run_phase("consume").passed)
        self.assertFalse(self.run_phase("discovery", probe=None).passed)
        self.yaml.write_text("fixture: true", encoding="utf-8")
        self.yaml.chmod(0o666)
        self.probe.reset_mock()
        self.assertFalse(self.run_phase("scan").passed)
        self.probe.assert_not_called()


def response(payload: dict, status: int = 200) -> Mock:
    """Return synthetic bounded JSON HTTP evidence without network access."""
    body = json.dumps(payload).encode()
    result = Mock(status=status)
    result.getheaders.return_value = [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
    result.read.side_effect = lambda limit: body[:limit]
    return result


class ReferenceProbeTests(unittest.TestCase):
    """Use the real reference clients with mocked HTTPS connections."""

    def setUp(self) -> None:
        """Prepare explicit authority and credential-resolution fixtures."""
        self.authorize = Mock(return_value=True)
        self.resolve = Mock(return_value="synthetic-test-credential")
        self.probe = ReferenceConnectivity(
            implementations={"gh": "github", "gt": "gitea", "dd": "defectdojo"},
            defectdojo_paths={"destination": "products/"},
            authorize=self.authorize, resolve=self.resolve,
        )
        self.forge = {
            "server_url": "https://forge.example.invalid", "api_url": "https://api.example.invalid/v3",
            "account_identities": {"personal": {"login": "Alice", "native_id": "42"}},
            "timeout_seconds": 5, "max_pages": 3,
        }
        self.dojo = {
            "server_url": "https://dojo.example.invalid", "api_path": "/api/v2/",
            "import_path": "import/", "reimport_path": "reimport/", "product_type": "Sources",
            "engagement": "nightly", "timeout_seconds": 5,
        }

    def test_forge_identity_and_authorization(self) -> None:
        """Use only the exact selected reference and verified account identity."""
        for plugin in ("gh", "gt"):
            scope = ProbeScope("discovery", "deployment", "forge", plugin, "forge",
                               "reference", "installation", "personal")
            with patch("noctis_lorica.adapters.rest_transport.http.client.HTTPSConnection") as connect:
                connection = connect.return_value
                connection.getresponse.return_value = response({"login": "Alice", "id": 42})
                self.assertTrue(self.probe(scope, self.forge))
                target = self.authorize.call_args.args[0]
                self.assertEqual(target.url, "https://api.example.invalid/v3/user")
                self.assertEqual(target.scope, scope)
                self.resolve.assert_called_with(target)
                self.assertEqual(connection.request.call_args.args, ("GET", "/v3/user"))
                for status, reason in ((401, "authentication"), (403, "permission")):
                    connection.getresponse.return_value = response({}, status)
                    with self.assertRaisesRegex(Exception, reason):
                        self.probe(scope, self.forge)
                connection.request.side_effect = OSError("private endpoint detail")
                with self.assertRaisesRegex(Exception, "^transport$"):
                    self.probe(scope, self.forge)
                self.authorize.return_value = False
                self.resolve.reset_mock()
                connect.reset_mock()
                with self.assertRaisesRegex(Exception, "^authorization$"):
                    self.probe(scope, self.forge)
                self.resolve.assert_not_called()
                connect.assert_not_called()
                self.authorize.return_value = True

    def test_consumer_get_only_and_missing_credentials(self) -> None:
        """Require an independently selected GET path; never issue mutations."""
        scope = ProbeScope("consume", "deployment", "destination", "dd", "consumer", "reference")
        with patch("noctis_lorica.adapters.defectdojo_client.http.client.HTTPSConnection") as connect:
            connection = connect.return_value
            connection.getresponse.return_value = response({"count": 0})
            self.assertTrue(self.probe(scope, self.dojo))
            self.assertEqual(connection.request.call_args.args, ("GET", "/api/v2/products/"))
            self.assertEqual(self.authorize.call_args.args[0].url,
                             "https://dojo.example.invalid/api/v2/products/")
            self.resolve.return_value = None
            connect.reset_mock()
            with self.assertRaisesRegex(Exception, "^credential$"):
                self.probe(scope, self.dojo)
            connect.assert_not_called()
