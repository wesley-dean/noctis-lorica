"""Exercise durable discovery composition with real synthetic forge subprocesses."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.coordinated_names import NameDestination
from noctis_lorica.credentials import CredentialGrant, OperationContext
from noctis_lorica.managed_discovery import ManagedDiscovery, ManagedDiscoveryError
from noctis_lorica.outcome_aggregation import (
    ExpectedWork, OperationalStatus, WorkHistory, WorkKey, aggregate_outcomes,
)
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.run_header import _canonical, build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.source_reconciliation import SourceObservation
from plugin_conformance import installed_plugin
from test_checkpoint import TIME
import test_discovery_dispatch
import test_project_registration
import test_zero_touch_onboarding


class ManagedDiscoveryTests(unittest.TestCase):
    """Verify partial discovery, durable restart and independent scan-plan aggregation."""

    def setUp(self):
        """Provision protected local registry and pinned synthetic implementations."""
        self.f = test_zero_touch_onboarding.ZeroTouchOnboardingTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.identity = self.f.f.identity
        (self.f.f.root / "runs").mkdir(mode=0o700)
        self.f.settings["instances"][0]["accounts"].append(
            {"id": "broken", "credential_id": "first-one-broken",
             "namespaces": ["broken"], "include": ["*"], "exclude": []})
        fixtures = []
        bindings = []
        for item in self.f.settings["instances"]:
            manifest = json.loads(test_discovery_dispatch._manifest(item["plugin"]))
            manifest["type"] = item["kind"]
            if item["kind"] != "forge":
                manifest["capabilities"] = item["required_capabilities"]
            fixture = self.enterContext(installed_plugin(
                json.dumps(manifest).encode(), test_discovery_dispatch._executable(item["plugin"])))
            fixtures.append(fixture)
            bindings.append(InstanceBinding(item["id"], item["plugin"], item["kind"],
                                            tuple(item["required_capabilities"])))
        observations = discover_plugins([item.search_root for item in fixtures],
                                        excluded_roots=[item.control for item in fixtures])
        self.registry = InMemoryPluginRegistry(observations, bindings)
        self.control = fixtures[0].control
        self.integrity = Mock(return_value=True)
        self.contained = Mock(return_value=True)
        self.allow = lambda *_: True
        self.registry_id = test_project_registration._REGISTRY

    def header(self):
        """Create a new exact original header from independently pinned configuration."""
        run = new_run_id()
        header = build_run_header(
            storage_id=self.identity.storage_id, created_at=TIME,
            configuration=capture_configuration_snapshot(
                self.f.effective(), base_directory=Path("/etc/noctis"),
                validate_plugin_settings=self.f.validate_settings),
            plugins=capture_run_identity(self.registry, deployment_id="deployment", run_id=run),
            phases=("discovery", "scan"), inventory_run_id=run, inventory_sha256=None,
            validate_plugin_settings=self.f.validate_settings)
        return RunStore(self.identity, validate_plugin_settings=self.f.validate_settings).create(header)

    def manager(self, header):
        """Open a fresh exact managed discovery composition."""
        return ManagedDiscovery(
            self.identity, run_id=header.run_id, header_sha256=header.sha256,
            authorize=self.allow, integrity_verified=self.integrity, quiescent=self.allow,
            contained=self.contained, validate_plugin_settings=self.f.validate_settings)

    def execute(self, manager, header):
        """Run real dispatch and registry reconciliation with fictional external authority."""
        def authorize(context, request, reference):
            """Check running intent is durable before any plugin credential grant."""
            key = CheckpointKey(header.deployment_id, header.run_id, "discovery", "phase")
            observed = CheckpointStore(
                self.identity, validate_plugin_settings=self.f.validate_settings).load(key)
            self.assertEqual(observed.state, "running")
            self.assertEqual(observed.current["reason"], "started")
            return CredentialGrant(context, reference)

        return manager.execute(
            expected_checkpoint_sha256=None, timestamp=lambda: TIME,
            registry=self.registry, working_directory=self.control,
            dispatch_options={"nonsecret": {"LC_ALL": "C"}, "provider": self.f.provider,
                              "authorize": authorize, "authorize_observation": self.allow},
            reconciliation_options={
                "registry_id": self.registry_id, "claims": (),
                "current_deployment": lambda: self.f.settings,
                "current_configuration": self.f.configuration,
                "destinations_for": lambda _: (NameDestination("dd", self.f.f.lookup),),
                "authorize_source": self.allow, "authorize_inventory": self.allow,
                "authorize_allocation": self.allow, "authorize_initialization": self.f.initialization,
                "timeout_seconds": 0},
            authorize_retention=self.allow)

    def observation(self, record):
        """Provide independently current fictional observation within the original account."""
        context = OperationContext("deployment", "first-one", "forge", "discover_repositories",
                                   "current-observation", "installation-first-one", "personal", "org")
        return context, SourceObservation(record.source, record.metadata,
                                         "https://forge.example.invalid/org/repo.git", "main", False, True)

    def plan(self, manager, result, *, independent=None):
        """Apply current real registry/policy checks and exact candidate authority."""
        return manager.plan_scans(
            result, scanner_instance_id="scanner-one", registry_id=self.registry_id,
            current_configuration=self.f.configuration, current_observation=self.observation,
            authorize_candidate=self.allow, independent=self.allow if independent is None else independent)

    def resume(self, manager, result):
        """Select the exact terminal checkpoint and immutable inventory references."""
        return manager.resume(checkpoint_sha256=result.checkpoint_sha256, attempt_id=result.attempt_id,
                              inventory_sha256=result.inventory_sha256)

    def test_partial_restart_and_successful_independent_scan_outcome(self):
        """Keep required discovery failed despite one independently successful scan."""
        header = self.header()
        manager = self.manager(header)
        result = self.execute(manager, header)
        self.assertEqual(result.disposition, "partial")
        self.assertEqual(result.history.outcomes[-1], ProcessingOutcome.LOCAL_PARTIAL)
        records = self.f.f.reader.read().records
        self.assertEqual(len(records), 1)
        settings_path = self.f.f.path(records[0])
        before = settings_path.read_bytes()
        self.f.provider.reset_mock()
        fresh = self.manager(header)
        self.assertEqual(self.resume(fresh, result), result)
        self.f.provider.resolve.assert_not_called()
        self.assertEqual(self.f.f.reader.read().records, records)
        self.assertEqual(settings_path.read_bytes(), before)
        plan = self.plan(fresh, result)
        self.assertEqual(plan.required_projects, (records[0].project_id,))
        candidate, = plan.candidates
        self.assertEqual(candidate.status, EligibilityStatus.ALLOWED)
        row = candidate.document()
        self.assertEqual(row["observation"]["revision"]["oid"], "a" * 40)
        self.assertEqual(row["access"][0]["credential_id"], "first-one-personal")
        key = WorkKey(header.deployment_id, header.run_id, "scan", records[0].project_id)
        integrity = WorkKey(header.deployment_id, header.run_id, "scan", "portfolio-integrity")
        # Synthetic independently verified scan outcome; no scanner is invoked.
        scan = aggregate_outcomes(
            deployment_id=header.deployment_id, run_id=header.run_id,
            expected=(ExpectedWork(key, WorkScope.PROJECT, True),
                      ExpectedWork(integrity, WorkScope.DEPLOYMENT, True)),
            histories=(WorkHistory(key, (ProcessingOutcome.COMPLETE,)),
                       WorkHistory(integrity, (ProcessingOutcome.COMPLETE,))), plan_verified=True)
        combined = fresh.aggregate(result, plan=plan, scan_outcomes=scan,
                                   verify_plan=self.allow, verify_scan_outcomes=self.allow)
        self.assertEqual(combined.status, OperationalStatus.FAILURE)
        self.assertTrue(combined.units[0].failed)
        self.assertTrue(all(not unit.failed for unit in combined.units[1:]))
        self.assertEqual(fresh.aggregate(result, plan=plan, verify_plan=self.allow).status,
                         OperationalStatus.FAILURE)
        modified = candidate.document()
        modified["observation"]["revision"]["oid"] = "b" * 40
        changed = replace(plan, candidates=(replace(candidate, record=_canonical(modified)),))
        with self.assertRaises(ManagedDiscoveryError):
            fresh.aggregate(result, plan=changed, verify_plan=self.allow)
        with self.assertRaises(ManagedDiscoveryError):
            fresh.aggregate(result, plan=plan, scan_outcomes=scan,
                            verify_plan=self.allow, verify_scan_outcomes=lambda *_: False)
        with self.assertRaises(ManagedDiscoveryError):
            fresh.resume(checkpoint_sha256=result.checkpoint_sha256, attempt_id=new_run_id(),
                         inventory_sha256=result.inventory_sha256)
        with self.assertRaises(ManagedDiscoveryError):
            self.execute(fresh, header)
        self.f.provider.resolve.assert_not_called()

    def test_failed_empty_never_becomes_success(self):
        """Retain failure even with no eligible candidates or scan outcomes."""
        self.f.settings["instances"][0]["accounts"] = self.f.settings["instances"][0]["accounts"][1:]
        header = self.header()
        manager = self.manager(header)
        result = self.execute(manager, header)
        self.assertEqual(result.disposition, "failed")
        self.assertEqual(result.history.outcomes[-1], ProcessingOutcome.LOCAL_FAILURE)
        self.assertEqual(self.f.f.reader.read().records, ())
        plan = self.plan(manager, result)
        self.assertEqual(plan.required_projects, ())
        self.assertEqual(manager.aggregate(result, plan=plan, verify_plan=self.allow).status,
                         OperationalStatus.FAILURE)

    def test_independence_and_integrity_required(self):
        """Do not admit a candidate without independent current protection."""
        header = self.header()
        manager = self.manager(header)
        result = self.execute(manager, header)
        denied = self.plan(manager, result, independent=lambda *_: False)
        self.assertEqual(denied.required_projects, ())
        self.assertEqual(denied.candidates[0].status, EligibilityStatus.DENIED)
        self.integrity.return_value = False
        with self.assertRaises(ManagedDiscoveryError):
            self.plan(manager, result)
        with self.assertRaises(ManagedDiscoveryError):
            self.resume(manager, result)

    def test_uncertain_publication_never_restarts_dispatch(self):
        """Leave running/prepared unresolved on interruption and require recovery."""
        header = self.header()
        manager = self.manager(header)
        with patch("noctis_lorica.discovery_inventory_store._rename_noreplace", side_effect=OSError("fixture")):
            with self.assertRaises(ManagedDiscoveryError):
                self.execute(manager, header)
        key = CheckpointKey(header.deployment_id, header.run_id, "discovery", "phase")
        checkpoint = CheckpointStore(
            self.identity, validate_plugin_settings=self.f.validate_settings).load(key)
        self.assertEqual(checkpoint.state, "running")
        self.assertEqual(checkpoint.current["reason"], "prepared")
        records = self.f.f.reader.read().records
        self.f.provider.reset_mock()
        with self.assertRaises(ManagedDiscoveryError):
            self.execute(manager, header)
        self.f.provider.resolve.assert_not_called()
        self.assertEqual(self.f.f.reader.read().records, records)
