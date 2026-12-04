"""Verify bounded local worker admission and private execution workspaces."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Lock
from unittest.mock import Mock, patch
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import resolve_megalinter_settings
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.credentials import OperationContext
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.scan_workers import (
    ScanJob, ScanWorkerError, ScanWorkerPool, allocate_workspace, invoke_reference_scan,
)


class ScanWorkerTests(unittest.TestCase):
    """Exercise local concurrency, lazy admission, failures and policy forwarding."""

    def setUp(self):
        """Prepare fictional resolved scanner policy and an existing workspace."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir(mode=0o700)
        yaml = self.root / "central.yml"
        yaml.write_bytes(b"fixture: true\n")
        yaml.chmod(0o600)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        settings = json.loads(fixture.read_bytes())
        settings["enabled"] = True
        settings["storage"].update(root=str(self.root / "storage"), workspace_root=str(self.workspace))
        self.config = settings["instances"][3]["configuration"]
        self.config.update(config_path=str(yaml), resources={"cpu_count": 3, "memory_mib": 2048, "pids_limit": 128})
        settings["execution"]["workers"] = 2
        self.selected = resolve_megalinter_settings(resolve_configuration(settings),
            instance_id="scanner-one", plugin_id="example-scanner")
        self.deployment = settings["deployment_id"]
        self.run_id = str(uuid4())
        self.pool = ScanWorkerPool(self.workspace, deployment_id=self.deployment,
                                   baseline=self.selected, workers=2)

    def job(self, **changes):
        """Create fictional unique project and generation with effective limits."""
        generation = new_generation_identity(self.deployment, self.run_id, str(uuid4()), "scanner-one")
        return ScanJob(generation, replace(self.selected, **changes))

    def test_concurrent_workers_and_lazy_outcomes(self):
        """Observe two active workers, unique private workspaces and independent failures."""
        active, maximum, consumed = 0, 0, 0
        lock = Lock()
        barrier = Barrier(2)
        jobs = [self.job() for _ in range(4)]

        def source():
            """Count lazy source consumption without submitting an unbounded queue."""
            nonlocal consumed
            for job in jobs:
                consumed += 1
                yield job

        def operation(job, workspace):
            """Exercise genuinely concurrent fixture attempts and one local failure."""
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            try:
                barrier.wait(timeout=5)
                self.assertTrue(workspace.source.is_dir())
                self.assertTrue(workspace.output.is_dir())
                self.assertEqual(workspace.directory.stat().st_mode & 0o777, 0o700)
                if job == jobs[0]:
                    raise InvocationTimeout("private diagnostic")
                return {"outcome": "failure"}
            finally:
                with lock:
                    active -= 1

        stream = self.pool.run(source(), operation=operation, quiescent=lambda *_: True)
        first = next(stream)
        self.assertEqual(consumed, 2)
        outcomes = [first, *stream]
        self.assertEqual(maximum, 2)
        self.assertCountEqual([item.status for item in outcomes], ["timed_out", "returned", "returned", "returned"])
        self.assertEqual(len({item.workspace.directory for item in outcomes}), 4)
        self.assertTrue(all(item.quiescent for item in outcomes))
        self.assertTrue(all(item.workspace.directory.exists() for item in outcomes))

    def test_lower_effective_worker_limit(self):
        """A narrower project policy cannot be admitted into an oversized wave."""
        jobs = [self.job(workers=1), self.job(workers=2), self.job(workers=1)]
        seen = []

        def operation(job, workspace):
            """Record the current job without mutating a shared working directory."""
            seen.append(job)

        self.assertEqual(len(list(self.pool.run(jobs, operation=operation, quiescent=lambda *_: True))), 3)
        self.assertEqual(seen, jobs)

    def test_uncertainty_stops_later_waves(self):
        """Do not admit further work when a prior daemon might still be running."""
        jobs = [self.job() for _ in range(4)]
        operation = Mock(return_value=None)
        outcomes = self.pool.run(jobs, operation=operation,
                                 quiescent=lambda job, _: job != jobs[0])
        first, second = next(outcomes), next(outcomes)
        self.assertFalse(all(item.quiescent for item in (first, second)))
        with self.assertRaises(ScanWorkerError):
            next(outcomes)
        self.assertEqual(operation.call_count, 2)

    def test_policy_and_workspace_rejections(self):
        """Reject unbudgeted timeout, incompatible scope and linked root."""
        with self.assertRaises(ScanWorkerError):
            self.job(timeout_seconds=86400)
        with self.assertRaises(ScanWorkerError):
            self.job(workers=True)
        wrong = self.job(plugin_id="different")
        operation = Mock()
        with self.assertRaises(ScanWorkerError):
            list(self.pool.run([wrong], operation=operation, quiescent=lambda *_: True))
        operation.assert_not_called()
        linked = self.root / "linked"
        linked.symlink_to(self.workspace)
        with self.assertRaises(ScanWorkerError):
            allocate_workspace(linked)

    def test_reference_invocation_budget_and_policy(self):
        """Forward only matching policy, private paths and explicit supervisor budget."""
        job = self.job(timeout_seconds=60)
        workspace = allocate_workspace(self.workspace)
        generation = job.generation
        context = OperationContext(self.deployment, "scanner-one", "scanner", "scan", "request-one",
                                   project_id=generation.project_id, generation_id=generation.generation_id)
        request = {"configuration": {"policy": self.config, "timeout_seconds": 60,
                                      "workspace_root": str(self.workspace)},
                   "parameters": {"source_workspace": str(workspace.source),
                                  "output_root": str(workspace.output)}}
        registry = Mock()
        original = Mock(run_id=self.run_id)
        with patch("noctis_lorica.scan_workers.invoke_plugin", return_value={"outcome": "failure"}) as invoke:
            response = invoke_reference_scan(registry, context, request, job=job, workspace=workspace,
                run_identity=original, working_directory=self.root, nonsecret={"PATH": "/usr/bin"})
            self.assertEqual(response["outcome"], "failure")
            kwargs = invoke.call_args.kwargs
            self.assertEqual(kwargs["timeout_seconds"], 90)
            self.assertNotIn("credential_id", kwargs)
            self.assertNotIn("provider", kwargs)
            self.assertNotIn("grant", kwargs)
            self.assertEqual(job.selected.settings.resources.cpu_count, 3)
            self.assertEqual(job.selected.settings.resources.memory_mib, 2048)
            request["configuration"]["timeout_seconds"] = 61
            with self.assertRaises(ScanWorkerError):
                invoke_reference_scan(registry, context, request, job=job, workspace=workspace,
                    run_identity=original, working_directory=self.root, nonsecret={})
            invoke.assert_called_once()
