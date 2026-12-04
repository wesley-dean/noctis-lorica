"""Exercise durable intent and ambiguity using synthetic remote collaborators."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore, CheckpointStoreError
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.remote_operation import RemoteAssessment, RemoteOperation, RemoteOperationError
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
PROJECT = "f5ca3918-ea18-43d3-b5ba-05031525f35a"
TIME = "2026-12-04T02:00:00.000000Z"
DIGEST = "a" * 64


class RemoteOperationTests(unittest.TestCase):
    """Use the actual local store and synthetic remote effects."""

    def setUp(self):
        """Prepare protected storage, original run and explicit pending operation."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        for name in ("locks", "runs"):
            (root / name).mkdir(mode=0o700)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        settings = json.loads(fixture.read_bytes())
        settings["storage"]["root"] = str(root)
        for item in settings["instances"]:
            item["configuration"] = {}
        effective = resolve_configuration(settings)
        deployment, run_id = settings["deployment_id"], new_run_id()
        (root / MARKER_NAME).write_bytes(storage_marker(deployment, STORAGE))
        identity = preflight_storage(root, deployment_id=deployment, storage_id=STORAGE)
        configuration = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"))
        instances = tuple(sorted((InstanceIdentity(item["id"], item["plugin"], item["kind"], "1", 1,
            tuple(item["required_capabilities"]), f"/opt/noctis/{item['plugin']}/plugin.json",
            "plugin", DIGEST, DIGEST, 0o600, 0o700) for item in effective.settings["instances"]),
            key=lambda item: item.instance_id))
        header = RunStore(identity).create(build_run_header(storage_id=STORAGE,
            configuration=configuration, plugins=RunPluginIdentity(deployment, run_id, instances),
            created_at=TIME, phases=("discovery", "scan", "consume"),
            inventory_run_id=run_id, inventory_sha256=None))
        self.key = CheckpointKey(deployment, run_id, "consume", "consume_sarif", project_id=PROJECT,
                                 instance_id="consumer-one", scanner_instance_id="scanner-one",
                                 analyzer_id="SEMGREP")
        self.store = CheckpointStore(identity)
        self.pending = self.store.create(self.key, header_sha256=header.sha256, timestamp=TIME)
        self.wrapper = RemoteOperation(identity, clock=lambda: TIME)
        self.generation = {"run_id": run_id, "generation_id": new_run_id(),
                           "manifest_sha256": DIGEST, "artifact_path": "sarif/example.sarif",
                           "artifact_sha256": "b" * 64}
        self.bindings = {"project": "10", "context": "20", "stream": None}
        self.authorize = Mock(return_value=True)
        self.freshness = Mock(return_value=True)
        self.invoke = Mock(return_value=object())
        self.verify = Mock(return_value=RemoteAssessment("confirmed", ("10", "20", "30"), "operation-1"))

    def execute(self, checkpoint=None, **kwargs):
        """Execute using independent mock guards and the explicitly selected digest."""
        current = self.pending if checkpoint is None else checkpoint
        options = {"expected_sha256": current.sha256, "generation": self.generation,
                   "bindings": self.bindings, "authorize": self.authorize, "freshness": self.freshness,
                   "invoke": self.invoke, "verify": self.verify}
        options.update(kwargs)
        return self.wrapper.execute(self.key, **options)

    def test_intent_precedes_mutation_and_verified_success(self):
        """Remote collaborators observe exact durable intent before confirmed outcome."""
        def invoke(running):
            """Check actual persisted intent before a fictional external mutation."""
            self.assertEqual(self.store.load(self.key), running)
            self.assertEqual(running.state, "running")
            self.assertEqual(running.current["generation"], self.generation)
            return "synthetic accepted submission"

        self.invoke.side_effect = invoke
        result = self.execute()
        self.assertEqual(result.state, "success")
        self.assertEqual(result.current["bindings"]["stream"], "30")
        self.assertEqual(result.current["remote_operation_id"], "operation-1")
        self.assertEqual(self.store.load(self.key), result)
        with self.assertRaises(RemoteOperationError):
            self.execute(result, retry=True)
        self.invoke.assert_called_once()

    def test_failed_intent_publication_never_calls_remote(self):
        """Unconfirmed local intent prevents any mutation or verification."""
        with patch.object(self.wrapper._store, "update", side_effect=CheckpointStoreError("failure")):
            with self.assertRaises(RemoteOperationError):
                self.execute()
        self.invoke.assert_not_called()
        self.verify.assert_not_called()
        self.assertEqual(self.store.load(self.key), self.pending)

    def test_guard_denial_and_explicit_definite_failure_retry(self):
        """Only explicit no-effect evidence permits a separately authorized retry."""
        self.freshness.return_value = False
        blocked = self.execute()
        self.assertEqual(blocked.state, "failed")
        self.invoke.assert_not_called()
        self.freshness.return_value = True
        self.verify.return_value = RemoteAssessment("no_effect")
        with self.assertRaises(RemoteOperationError):
            self.execute(blocked)
        failed = self.execute(blocked, retry=True)
        self.assertEqual(failed.state, "failed")
        self.verify.return_value = RemoteAssessment("confirmed", ("10", "20", "30"))
        success = self.execute(failed, retry=True)
        self.assertEqual(success.state, "success")
        self.assertEqual(self.invoke.call_count, 2)

    def test_opaque_acceptance_rejection_and_invalid_verification(self):
        """Unverified submission or rejection is indeterminate, not retryable."""
        self.verify.return_value = object()
        outcome = self.execute()
        self.assertEqual(outcome.state, "indeterminate")
        with self.assertRaises(RemoteOperationError):
            self.execute(outcome, retry=True)
        self.invoke.assert_called_once()

    def test_invocation_exception_is_indeterminate(self):
        """An exception after invocation begins does not establish no effect."""
        self.invoke.side_effect = RuntimeError("private response")
        outcome = self.execute()
        self.assertEqual(outcome.state, "indeterminate")
        self.verify.assert_not_called()
        self.assertNotIn(b"private response", outcome.record)

    def test_crash_before_call(self):
        """Interruption after durable intent blocks replay even before external call."""
        self.authorize.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        running = self.store.load(self.key)
        self.assertEqual(running.state, "running")
        self.invoke.assert_not_called()
        with self.assertRaises(RemoteOperationError):
            self.execute(running, retry=True)
        with self.assertRaises(RemoteOperationError):
            self.wrapper.mark_abandoned(self.key, expected_sha256=running.sha256,
                                        quiescent=lambda _: False)
        uncertain = self.wrapper.mark_abandoned(self.key, expected_sha256=running.sha256,
                                                quiescent=lambda _: True)
        self.assertEqual(uncertain.state, "indeterminate")

    def test_accept_then_crash_before_checkpoint(self):
        """Simulate accepted mutation and missing local outcome; never repeat it."""
        accepted = []

        def invoke(running):
            """Record fictional external effect before simulated process interruption."""
            accepted.append(running.current["attempt_id"])
            return object()

        self.invoke.side_effect = invoke
        self.verify.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        running = self.store.load(self.key)
        self.assertEqual(running.state, "running")
        outcome = self.wrapper.mark_abandoned(self.key, expected_sha256=running.sha256,
                                              quiescent=lambda _: True)
        self.assertEqual(outcome.state, "indeterminate")
        with self.assertRaises(RemoteOperationError):
            self.execute(outcome, retry=True)
        self.assertEqual(len(accepted), 1)
