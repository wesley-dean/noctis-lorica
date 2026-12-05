"""Exercise explicit resume and recovery with protected synthetic local evidence."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.credentials import CREDENTIAL_ENVIRONMENT_NAME, CredentialGrant
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.managed_discovery import ManagedDiscoveryError
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.registry_mutation import LifecycleCommand
from noctis_lorica.resume import RecoveryRequest, ResumeError, ResumeRun, ResumeSelection
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from test_checkpoint import TIME, start
import test_managed_discovery
import test_report_inventory
import test_scan_evidence


class ResumeTests(unittest.TestCase):
    """Exercise actual original header, plugin, inventory and checkpoint stores."""

    def setUp(self):
        """Create protected local storage and installed synthetic plugin fixtures."""
        self.f = test_managed_discovery.ManagedDiscoveryTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.identity = self.f.identity
        self.settings = self.f.f.settings
        self.validator = self.f.f.validate_settings
        run_id = new_run_id()
        self.header = RunStore(self.identity, validate_plugin_settings=self.validator).create(
            build_run_header(
                storage_id=self.identity.storage_id, created_at=TIME,
                configuration=capture_configuration_snapshot(
                    self.f.f.effective(), base_directory=Path("/etc/noctis"),
                    validate_plugin_settings=self.validator),
                plugins=capture_run_identity(self.f.registry, deployment_id="deployment", run_id=run_id),
                phases=("discovery", "scan", "consume"), inventory_run_id=run_id,
                inventory_sha256=None, validate_plugin_settings=self.validator))
        self.store = CheckpointStore(self.identity, validate_plugin_settings=self.validator)
        self.discovery = CheckpointKey(self.header.deployment_id, run_id, "discovery", "phase")
        self.authorize = Mock(return_value=True)
        self.quiescent = Mock(return_value=True)
        self.provider = Mock()
        self.provider.resolve.return_value = "rotated-fixture-secret"
        self.grant = Mock(side_effect=lambda checkpoint, context, reference: CredentialGrant(context, reference))
        self.remote = Mock()

    def resume(self, **overrides):
        """Compose fresh current settings, protected registry and explicit authority."""
        options = dict(
            registry_id=self.f.registry_id, current_registry=lambda: self.f.registry,
            current_configuration=lambda: (self.f.f.effective(), Path("/etc/noctis")),
            authorize_run=self.f.allow, authorize_inventory=self.f.allow,
            authorize_generation=self.f.allow, integrity_verified=self.f.integrity,
            quiescent=self.quiescent, clock=lambda: TIME, authorize_recovery=self.authorize,
            current_project_configuration=self.f.f.configuration,
            current_observation=self.f.observation, authorize_project=self.f.allow,
            validate_plugin_settings=self.validator)
        options.update(overrides)
        return ResumeRun(self.identity, ResumeSelection(self.header.run_id, self.header.sha256, ()),
                         **options)

    def pending(self):
        """Publish original managed discovery intent, without launching a plugin."""
        return self.store.create(self.discovery, header_sha256=self.header.sha256,
                                 timestamp=TIME, schema_version=3)

    def running(self):
        """Start exact managed discovery with an independently allocated attempt."""
        pending = self.pending()
        return self.store.update(
            self.discovery, expected_sha256=pending.sha256,
            event=dict(start(pending), discovery_evidence=unresolved_discovery_evidence()))

    def test_original_configuration_and_plugin_identity(self):
        """Keep original bytes; reject material drift and plugin drift before action."""
        pending = self.pending()
        resume = self.resume()
        original = resume.load()
        self.assertEqual(original.evidence.header, self.header)
        self.assertEqual(original.evidence.checkpoints, (pending,))
        self.assertEqual(original.plugins.record(), self.header.plugin_record())
        self.settings["policy"]["include_private"] = False
        self.assertEqual(resume.load().evidence.header, self.header)
        self.settings["execution"]["workers"] += 1
        with self.assertRaises(ResumeError):
            resume.load()
        self.settings["execution"]["workers"] -= 1
        plugin = Path(original.plugins.instances[0].manifest_path)
        plugin.write_bytes(plugin.read_bytes() + b"\n")
        with self.assertRaises(ResumeError):
            resume.load()
        self.assertEqual(self.store.load(self.discovery), pending)
        self.provider.resolve.assert_not_called()

    def test_explicit_abandonment_and_no_effect(self):
        """Require independent authority and no-effect proof, never restart dispatch."""
        running = self.running()
        resume = self.resume()
        request = RecoveryRequest(self.discovery, running.sha256, "abandon")
        self.authorize.return_value = False
        with self.assertRaises(ResumeError):
            resume.recover(request)
        self.authorize.return_value = True
        self.quiescent.return_value = False
        with self.assertRaises(ResumeError):
            resume.recover(request)
        self.quiescent.return_value = True
        self.assertEqual(self.store.load(self.discovery), running)
        uncertain = resume.recover(request)
        self.assertEqual((uncertain.state, uncertain.current["reason"]),
                         ("indeterminate", "abandoned_local_unknown"))
        self.assertEqual(uncertain.document()["history"][:-1], running.document()["history"])
        with self.assertRaises(ResumeError):
            resume.recover(request)
        resolution = RecoveryRequest(self.discovery, uncertain.sha256, "no_effect")
        for proof in (None, lambda: False):
            with self.assertRaises(ResumeError):
                resume.recover(resolution, no_effect=proof)
        failed = resume.recover(resolution, no_effect=lambda: True)
        self.assertEqual((failed.state, failed.current["reason"]), ("failed", "reconciled_no_effect"))
        self.assertEqual(failed.document()["history"][:-1], uncertain.document()["history"])
        self.provider.resolve.assert_not_called()
        self.remote.assert_not_called()

    def test_prepared_inventory_recovery(self):
        """Use the existing managed publication verifier, retaining actual disposition."""
        manager = self.f.manager(self.header)
        with patch.object(CheckpointStore, "finish_discovery", side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(ManagedDiscoveryError):
                self.f.execute(manager, self.header)
        running = self.store.load(self.discovery)
        self.assertEqual(running.current["reason"], "prepared")
        resume = self.resume()
        # An interrupted finish can leave the exact prepared checkpoint running.
        if running.state == "running":
            running = resume.recover(RecoveryRequest(self.discovery, running.sha256, "abandon"))
        final = resume.recover(RecoveryRequest(self.discovery, running.sha256, "published"))
        self.assertEqual(final.current["discovery_evidence"]["disposition"], "partial")
        self.assertEqual(final.state, "failed")
        self.assertEqual(resume.load().evidence.inventory.sha256,
                         final.current["discovery_evidence"]["inventory_sha256"])

    def scan(self):
        """Create one real protected generation for an independently admitted project."""
        self.f.execute(self.f.manager(self.header), self.header)
        record, = self.f.f.f.reader.read().records
        inventory = self.resume().load().evidence.inventory
        candidate, = inventory.document()["eligible"]
        key = CheckpointKey(self.header.deployment_id, self.header.run_id, "scan", "scan",
                            project_id=record.project_id, instance_id="scanner-one")
        fixture = test_scan_evidence.ScanEvidenceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.f = SimpleNamespace(identity=self.identity, header=self.header, root=self.f.f.f.root)
        fixture.key, fixture.store = key, self.store
        fixture.parent = fixture.f.root / "reports" / key.project_id / key.run_id
        fixture.parent.mkdir(parents=True, mode=0o700)
        initialize_generation_order(self.identity, key.project_id, key.instance_id,
                                    authorize_empty=lambda _: True)
        fixture.pending = self.store.create(key, header_sha256=self.header.sha256,
                                            timestamp=TIME, schema_version=2)
        running = fixture.start()
        original_setup = test_report_inventory.ReportInventoryTests.setUp

        def setup(report):
            """Bind the synthetic scanner report to the admitted original source."""
            original_setup(report)
            row = candidate["observation"]
            report.provenance["source"] = dict(candidate["source"], namespace=row["namespace"],
                                               name=row["name"], branch=row["default_branch"], revision=row["revision"])
            report.request["parameters"]["revision"] = row["revision"]
            report.response["result"]["revision"] = row["revision"]

        with patch.object(test_report_inventory.ReportInventoryTests, "setUp", setup):
            publisher, stage, manifest = fixture.stage(running)
        prepared = fixture.prepare(running, manifest.sha256)
        fixture.publish(publisher, stage, manifest)
        return record, fixture.finish(prepared, "published")

    def interrupted_remote(self):
        """Retain exact original consumer intent with an original verified artifact."""
        record, scan = self.scan()
        key = CheckpointKey(self.header.deployment_id, self.header.run_id, "consume", "consume_sarif",
                            project_id=record.project_id, instance_id="dd",
                            scanner_instance_id=scan.key.instance_id, analyzer_id="SEMGREP")
        pending = self.store.create(key, header_sha256=self.header.sha256, timestamp=TIME)
        artifact = scan.current["scan_evidence"]["analyzers"][0]["artifact"]
        generation = dict(scan.current["generation"], artifact_path=artifact["path"],
                          artifact_sha256=artifact["sha256"])
        running = self.store.update(key, expected_sha256=pending.sha256,
                                    event=start(pending, generation=generation,
                                                bindings={"project": "10", "context": "20", "stream": "30"}))
        work = ProjectWork(key.deployment_id, key.project_id, record.source, "import",
                           key.instance_id, running.current["attempt_id"], True)
        return record, scan, running, work

    def test_remote_abandonment_and_scoped_current_credential(self):
        """Preserve successful scan; route only explicit remote reconciliation to a port."""
        _, scan, running, work = self.interrupted_remote()
        resume = self.resume()
        uncertain = resume.recover(RecoveryRequest(running.key, running.sha256, "abandon", work))
        self.assertEqual(uncertain.current["reason"], "abandoned_remote")
        self.provider.resolve.assert_not_called()
        request = RecoveryRequest(uncertain.key, uncertain.sha256, "reconcile_remote", work)

        def reconcile(prior, environment, *, authorize, quiescent):
            """Synthetic semantic recovery port; no remote or local mutation is needed."""
            self.assertEqual(prior, uncertain)
            self.assertTrue(authorize())
            self.assertTrue(quiescent())
            self.assertEqual(environment[CREDENTIAL_ENVIRONMENT_NAME], "rotated-fixture-secret")
            return prior

        self.remote.side_effect = reconcile
        returned = resume.recover(request, remote_recovery=self.remote,
                                  credential_grant=self.grant, credential_provider=self.provider)
        self.assertEqual(returned, uncertain)
        self.remote.assert_called_once()
        context = self.grant.call_args.args[1]
        self.provider.resolve.assert_called_once_with("consumer-reference", context=context)
        self.assertEqual(context.request_id, running.current["attempt_id"])
        self.assertEqual(context.generation_id, running.current["generation"]["generation_id"])
        self.assertEqual(self.store.load(scan.key), scan)
        with self.assertRaises(ResumeError):
            resume.recover(RecoveryRequest(scan.key, scan.sha256, "abandon"))
        self.assertEqual(self.store.load(scan.key), scan)

    def test_remote_revocation_rotation_failure_and_lifecycle(self):
        """No credential or remote recovery after revoked or invalid current scope."""
        record, _, running, work = self.interrupted_remote()
        resume = self.resume()
        uncertain = resume.recover(RecoveryRequest(running.key, running.sha256, "abandon", work))
        request = RecoveryRequest(uncertain.key, uncertain.sha256, "reconcile_remote", work)
        options = dict(remote_recovery=self.remote, credential_grant=self.grant,
                       credential_provider=self.provider)
        self.settings["policy"]["allowed_consumers"] = []
        with self.assertRaises(ResumeError):
            resume.recover(request, **options)
        self.provider.resolve.assert_not_called()
        self.settings["policy"]["allowed_consumers"] = ["dd"]
        self.provider.resolve.return_value = None
        with self.assertRaises(ResumeError):
            resume.recover(request, **options)
        self.remote.assert_not_called()
        self.provider.resolve.reset_mock()
        with self.f.f.f.writer.transaction() as transaction:
            transaction.transition(record, LifecycleCommand(
                record.deployment_id, record.project_id, "archive", "fixture", "fixture"),
                authorize=self.f.allow)
        with self.assertRaises(ResumeError):
            resume.recover(request, **options)
        self.provider.resolve.assert_not_called()
        self.remote.assert_not_called()
        self.assertEqual(self.store.load(uncertain.key), uncertain)
