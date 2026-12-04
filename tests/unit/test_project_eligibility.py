"""Verify current project work eligibility using isolated registry fixtures."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from noctis_lorica.credentials import OperationContext
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, run_guarded_work
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.storage_preflight import preflight_storage, storage_marker


class ProjectEligibilityTests(unittest.TestCase):
    """Exercise changed lifecycle and policy between planned and current work."""

    def setUp(self) -> None:
        """Create a synthetic initialized local registry and current settings."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        storage_id = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
        registry_id = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
        (root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", storage_id))
        identity = preflight_storage(root, deployment_id="deployment", storage_id=storage_id)
        projects = root / "registry/projects"
        projects.mkdir(parents=True)
        marker = projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, registry_id))
        marker.chmod(0o600)
        (root / "locks").mkdir(mode=0o770)
        self.writer = JsonRegistryWriter(identity, registry_id=registry_id, timeout_seconds=1)
        self.reader = JsonRegistryReader(identity, registry_id=registry_id)
        source = SourceBinding("forge", "42")
        metadata = SourceMetadata("org", "repo", False)
        with self.writer.transaction() as transaction:
            self.original = transaction.register(source, metadata, "allocated")
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.minimal.json"
        self.settings = json.loads(fixture.read_bytes())
        self.settings.update(deployment_id="deployment", enabled=True)
        self.settings["policy"]["allowed_consumers"] = ["dd"]
        self.settings["instances"] = [
            {"id": "forge-one", "plugin": "synthetic", "kind": "forge",
             "enabled": True, "configuration": {}, "required_capabilities": ["checkout"],
             "forge_instance_id": "forge", "accounts": [
                 {"id": "personal", "credential_id": "reference", "namespaces": ["org"],
                  "include": ["*"], "exclude": []}]},
            {"id": "scanner", "plugin": "synthetic-scanner", "kind": "scanner",
             "enabled": True, "configuration": {}, "required_capabilities": ["scan"]},
            {"id": "dd", "plugin": "synthetic-consumer", "kind": "consumer",
             "enabled": True, "configuration": {}, "required_capabilities": ["consume_sarif"],
             "credential_id": "dd-reference"},
        ]
        self.context = OperationContext(
            "deployment", "forge-one", "forge", "discover_repositories", "observed-1",
            forge_instance_id="forge", account_id="personal", namespace="org",
        )
        self.observation = SourceObservation(
            source, metadata, "https://forge.example.invalid/org/repo.git", "main", False, False,
        )
        self.authorize = Mock(return_value=True)
        self.execute = Mock(return_value="completed")

    def run_work(self, work: ProjectWork):
        """Invoke the real guard with fresh synthetic policy and evidence.

        :param work: Explicit planned work.
        :returns: Eligibility decision and optional execution result.
        """
        return run_guarded_work(
            self.writer, work, current_configuration=lambda record: ForgeConfiguration(self.settings),
            current_observation=lambda record: (self.context, self.observation),
            authorize=self.authorize, execute=self.execute,
        )

    def work(self, operation: str = "scan", instance_id: str = "scanner",
             required: bool = True) -> ProjectWork:
        """Build work from the originally planned record, not current state.

        :param operation: Consequential operation.
        :param instance_id: Exact selected instance.
        :param required: Whether this is outstanding required work.
        :returns: Explicit work request.
        """
        return ProjectWork("deployment", self.original.project_id, self.original.source,
                           operation, instance_id, "attempt-1", required)

    def test_each_operation_and_history(self) -> None:
        """Admit each explicit operation; leave existing history untouched."""
        completed = []
        for operation, instance in (("checkout", "forge-one"), ("scan", "scanner"),
                                    ("provision", "dd"), ("import", "dd"), ("replay", "dd")):
            with self.subTest(operation=operation):
                work = self.work(operation, instance)
                decision, value = self.run_work(work)
                self.assertEqual(decision.status, EligibilityStatus.ALLOWED)
                self.assertEqual(value, "completed")
                self.execute.assert_called_with(self.original, work)
                completed.append(value)
        self.settings["instances"][0]["accounts"][0]["exclude"] = ["*"]
        decision, value = self.run_work(self.work())
        self.assertEqual(decision.status, EligibilityStatus.DENIED)
        self.assertIsNone(value)
        self.assertEqual(self.execute.call_count, 5)
        self.assertEqual(completed, ["completed"] * 5)
        self.assertEqual(self.reader.read().records, (self.original,))

    def test_current_inactive_lifecycle(self) -> None:
        """Skip inactive candidates and fail outstanding required work."""
        command = LifecycleCommand("deployment", self.original.project_id, "archive",
                                   "fixture-actor", "fixture reason")
        with self.writer.transaction() as transaction:
            archived = transaction.transition(self.original, command, authorize=lambda *args: True)
        for required, expected in ((False, EligibilityStatus.EXCLUDED),
                                   (True, EligibilityStatus.DENIED)):
            decision, value = self.run_work(self.work(required=required))
            self.assertEqual(decision.status, expected)
            self.assertEqual(decision.reason, "inactive")
            self.assertIsNone(value)
        self.authorize.assert_not_called()
        self.execute.assert_not_called()
        self.assertEqual(self.reader.read().records, (archived,))

    def test_revoked_scope_and_destination(self) -> None:
        """Apply current source and destination restrictions, not old snapshots."""
        self.settings["instances"][0]["accounts"][0]["include"] = []
        for required, expected in ((False, EligibilityStatus.EXCLUDED),
                                   (True, EligibilityStatus.DENIED)):
            decision, _ = self.run_work(self.work(required=required))
            self.assertEqual(decision.status, expected)
            self.assertEqual(decision.reason, "not_included")
        self.settings["instances"][0]["accounts"][0]["include"] = ["*"]
        self.settings["policy"]["allowed_consumers"] = []
        decision, _ = self.run_work(self.work("replay", "dd"))
        self.assertEqual(decision.status, EligibilityStatus.DENIED)
        self.assertEqual(decision.reason, "instance_disabled_or_unapproved")
        self.settings["policy"]["allowed_consumers"] = ["dd"]
        self.settings["instances"][2]["enabled"] = False
        decision, _ = self.run_work(self.work("import", "dd"))
        self.assertEqual(decision.status, EligibilityStatus.DENIED)
        self.authorize.assert_not_called()
        self.execute.assert_not_called()

    def test_stale_observation_and_independent_denial(self) -> None:
        """Reject mismatched source evidence and unavailable exact authority."""
        original = self.observation
        self.observation = replace(original, source=SourceBinding("forge", "43"))
        decision, _ = self.run_work(self.work())
        self.assertEqual(decision.reason, "observation_mismatch")
        self.observation = original
        self.authorize.return_value = False
        decision, _ = self.run_work(self.work(required=False))
        self.assertEqual(decision.status, EligibilityStatus.DENIED)
        self.assertEqual(decision.reason, "authorization_denied")
        self.authorize.side_effect = RuntimeError("sensitive synthetic detail")
        decision, _ = self.run_work(self.work())
        self.assertEqual(decision.reason, "authority_unavailable")
        self.assertNotIn("sensitive", repr(decision))
        self.execute.assert_not_called()

    def test_missing_or_changed_source_target(self) -> None:
        """Never substitute a different project or source for planned work."""
        work = self.work()
        for changed in (replace(work, project_id="cccccccc-cccc-4ccc-cccc-cccccccccccc"),
                        replace(work, source=SourceBinding("forge", "43"))):
            decision, _ = self.run_work(changed)
            self.assertEqual(decision.status, EligibilityStatus.DENIED)
            self.assertEqual(decision.reason, "target_mismatch")
        self.authorize.assert_not_called()
        self.execute.assert_not_called()

    def test_registry_release_failure_prevents_execution(self) -> None:
        """Do not execute if the registry scope cannot exit normally."""
        from contextlib import contextmanager

        class FailedRelease:
            """Fixture port whose transaction fails after yielding a snapshot."""

            @contextmanager
            def transaction(self):
                """Yield the real scope, then simulate a failed release."""
                with writer.transaction() as transaction:
                    yield transaction
                raise RuntimeError("synthetic release failure")

        writer = self.writer
        with self.assertRaises(RuntimeError):
            run_guarded_work(
                FailedRelease(), self.work(),
                current_configuration=lambda record: ForgeConfiguration(self.settings),
                current_observation=lambda record: (self.context, self.observation),
                authorize=self.authorize, execute=self.execute,
            )
        self.execute.assert_not_called()
