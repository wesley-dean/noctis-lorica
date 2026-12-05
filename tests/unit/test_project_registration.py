"""Exercise recoverable local onboarding with actual registry and protected settings."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_lookup import LookupResult
from noctis_lorica.coordinated_names import AllocationRequest, NameDestination
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, _check
from noctis_lorica.project_registration import ProjectRegistrationError, register_project
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"


class ProjectRegistrationTests(unittest.TestCase):
    """Verify both sides of publication, no clobber and current authority."""

    def setUp(self):
        """Prepare protected local storage and independently selected fixture policy."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        self.identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        projects = self.root / "registry/projects"
        projects.mkdir(parents=True)
        marker = projects.parent / "identity"
        marker.write_bytes(registry_marker(self.identity, _REGISTRY))
        marker.chmod(0o600)
        (self.root / "locks").mkdir(mode=0o770)
        self.settings = self.root / "config/projects"
        self.settings.mkdir(parents=True, mode=0o700)
        self.reader = JsonRegistryReader(self.identity, registry_id=_REGISTRY)
        self.writer = JsonRegistryWriter(self.identity, registry_id=_REGISTRY, timeout_seconds=0)
        self.source = SourceBinding("forge", "native")
        self.metadata = SourceMetadata("org", "Example", False)
        self.lookup = Mock(return_value=LookupResult("missing"))
        self.request = AllocationRequest(self.source, self.metadata, (NameDestination("dd", self.lookup),))
        self.authorize = Mock(return_value=True)
        self.deployment = {"deployment_id": "deployment", "instances": []}

    def register(self, request=None):
        """Invoke the production composition with independently trusted test authority."""
        return register_project(
            self.identity, registry_id=_REGISTRY, request=request or self.request, claims=(),
            current_deployment=lambda: self.deployment, authorize_allocation=lambda *_: True,
            authorize_initialization=self.authorize, timeout_seconds=0,
        )

    def path(self, record):
        """Locate the exact UUID-keyed fixture settings."""
        return self.settings / (record.project_id + ".json")

    def pending(self):
        """Interrupt after the pending record but before any settings write."""
        with patch("noctis_lorica.project_registration._create",
                   side_effect=ApplicationError("synthetic interruption before settings")):
            with self.assertRaises(ApplicationError):
                self.register()
        record = self.reader.read().by_source(self.source)
        self.assertEqual(record.initialization_state, "pending")
        self.assertFalse(self.path(record).exists())
        return record

    def test_new_and_existing_preserve_edits(self):
        """Allocate once, publish minimal inherited settings, and keep operator edits."""
        first = self.register()
        self.assertEqual(first.status, "initialized")
        self.assertEqual(first.record.schema_version, 5)
        self.assertEqual(first.record.initialization_state, "complete")
        self.assertEqual(first.record.allocated_name, "example")
        path = self.path(first.record)
        document = json.loads(path.read_bytes())
        self.assertEqual(document, {"schema_version": 1, "deployment_id": "deployment",
                                    "project_id": first.record.project_id, "overrides": {}})
        document["overrides"] = {"workers": 2, "enabled": False}
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        original = path.read_bytes()
        self.lookup.reset_mock()
        again = self.register()
        self.assertEqual((again.status, again.record), ("existing", first.record))
        self.assertEqual(path.read_bytes(), original)
        self.lookup.assert_not_called()

    def test_interrupted_before_settings_and_pending_eligibility(self):
        """Pending is durable and cannot authorize work; recover with the same identity."""
        record = self.pending()
        callback = Mock(side_effect=AssertionError("pending must not invoke work authority"))
        work = ProjectWork("deployment", record.project_id, self.source, "scan", "scanner", "attempt", True)
        decision = _check(record, work, current_configuration=callback,
                          current_observation=callback, authorize=callback)
        self.assertEqual((decision.status, decision.reason),
                         (EligibilityStatus.DENIED, "project_initialization_pending"))
        callback.assert_not_called()
        self.authorize.return_value = False
        with self.assertRaises(ProjectRegistrationError):
            self.register()
        self.assertFalse(self.path(record).exists())
        self.authorize.return_value = True
        self.lookup.reset_mock()
        recovered = self.register()
        self.assertEqual(recovered.record.project_id, record.project_id)
        self.assertEqual(recovered.record.allocated_name, record.allocated_name)
        self.assertEqual(recovered.record.initialization_state, "complete")
        self.lookup.assert_not_called()

    def test_interrupted_after_settings_preserves_edits(self):
        """Recover a published settings file before final registry completion."""
        with patch("noctis_lorica.registry_mutation._Transaction.complete_initialization",
                   side_effect=ApplicationError("synthetic interrupted completion")):
            with self.assertRaises(ApplicationError):
                self.register()
        record = self.reader.read().by_source(self.source)
        self.assertEqual(record.initialization_state, "pending")
        path = self.path(record)
        document = json.loads(path.read_bytes())
        document["overrides"] = {"timeout_seconds": 75}
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        before = path.read_bytes()
        self.authorize.return_value = False
        with self.assertRaises(ApplicationError):
            self.register()
        self.authorize.return_value = True
        result = self.register()
        self.assertEqual(result.record.project_id, record.project_id)
        self.assertEqual(result.record.initialization_state, "complete")
        self.assertEqual(path.read_bytes(), before)

    def test_corrupt_pending_and_missing_established_settings(self):
        """Never replace malformed settings or regenerate a completed/legacy file."""
        record = self.pending()
        path = self.path(record)
        path.write_bytes(b'{"invalid": true}')
        path.chmod(0o600)
        with self.assertRaises(ApplicationError):
            self.register()
        self.assertEqual(path.read_bytes(), b'{"invalid": true}')
        self.assertEqual(self.reader.read().by_source(self.source), record)
        path.unlink()  # Explicit fixture repair, not application behavior.
        result = self.register()
        self.path(result.record).unlink()
        with self.assertRaisesRegex(ProjectRegistrationError, "established project settings missing"):
            self.register()
        self.assertFalse(path.exists())
        other = SourceBinding("forge", "legacy")
        with self.writer.transaction() as mutation:
            legacy = mutation.register(other, self.metadata, "legacy")
        request = AllocationRequest(other, self.metadata, ())
        with self.assertRaisesRegex(ProjectRegistrationError, "established project settings missing"):
            self.register(request)
        self.assertFalse(self.path(legacy).exists())

    def test_inactive_pending_never_reactivated(self):
        """Retain a deliberately deleted pending owner and perform no configuration I/O."""
        record = self.pending()
        with self.writer.transaction() as mutation:
            deleted = mutation.transition(record, LifecycleCommand(
                "deployment", record.project_id, "delete", "operator", "fixture deletion"),
                authorize=lambda *_: True)
        self.authorize.reset_mock()
        self.lookup.reset_mock()
        result = self.register()
        self.assertEqual((result.status, result.record), ("inactive", deleted))
        self.assertFalse(self.path(record).exists())
        self.authorize.assert_not_called()
        self.lookup.assert_not_called()

    def test_exclusive_publication_and_abandoned_stage(self):
        """Never replace a racing operator file or discard abandoned staging evidence."""
        record = self.pending()
        path = self.path(record)
        from noctis_lorica.generation_publication import _rename_noreplace

        def racing(parent, source, destination):
            """Insert a synthetic competing file immediately before exclusive rename."""
            document = {"schema_version": 1, "deployment_id": "deployment",
                        "project_id": record.project_id, "overrides": {"workers": 3}}
            path.write_text(json.dumps(document), encoding="utf-8")
            path.chmod(0o600)
            _rename_noreplace(parent, source, destination)

        with patch("noctis_lorica.project_registration._rename_noreplace", side_effect=racing):
            with self.assertRaises(ApplicationError):
                self.register()
        stage = self.settings / (".noctis-project-init-" + record.project_id)
        self.assertTrue(stage.exists())
        self.assertEqual(json.loads(path.read_bytes())["overrides"], {"workers": 3})
        prior = path.read_bytes(), stage.read_bytes()
        with self.assertRaises(ApplicationError):
            self.register()
        self.assertEqual((path.read_bytes(), stage.read_bytes()), prior)
        self.assertEqual(self.reader.read().by_source(self.source), record)

    def test_first_use_uuid_collision_is_not_adoption(self):
        """Reject orphan settings for a proposed new UUID before reservation."""
        project_id = "11111111-1111-4111-8111-111111111111"
        path = self.settings / (project_id + ".json")
        path.write_text(json.dumps({"schema_version": 1, "deployment_id": "deployment",
                                    "project_id": project_id, "overrides": {}}), encoding="utf-8")
        path.chmod(0o600)
        before = path.read_bytes()
        with patch("noctis_lorica.registry_mutation.new_project_id", return_value=project_id):
            with self.assertRaises(ApplicationError):
                self.register()
        self.assertEqual(self.reader.read().records, ())
        self.assertEqual(path.read_bytes(), before)

    def test_denial_before_completion(self):
        """A revoked completion grant leaves pending identity and published settings."""
        self.authorize.side_effect = lambda snapshot, request, record, phase, settings: phase != "complete"
        with self.assertRaises(ApplicationError):
            self.register()
        record = self.reader.read().by_source(self.source)
        self.assertEqual(record.initialization_state, "pending")
        before = self.path(record).read_bytes()
        self.authorize.side_effect = None
        self.assertEqual(self.register().record.project_id, record.project_id)
        self.assertEqual(self.path(record).read_bytes(), before)
