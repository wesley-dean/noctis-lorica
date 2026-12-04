"""Exercise durable intent and ambiguity using synthetic remote collaborators."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.checkpoint import CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore, CheckpointStoreError
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.stream_order import StreamOrdering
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
        self.identity, self.configuration, self.instances = identity, configuration, instances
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
        initialize_generation_order(identity, PROJECT, "scanner-one", authorize_empty=lambda _: True)
        StreamOrdering(identity).initialize(self.key, authorize_empty=lambda _: True)
        self.record_scan(header, self.generation)
        self.bindings = {"project": "10", "context": "20", "stream": None}
        self.authorize = Mock(return_value=True)
        self.freshness = Mock(return_value=True)
        self.invoke = Mock(return_value=object())
        self.verify = Mock(return_value=RemoteAssessment("confirmed", ("10", "20", "30"), "operation-1"))

    def record_scan(self, header, generation):
        """Record a synthetic reserved and confirmed scan for delivery tests."""
        key = CheckpointKey(header.deployment_id, header.run_id, "scan", "scan",
                            project_id=PROJECT, instance_id="scanner-one")
        pending = self.store.create(key, header_sha256=header.sha256, timestamp=TIME)
        evidence = dict(generation, manifest_sha256=None, artifact_path=None, artifact_sha256=None)
        running = self.store.update(key, expected_sha256=pending.sha256,
            event=dict(pending.current, state="running", reason="started", attempt_id=new_attempt_id(),
                       generation=evidence))
        return self.store.update(key, expected_sha256=running.sha256,
            event=dict(running.current, state="success", reason="confirmed",
                       generation=dict(evidence, manifest_sha256=generation["manifest_sha256"])))

    def another_run(self):
        """Allocate a separate fictional run and its newer reserved generation."""
        run_id = new_run_id()
        header = RunStore(self.identity).create(build_run_header(storage_id=STORAGE,
            configuration=self.configuration, plugins=RunPluginIdentity(self.key.deployment_id, run_id, self.instances),
            created_at=TIME, phases=("discovery", "scan", "consume"), inventory_run_id=run_id,
            inventory_sha256=None))
        key = CheckpointKey(self.key.deployment_id, run_id, "consume", "consume_sarif", project_id=PROJECT,
                            instance_id="consumer-one", scanner_instance_id="scanner-one", analyzer_id="SEMGREP")
        pending = self.store.create(key, header_sha256=header.sha256, timestamp=TIME)
        evidence = dict(self.generation, run_id=run_id, generation_id=new_run_id())
        self.record_scan(header, evidence)
        return key, pending, evidence

    def execute(self, checkpoint=None, **kwargs):
        """Execute using independent mock guards and the explicitly selected digest."""
        current = self.pending if checkpoint is None else checkpoint
        options = {"expected_sha256": current.sha256, "generation": self.generation,
                   "bindings": self.bindings, "authorize": self.authorize, "freshness": self.freshness,
                   "invoke": self.invoke, "verify": self.verify}
        options.update(kwargs)
        return self.wrapper.execute(current.key, **options)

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

    def test_newer_confirmed_blocks_older_and_equal_delivery(self):
        """Current authorization cannot override newer or equal confirmed evidence."""
        key, pending, evidence = self.another_run()
        newer = self.execute(pending, generation=evidence)
        self.assertEqual(newer.state, "success")
        self.assertEqual(self.execute().state, "failed")
        self.invoke.assert_called_once()
        other_key, other, _ = self.another_run()
        self.assertEqual(self.execute(other, generation=evidence).state, "failed")
        self.invoke.assert_called_once()

    def test_uncertain_stream_blocks_other_run(self):
        """A different run cannot bypass an unresolved accepted mutation."""
        self.verify.side_effect = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.execute()
        self.verify.side_effect = None
        key, pending, evidence = self.another_run()
        self.assertEqual(self.execute(pending, generation=evidence).state, "failed")
        self.invoke.assert_called_once()

    def test_unreserved_generation_cannot_deliver(self):
        """Delivery cannot assign order retroactively to arbitrary evidence."""
        unknown = dict(self.generation, generation_id=new_run_id())
        self.assertEqual(self.execute(generation=unknown).state, "failed")
        self.invoke.assert_not_called()

    def test_concurrent_delivery_serializes_and_rejects_stale(self):
        """Hold a newer mutation in flight while an older operation contends."""
        _, pending, evidence = self.another_run()
        entered, released = Event(), Event()

        def mutation(running):
            """Keep the newer attempt under the actual stream lock."""
            if running.key == pending.key:
                entered.set()
                if not released.wait(5):
                    raise RuntimeError("fixture release missing")
            return object()

        self.invoke.side_effect = mutation
        with ThreadPoolExecutor(max_workers=2) as pool:
            newer = pool.submit(self.execute, pending, generation=evidence)
            try:
                self.assertTrue(entered.wait(5))
                older = pool.submit(self.execute)
            finally:
                released.set()
            self.assertEqual(newer.result(timeout=10).state, "success")
            self.assertEqual(older.result(timeout=10).state, "failed")
        self.invoke.assert_called_once()
