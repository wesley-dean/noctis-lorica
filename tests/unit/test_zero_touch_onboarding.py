"""Exercise zero-touch onboarding through real local boundaries and a synthetic forge."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import (
    resolve_megalinter_settings, validate_megalinter_settings,
)
from noctis_lorica.checkout_selection import select_checkout_access
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.coordinated_names import NameDestination
from noctis_lorica.credentials import CredentialGrant
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.discovery_dispatch import dispatch_discovery
from noctis_lorica.discovery_reconciliation import reconcile_discovery
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, run_guarded_work
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.registry_mutation import LifecycleCommand
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.scan_portfolio import PlannedScan
from noctis_lorica.scan_workers import ScanJob
from noctis_lorica.source_reconciliation import SourceObservation
from plugin_conformance import installed_plugin
import test_discovery_dispatch
import test_project_registration


class ZeroTouchOnboardingTests(unittest.TestCase):
    """Compose executable discovery, recoverable registration and scan planning."""

    def setUp(self):
        """Prepare protected registry storage and independent synthetic configuration."""
        self.f = test_project_registration.ProjectRegistrationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        plugin = self.enterContext(installed_plugin(
            test_discovery_dispatch._manifest("first"), test_discovery_dispatch._executable("first")))
        self.control = plugin.control
        observations = discover_plugins([plugin.search_root], excluded_roots=[plugin.control])
        self.registry = InMemoryPluginRegistry(observations, [InstanceBinding("first-one", "first", "forge")])
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        operator = Path(temporary.name).resolve()
        workspace = operator / "workspace"
        workspace.mkdir(mode=0o700)
        central = operator / "central.yml"
        central.write_text("fixture: true\n", encoding="utf-8")
        central.chmod(0o600)
        document = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(document.read_bytes())
        self.settings.update(deployment_id="deployment", enabled=True)
        self.settings["storage"].update(root=str(self.f.root), workspace_root=str(workspace))
        self.settings["execution"].update(workers=3, timeout_seconds=120)
        self.settings["policy"].update(include_private=True, allowed_consumers=["dd"])
        self.settings["instances"] = [
            {"id": "first-one", "plugin": "first", "kind": "forge", "enabled": True,
             "required_capabilities": ["discover_repositories"], "configuration": {},
             "forge_instance_id": "installation-first-one", "timeout_seconds": 5,
             "accounts": [{"id": "personal", "credential_id": "first-one-personal",
                           "namespaces": ["org"], "include": ["*"], "exclude": []}]},
            {"id": "scanner-one", "plugin": "example-scanner", "kind": "scanner", "enabled": True,
             "required_capabilities": ["scan"],
             "configuration": {"image": "example/scanner", "tag": "reviewed-tag",
                               "config_path": str(central)}},
            {"id": "dd", "plugin": "example-consumer", "kind": "consumer", "enabled": True,
             "required_capabilities": ["consume_sarif"], "credential_id": "consumer-reference",
             "configuration": {}},
        ]
        self.provider = Mock()
        self.provider.resolve.side_effect = test_discovery_dispatch.DiscoveryDispatchTests.resolve
        self.initialization = Mock(return_value=True)

    @staticmethod
    def validate_settings(plugin_id, kind, settings):
        """Validate the selected scanner configuration through its real schema."""
        if plugin_id == "example-scanner" and kind == "scanner":
            validate_megalinter_settings(settings)
        elif settings:
            raise AssertionError("unexpected synthetic integration settings")

    def effective(self, record=None):
        """Resolve inherited or edited project settings through actual policy."""
        validate_deployment(self.settings, validate_plugin_settings=self.validate_settings)
        if record is None:
            return resolve_configuration(self.settings)
        document = load_project_settings(self.f.identity, record)
        return resolve_configuration(self.settings, project=document, expected_project_id=record.project_id)

    def configuration(self, record=None):
        """Construct the current effective forge configuration."""
        return ForgeConfiguration(self.effective(record).settings, validate_plugin_settings=self.validate_settings)

    def discover(self):
        """Invoke synthetic executable discovery and reconcile a new run."""
        configuration = self.configuration()
        identity = capture_run_identity(self.registry, deployment_id="deployment", run_id=str(uuid4()))
        dispatch = dispatch_discovery(
            configuration, self.registry, run_identity=identity, working_directory=self.control,
            nonsecret={"LC_ALL": "C"}, provider=self.provider,
            authorize=lambda context, request, reference: CredentialGrant(context, reference),
            authorize_observation=lambda *_: True,
        )
        self.assertTrue(dispatch.complete)
        self.assertEqual(len(dispatch.attempts), 1)
        self.assertEqual(len(dispatch.attempts[0].repositories), 1)
        return reconcile_discovery(
            self.f.identity, registry_id=test_project_registration._REGISTRY,
            discovery_configuration=configuration, dispatch=dispatch, claims=(),
            current_deployment=lambda: self.settings, current_configuration=self.configuration,
            destinations_for=lambda _: (NameDestination("dd", self.f.lookup),),
            authorize_source=lambda *_: True, authorize_inventory=lambda *_: True,
            authorize_allocation=lambda *_: True, authorize_initialization=self.initialization,
            timeout_seconds=0,
        )

    def scan_plan(self, candidate):
        """Select exact checkout evidence and exercise current scan admission."""
        record, source = candidate.record, candidate.source
        access = select_checkout_access(
            self.configuration(record), source, request_id="checkout-" + uuid4().hex,
            authorize=lambda *_: True,
        )
        self.assertEqual(access.context.native_id, record.source.native_id)
        self.assertEqual(access.credential_id, "first-one-personal")
        self.assertEqual(source.revision_oid, "a" * 40)
        selected = resolve_megalinter_settings(
            self.effective(record), instance_id="scanner-one", plugin_id="example-scanner",
        )
        generation = new_generation_identity("deployment", str(uuid4()), record.project_id, selected.instance_id)
        plan = PlannedScan(ScanJob(generation, selected), None, ("SEMGREP",))
        work = ProjectWork("deployment", record.project_id, record.source, "scan", selected.instance_id,
                           "scan-" + uuid4().hex, True)
        decision, admitted = run_guarded_work(
            self.f.writer, work, current_configuration=self.configuration,
            current_observation=lambda _: (source.access[0], SourceObservation(
                source.source, source.metadata, source.clone_url, source.default_branch, source.fork, source.private)),
            authorize=lambda *_: True, execute=lambda owner, request: plan,
        )
        self.assertEqual(decision.status, EligibilityStatus.ALLOWED)
        self.assertIs(admitted, plan)
        return plan

    def only_pair(self, record):
        """Require exactly one durable registry record and UUID-keyed settings file."""
        self.assertEqual(self.f.reader.read().records, (record,))
        self.assertEqual(list((self.f.root / "registry/projects").iterdir()),
                         [self.f.root / "registry/projects" / (record.project_id + ".json")])
        self.assertEqual(list(self.f.settings.iterdir()), [self.f.path(record)])

    def test_zero_touch_repeated_discovery_and_scan_admission(self):
        """Onboard unseen identity, inherit defaults and preserve later operator edits."""
        first = self.discover()
        self.assertTrue(first.complete)
        candidate, = first.eligible
        record = candidate.record
        self.assertEqual((record.source.native_id, record.allocated_name, record.initialization_state),
                         ("42", "repo", "complete"))
        self.only_pair(record)
        path = self.f.path(record)
        document = json.loads(path.read_bytes())
        self.assertEqual(document, {"schema_version": 1, "deployment_id": "deployment",
                                    "project_id": record.project_id, "overrides": {}})
        selected = self.scan_plan(candidate).job.selected
        self.assertEqual((selected.workers, selected.timeout_seconds), (3, 120))
        document["overrides"] = {"workers": 2, "timeout_seconds": 90}
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        prior = path.read_bytes()
        self.f.lookup.reset_mock()
        second = self.discover()
        self.assertTrue(second.complete)
        retained, = second.eligible
        self.assertEqual(retained.record, record)
        self.only_pair(record)
        self.assertEqual(path.read_bytes(), prior)
        self.f.lookup.assert_not_called()
        selected = self.scan_plan(retained).job.selected
        self.assertEqual((selected.workers, selected.timeout_seconds), (2, 90))

    def retire(self, action, state):
        """Rediscover an explicitly retired owner without restoring or modifying it."""
        candidate, = self.discover().eligible
        record = candidate.record
        path = self.f.path(record)
        before = path.read_bytes()
        with self.f.writer.transaction() as transaction:
            retired = transaction.transition(record, LifecycleCommand(
                record.deployment_id, record.project_id, action, "fixture-operator", "retire fixture"),
                authorize=lambda *_: True)
        self.f.lookup.reset_mock()
        self.initialization.reset_mock()
        result = self.discover()
        self.assertTrue(result.complete)
        self.assertEqual(result.eligible, ())
        self.assertEqual(retired.lifecycle, state)
        self.only_pair(retired)
        self.assertEqual(path.read_bytes(), before)
        self.f.lookup.assert_not_called()
        self.initialization.assert_not_called()

    def test_archived_owner_remains_excluded(self):
        """Preserve an archived identity after successful repeated discovery."""
        self.retire("archive", "archived")

    def test_deleted_owner_remains_excluded(self):
        """Preserve a deleted identity after successful repeated discovery."""
        self.retire("delete", "deleted")

    def recover(self, boundary, present):
        """Interrupt initialization at one boundary and recover on a new dispatch."""
        with patch(boundary, side_effect=ApplicationError("synthetic interruption")):
            with self.assertRaises(ApplicationError):
                self.discover()
        pending, = self.f.reader.read().records
        self.assertEqual(pending.initialization_state, "pending")
        path = self.f.path(pending)
        self.assertEqual(path.exists(), present)
        before = None
        if present:
            document = json.loads(path.read_bytes())
            document["overrides"] = {"workers": 2}
            path.write_text(json.dumps(document, indent=2), encoding="utf-8")
            before = path.read_bytes()
        self.f.lookup.reset_mock()
        self.initialization.reset_mock()
        result = self.discover()
        self.assertTrue(result.complete)
        candidate, = result.eligible
        record = candidate.record
        self.assertEqual((record.project_id, record.allocated_name, record.initialization_state),
                         (pending.project_id, pending.allocated_name, "complete"))
        self.only_pair(record)
        self.f.lookup.assert_not_called()
        phases = [call.args[3] for call in self.initialization.call_args_list]
        self.assertIn("recover_existing" if present else "recover_missing", phases)
        self.assertIn("complete", phases)
        if present:
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.scan_plan(candidate).job.selected.workers, 2 if present else 3)

    def test_recovery_before_settings_publication(self):
        """Recover the original pending identity before settings were published."""
        self.recover("noctis_lorica.project_registration._create", False)

    def test_recovery_after_settings_publication(self):
        """Preserve original pending identity and edited settings after interruption."""
        self.recover("noctis_lorica.registry_mutation._Transaction.complete_initialization", True)
