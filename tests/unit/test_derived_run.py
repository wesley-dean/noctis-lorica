"""Verify derived-run provenance against actual protected offline scan evidence."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStoreError
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.derived_run import DerivedRunError, prepare_derived_run
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.run_header import RunHeaderError, _canonical, build_run_header, new_run_id, parse_run_header
from noctis_lorica.run_store import IndeterminateRunPublicationError, RunAlreadyReservedError, RunStore
from test_checkpoint import TIME
import test_scan_runtime


class DerivedRunTests(unittest.TestCase):
    """Reuse actual synthetic discovery, checkout, scan and immutable publication."""

    def setUp(self):
        """Establish one original successful run with actual protected evidence."""
        fixture = self.fixture = test_scan_runtime.ScanRuntimeTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.prepare()
        result = fixture.runtime().execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.SUCCESS)
        self.f = fixture.f
        self.identity = self.f.identity
        self.directory = Path("/etc/noctis")
        self.original = fixture.header
        self.inventory = fixture.inventory
        self.project = fixture.rows[0]["project_id"]
        self.scan = fixture.checkpoint(self.project)
        self.owner = self.f.f.f.reader.read().by_id(self.project)
        self.validator = self.f.f.validate_settings
        self.authorize = Mock(return_value=True)
        self.reads = list(self.f.environment.reads)
        self.runs = RunStore(self.identity, validate_plugin_settings=self.validator)

    def candidate(self, mode="rescan", **changes):
        """Build an independently selected test candidate from known fixture evidence."""
        run_id = new_run_id()
        artifact = self.scan.current["scan_evidence"]["analyzers"][0]["artifact"]
        intent = dict(mode=mode, registry_id=self.f.m.registry_id, source_run_id=self.original.run_id,
            source_header_sha256=self.original.sha256, inventory_header_sha256=self.original.sha256,
            inventory_attempt_id=self.inventory.attempt_id, project_id=self.project,
            scanner_instance_id="scanner-one", source_checkpoint_sha256=self.scan.sha256,
            generation_id=self.scan.current["generation"]["generation_id"],
            manifest_sha256=self.scan.current["generation"]["manifest_sha256"],
            target_instance_id="dd" if mode == "replay" else "scanner-one",
            analyzer_id="REPOSITORY_TRIVY" if mode == "replay" else None,
            artifact_path=artifact["path"] if mode == "replay" else None,
            artifact_sha256=artifact["sha256"] if mode == "replay" else None,
            project_configuration_sha256=capture_configuration_snapshot(self.f.f.effective(self.owner),
                base_directory=self.directory, validate_plugin_settings=self.validator).sha256,
            selection_sha256="c" * 64)
        intent.update(changes)
        return build_run_header(storage_id=self.identity.storage_id, created_at=TIME,
            configuration=capture_configuration_snapshot(self.f.f.effective(),
                base_directory=self.directory, validate_plugin_settings=self.validator),
            plugins=capture_run_identity(self.f.registry, deployment_id="deployment", run_id=run_id),
            phases=("consume",) if mode == "replay" else ("scan",),
            inventory_run_id=self.original.run_id, inventory_sha256=self.inventory.sha256,
            derived=intent, validate_plugin_settings=self.validator)

    def prepare(self, candidate, **changes):
        """Apply actual preparation with explicit fictional independent controls."""
        options = dict(expected_sha256=candidate.sha256,
            current_configuration=lambda: (self.f.f.effective(), self.directory),
            current_project=self.f.f.effective, current_registry=lambda: self.f.registry,
            current_observation=self.f.m.observation, authorize_run=lambda *_: True,
            authorize_inventory=lambda *_: True, authorize_generation=lambda *_: True,
            authorize_candidate=self.authorize, integrity_verified=lambda: True, quiescent=lambda: True,
            validate_plugin_settings=self.validator)
        options.update(changes)
        return prepare_derived_run(self.identity, candidate, **options)

    def original_bytes(self):
        """Observe original run and report contents without including new runs."""
        root = self.identity.root
        paths = list((root / "runs" / self.original.run_id).rglob("*.json"))
        paths.extend(p for p in (root / "reports" / self.project / self.original.run_id).rglob("*") if p.is_file())
        return {path: path.read_bytes() for path in paths}

    def test_new_replay_and_rescan_preserve_original(self):
        """Publish distinct immutable selected modes, no work or credential resolution."""
        before = self.original_bytes()
        for mode in ("replay", "rescan"):
            with self.subTest(mode=mode):
                candidate = self.candidate(mode)
                self.assertEqual(self.prepare(candidate), candidate)
                self.assertEqual(self.runs.load(candidate.run_id, expected_sha256=candidate.sha256), candidate)
                self.assertEqual(candidate.document()["derived"]["mode"], mode)
                self.assertEqual(list((self.identity.root / "runs" / candidate.run_id).iterdir()),
                                 [self.identity.root / "runs" / candidate.run_id / "header.json"])
                with self.assertRaises(RunAlreadyReservedError):
                    self.prepare(candidate)
                intent = candidate.document()["derived"]
                wrong = CheckpointKey("deployment", candidate.run_id,
                    "consume" if mode == "replay" else "scan",
                    "consume_sarif" if mode == "replay" else "scan", project_id=new_run_id(),
                    instance_id=intent["target_instance_id"],
                    scanner_instance_id="scanner-one" if mode == "replay" else None,
                    analyzer_id="REPOSITORY_TRIVY" if mode == "replay" else None)
                with self.assertRaises(CheckpointStoreError):
                    self.f.store.create(wrong, header_sha256=candidate.sha256, timestamp=TIME)
        self.assertEqual(self.original_bytes(), before)
        self.assertEqual(self.f.environment.reads, self.reads)

    def test_exact_pins_policy_and_corruption_fail_closed(self):
        """Reject wrong independent selection, changed scope, authority and original bytes."""
        candidate = self.candidate()
        for invalid, changes in (
                (candidate, {"expected_sha256": "0" * 64}),
                (candidate, {"authorize_candidate": lambda *_: False}),
                (candidate, {"authorize_generation": lambda *_: False}),
                (candidate, {"quiescent": lambda: False}),
                (self.candidate(source_checkpoint_sha256="0" * 64), {}),
                (self.candidate(project_configuration_sha256="0" * 64), {}),
                (self.candidate("replay", artifact_sha256="0" * 64), {})):
            with self.subTest(changes=tuple(changes)):
                with self.assertRaises(DerivedRunError):
                    self.prepare(invalid, **changes)
                self.assertFalse((self.identity.root / "runs" / invalid.run_id).exists())
        document = candidate.document()
        document["derived"]["source_run_id"] = candidate.run_id
        with self.assertRaises(RunHeaderError):
            parse_run_header(_canonical(document), validate_plugin_settings=self.validator)
        artifact = self.scan.current["scan_evidence"]["analyzers"][0]["artifact"]["path"]
        path = (self.identity.root / "reports" / self.project / self.original.run_id /
                self.scan.current["generation"]["generation_id"] / "megalinter-reports" / artifact)
        self.assertTrue(path.is_file())
        path.write_bytes(b"tampered")
        with self.assertRaises(DerivedRunError):
            self.prepare(candidate)
        self.assertFalse((self.identity.root / "runs" / candidate.run_id).exists())
        self.assertEqual(self.f.environment.reads, self.reads)

    def test_interrupted_reservation_never_reused(self):
        """A failed publication retains reservation; do not infer absence or retry."""
        candidate = self.candidate()
        before = self.original_bytes()
        with patch("noctis_lorica.run_store.publish_record", side_effect=OSError("fixture")):
            with self.assertRaises(IndeterminateRunPublicationError):
                self.prepare(candidate)
        self.assertTrue((self.identity.root / "runs" / candidate.run_id).is_dir())
        with self.assertRaises(RunAlreadyReservedError):
            self.prepare(candidate)
        self.assertEqual(self.original_bytes(), before)
        self.assertEqual(self.f.environment.reads, self.reads)
