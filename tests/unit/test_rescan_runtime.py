"""Verify prepared cross-run scanning through actual protected offline boundaries."""

import copy
import shutil
import unittest
from dataclasses import asdict
from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.rescan_runtime import RescanRuntime, rescan_selection_sha256
from noctis_lorica.run_header import _canonical, _hash, new_run_id, parse_run_header
from noctis_lorica.scan_runtime import ScanRuntime, ScanRuntimeError
import test_derived_run


class RescanRuntimeTests(unittest.TestCase):
    """Reuse actual protected original discovery, Git and synthetic scanner execution."""

    def setUp(self):
        """Prepare original evidence and an independently changed permitted scanner selection."""
        self.d = test_derived_run.DerivedRunTests()
        self.addCleanup(self.d.doCleanups)
        self.d.setUp()
        self.fixture, self.f = self.d.fixture, self.d.f
        self.d.directory = self.f.root
        self.before = self.d.original_bytes()
        scanner = next(row for row in self.f.f.settings["instances"] if row["id"] == "scanner-one")
        old = Path(scanner["configuration"]["config_path"])
        self.yaml = old.with_name("rescan.yml")
        self.yaml.write_text("fixture: changed\n", encoding="utf-8")
        self.yaml.chmod(0o600)
        scanner["configuration"]["config_path"] = str(self.yaml)
        candidate = self.d.candidate("rescan")
        scope = PhaseScope("deployment", self.d.identity.storage_id, self.f.m.registry_id,
                           candidate.run_id, "scan", candidate.sha256)
        selection = copy.deepcopy(self.f.value["selection"])
        selection["configuration_sha256"] = _hash(_canonical(self.f.current()))
        selection["plugin_identity_sha256"] = _hash(candidate.plugin_record())
        row, = selection["scan"]["projects"]
        row.update(generation_id=new_run_id(), checkpoint_sha256=None, retry_audit_id=None,
                   effective_sha256=_hash(_canonical(self.f.f.effective(self.d.owner).settings)))
        row["image"]["configuration_sha256"] = _hash(self.yaml.read_bytes())
        row["initialize"] = {"checkpoint": "new-rescan-checkpoint", "ordering": None,
                             "report_parent": "new-rescan-report-parent"}
        document = candidate.document()
        document["derived"]["selection_sha256"] = rescan_selection_sha256(asdict(scope), selection)
        candidate = parse_run_header(_canonical(document), validate_plugin_settings=self.d.validator)
        self.f.scope = PhaseScope(scope.deployment_id, scope.storage_id, scope.registry_id,
                                  scope.run_id, scope.phase, candidate.sha256)
        self.f.value.update(scope=asdict(self.f.scope), selection=selection)
        self.d.authorize.side_effect = lambda header, *_: (
            header.document()["derived"]["selection_sha256"] ==
            rescan_selection_sha256(self.f.value["scope"], self.f.value["selection"]))
        self.assertEqual(self.d.prepare(candidate), candidate)
        self.fixture.header = self.header = candidate
        self.fixture.rows = [row]
        self.row = row
        self.key = self.fixture.key(self.d.project)
        self.reads = list(self.f.environment.reads)

    def runtime(self):
        """Construct actual rescan authority and fictional independent supervision."""
        options = self.f.build(publish_only=True)
        return RescanRuntime(base_directory=self.d.directory,
            supervision=self.fixture.supervise, **options)

    def checkpoint(self):
        """Observe the exact selected new checkpoint without inferring absence."""
        return self.f.store._read_locked(self.key, self.header, known_credentials=(), allow_absent=True)

    def test_new_run_same_revision_changed_configuration(self):
        """Scan the original revision with new YAML, without rediscovery or consumption."""
        with self.assertRaises(ScanRuntimeError):
            ScanRuntime(supervision=self.fixture.supervise, **self.f.build(publish_only=True))
        runtime = self.runtime()
        self.assertEqual(self.f.environment.reads, self.reads)
        result = runtime.execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.SUCCESS)
        self.assertEqual(result.original.header, self.d.original)
        self.assertEqual(result.original.inventory, self.d.inventory)
        observed, = result.portfolio.projects
        checkpoint = self.checkpoint()
        self.assertEqual((checkpoint.state, checkpoint.sha256), ("success", observed.checkpoint_sha256))
        self.assertNotEqual(checkpoint.key.run_id, self.d.original.run_id)
        generation = self.row["generation_id"]
        self.assertNotEqual(generation, self.d.scan.current["generation"]["generation_id"])
        manifest, digest, canonical = inspect_generation(self.d.identity, self.d.project, self.header.run_id,
            generation, expected_sha256=checkpoint.current["generation"]["manifest_sha256"], quiescent=lambda: True)
        self.assertTrue(canonical)
        self.assertEqual(manifest.sha256, digest)
        self.assertEqual(manifest.document()["source"]["revision"]["oid"], self.fixture.origins["42"][1])
        self.assertEqual(manifest.document()["configuration"]["sha256"], _hash(self.yaml.read_bytes()))
        self.assertNotEqual(manifest.document()["configuration"]["sha256"],
                            result.original.manifests[0].document()["configuration"]["sha256"])
        directory = self.d.identity.root / "runs" / self.header.run_id
        self.assertEqual({p.name for p in directory.iterdir()}, {"header.json", self.key.filename})
        self.assertEqual(self.f.environment.reads, self.reads + ["NOCTIS_SECRET_PERSONAL"])
        self.assertEqual(self.d.original_bytes(), self.before)
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        with self.assertRaises(ScanRuntimeError):
            self.runtime()

    def test_execution_identity_is_part_of_derived_selection_digest(self):
        """Changing only the selected numeric execution identity changes derived intent."""
        original = rescan_selection_sha256(self.f.value["scope"], self.f.value["selection"])
        changed = copy.deepcopy(self.f.value["selection"])
        changed["scan"]["execution_identity"] = {"uid": 1001, "gid": 1000}
        self.assertNotEqual(original, rescan_selection_sha256(self.f.value["scope"], changed))

    def test_intelligence_selection_is_part_of_derived_intent(self):
        """The full compact intelligence selection remains in the derived projection."""
        original = rescan_selection_sha256(self.f.value["scope"], self.f.value["selection"])
        changed = copy.deepcopy(self.f.value["selection"])
        changed["scan"]["prepared_intelligence"] = {"schema_version": 1, "minimum_free_bytes": 1,
                                                     "analyzers": {"fixture": {"sha256": "a" * 64}}}
        pinned = rescan_selection_sha256(self.f.value["scope"], changed)
        self.assertNotEqual(original, pinned)
        changed["scan"]["prepared_intelligence"]["analyzers"]["fixture"]["sha256"] = "b" * 64
        self.assertNotEqual(pinned, rescan_selection_sha256(self.f.value["scope"], changed))

    def test_selection_withdrawal_and_unavailable_revision(self):
        """Reject wrong selection and lost protection, then fail an actual unavailable checkout."""
        old = self.row["expected_analyzers"]
        self.row["expected_analyzers"] = ["OTHER"]
        with self.assertRaises(ScanRuntimeError):
            self.runtime()
        self.row["expected_analyzers"] = old
        runtime = self.runtime()
        self.fixture.deny.add("rescan_original")
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        self.assertEqual(self.f.environment.reads, self.reads)
        self.assertIsNone(self.checkpoint())
        self.fixture.deny.clear()
        runtime = self.runtime()
        shutil.rmtree(Path(self.fixture.origins["42"][0]))
        result = runtime.execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertEqual(self.f.environment.reads, self.reads + ["NOCTIS_SECRET_PERSONAL"])
        checkpoint = self.checkpoint()
        self.assertIsNotNone(checkpoint)
        self.assertNotEqual(checkpoint.state, "success")
        self.assertEqual(self.d.original_bytes(), self.before)

    def test_unverified_new_writer_quiescence(self):
        """Keep a running new attempt unresolved; never publish or repeat implicitly."""
        runtime = self.runtime()
        self.fixture.deny.add("quiescent")
        result = runtime.execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertTrue(result.portfolio.stopped)
        checkpoint = self.checkpoint()
        self.assertEqual((checkpoint.state, checkpoint.current["reason"]), ("running", "started"))
        parent = self.d.identity.root / "reports" / self.d.project / self.header.run_id
        self.assertFalse((parent / self.row["generation_id"]).exists())
        self.assertEqual(self.d.original_bytes(), self.before)
        with self.assertRaises(ScanRuntimeError):
            self.runtime()
