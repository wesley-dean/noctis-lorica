"""Verify authorized source reconciliation on isolated local registry storage."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand, RegistryMutationError
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.source_reconciliation import reconcile_source
from noctis_lorica.storage_preflight import preflight_storage, storage_marker


class SourceReconciliationTests(unittest.TestCase):
    """Exercise identity continuity, current policy and durable field protection."""

    def setUp(self) -> None:
        """Provision an isolated initialized registry and synthetic current policy."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        storage_id = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
        registry_id = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", storage_id))
        identity = preflight_storage(self.root, deployment_id="deployment", storage_id=storage_id)
        projects = self.root / "registry/projects"
        projects.mkdir(parents=True)
        marker = projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, registry_id))
        marker.chmod(0o600)
        (self.root / "locks").mkdir(mode=0o770)
        self.reader = JsonRegistryReader(identity, registry_id=registry_id)
        self.writer = JsonRegistryWriter(identity, registry_id=registry_id, timeout_seconds=1)
        self.source = SourceBinding("forge", "42")
        self.metadata = SourceMetadata("org", "repo", False)
        with self.writer.transaction() as transaction:
            original = transaction.register(self.source, self.metadata, "allocated")
        self.original = replace(original, consumer_bindings=(
            ConsumerBinding("dd", "project", "product-42", None, None),
        ))
        with self.writer.transaction() as transaction:
            transaction.update(original, self.original)
        self.record_path = projects / (original.project_id + ".json")
        root = Path(__file__).resolve().parents[2]
        self.settings = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        self.settings.update(deployment_id="deployment", enabled=True)
        self.settings["instances"] = [{
            "id": "configured-forge", "plugin": "synthetic", "kind": "forge",
            "enabled": True, "required_capabilities": ["discover_repositories"],
            "configuration": {}, "forge_instance_id": "forge",
            "accounts": [{"id": "personal", "credential_id": "reference",
                          "namespaces": ["org", "new/team"], "include": ["*"], "exclude": []}],
        }]

    def current_configuration(self) -> ForgeConfiguration:
        """Return current fixture settings rather than a cached policy.

        :returns: Fresh validated configuration snapshot.
        """
        return ForgeConfiguration(self.settings)

    @staticmethod
    def observation(namespace: str = "org", name: str = "renamed",
                    native_id: str = "42") -> dict:
        """Return a fictional normalized repository observation.

        :param namespace: Current observed namespace.
        :param name: Current observed name.
        :param native_id: Exact native repository identifier.
        :returns: Fresh normalized observation.
        """
        return {
            "native_id": native_id, "namespace": namespace, "name": name,
            "canonical_path": f"{namespace}/{name}",
            "clone_url": f"https://forge.example.invalid/{namespace}/{name}.git",
            "default_branch": "develop", "source_state": "unresolved", "revision": None,
            "archived": False, "fork": False, "private": False,
        }

    def reconcile(self, observation: dict, *, installation: str = "forge",
                  authorize=lambda *args: True):
        """Run the real use case with explicitly synthetic authorization.

        :param observation: Normalized fixture.
        :param installation: Selected forge installation.
        :param authorize: Synthetic independent authorization callback.
        :returns: Reconciliation result or no match.
        """
        context = OperationContext(
            "deployment", "configured-forge", "forge", "discover_repositories",
            "request-1", forge_instance_id=installation, account_id="personal",
            namespace=observation["namespace"],
        )
        return reconcile_source(self.writer, context, observation,
                                current_configuration=self.current_configuration,
                                authorize=authorize)

    def test_rename_and_transfer_preserve_identity(self) -> None:
        """Refresh only metadata, preserving UUID, names and consumer bindings."""
        for namespace, name in (("org", "renamed"), ("new/team", "transferred")):
            with self.subTest(namespace=namespace):
                observation = self.observation(namespace, name)
                result = self.reconcile(observation)
                expected = replace(self.original, metadata=SourceMetadata(namespace, name, False))
                self.assertEqual(result.record, expected)
                self.assertEqual(self.reader.read().records, (expected,))
                self.assertEqual(result.observation.clone_url, observation["clone_url"])
                self.assertEqual(result.observation.default_branch, "develop")
                document = json.loads(self.record_path.read_bytes())
                self.assertEqual(set(document["metadata"]), {"namespace", "name", "archived"})
                self.assertNotIn(observation["clone_url"], self.record_path.read_text())
                self.assertEqual(self.reconcile(observation).record, expected)

    def test_denials_and_current_policy(self) -> None:
        """Deny changed scope, untrusted observations and invalid access metadata."""
        before = self.record_path.read_bytes()
        self.settings["instances"][0]["accounts"][0]["namespaces"] = ["org"]
        with self.assertRaises(RegistryMutationError):
            self.reconcile(self.observation("new/team"))
        with self.assertRaises(RegistryMutationError):
            self.reconcile(self.observation(), authorize=lambda *args: False)
        with self.assertRaises(ApplicationError):
            self.reconcile(dict(self.observation(), clone_url="https://user:secret@example.invalid/repo"))
        self.settings["instances"][0]["accounts"][0]["exclude"] = ["org/renamed"]
        with self.assertRaises(RegistryMutationError):
            self.reconcile(self.observation())
        self.assertEqual(self.record_path.read_bytes(), before)

    def test_recreated_path_and_other_installation_do_not_match(self) -> None:
        """Never use a reused name or an unscoped native ID as identity."""
        before = self.record_path.read_bytes()
        self.assertIsNone(self.reconcile(self.observation(name="repo", native_id="43")))
        other = dict(self.settings["instances"][0], forge_instance_id="other")
        self.settings["instances"] = [other]
        self.assertIsNone(self.reconcile(self.observation(name="repo"), installation="other"))
        self.assertEqual(self.record_path.read_bytes(), before)
        self.assertEqual(self.reader.read().records, (self.original,))

    def test_inactive_owner_is_not_reactivated(self) -> None:
        """Preserve lifecycle and audit history without rewriting inactive owners."""
        command = LifecycleCommand("deployment", self.original.project_id, "archive",
                                   "fixture-actor", "fixture reason")
        with self.writer.transaction() as transaction:
            archived = transaction.transition(self.original, command, authorize=lambda *args: True)
        before = self.record_path.read_bytes()
        with self.assertRaises(RegistryMutationError):
            self.reconcile(self.observation())
        self.assertEqual(self.record_path.read_bytes(), before)
        self.assertEqual(self.reader.read().records, (archived,))
