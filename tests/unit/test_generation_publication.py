"""Exercise local immutable generation publication and explicit quarantine."""

import unittest
from uuid import uuid4
from unittest.mock import patch

from noctis_lorica.generation_publication import (
    ABANDONED_PREFIX, GenerationPublicationError, GenerationPublisher,
    IndeterminateGenerationPublication, MANIFEST_NAME,
)
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.scan_manifest import new_generation_identity
from noctis_lorica.report_inventory import verify_report_inventory
import test_report_inventory
import test_report_staging


class GenerationPublicationTests(unittest.TestCase):
    """Exercise real protected local staging, inventory and exclusive rename."""

    def setUp(self):
        """Prepare isolated real storage and synthetic trusted provenance."""
        self.fixture = test_report_inventory.ReportInventoryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f
        (self.f.storage / "locks").mkdir(mode=0o700)
        self.publisher = GenerationPublisher(self.f.identity, timeout_seconds=0)
        with self.publisher.lock(self.f.generation):
            self.stage = self.f.stage()
            self.manifest = self.fixture.build(self.stage)
        self.final = self.f.parent / self.f.generation.generation_id

    def publish(self, **changes):
        """Publish the exact staged observation using independently synthetic guards."""
        options = {"document": self.manifest.record, "expected_sha256": self.manifest.sha256,
                   "authorized": lambda: True, "quiescent": lambda: True}
        options.update(changes)
        return self.publisher.publish(self.stage, **options)

    def reconcile(self, **changes):
        """Observe or explicitly quarantine the exact stage."""
        options = {"staging_id": self.f.staging_id, "authorized": lambda: True,
                   "quiescent": lambda: True}
        options.update(changes)
        return self.publisher.reconcile(self.f.generation, **options)

    def test_atomic_complete_visibility(self):
        """An independent filesystem observer sees no final path before rename."""
        from noctis_lorica import generation_publication
        actual = generation_publication._rename_noreplace
        original = test_report_staging.contents(self.f.source)

        def observe(parent, source, destination):
            """Inspect exact layout immediately before and after real atomic rename."""
            self.assertFalse(self.final.exists())
            self.assertEqual((self.stage.directory / MANIFEST_NAME).read_bytes(), self.manifest.record)
            self.assertEqual(test_report_staging.contents(self.stage.reports), original)
            actual(parent, source, destination)
            self.assertFalse(self.stage.directory.exists())
            self.assertEqual((self.final / MANIFEST_NAME).read_bytes(), self.manifest.record)
            self.assertEqual(test_report_staging.contents(self.final / REPORT_NAME), original)

        with patch.object(generation_publication, "_rename_noreplace", side_effect=observe):
            self.assertEqual(self.publish(), self.manifest)
        self.assertEqual(verify_report_inventory(self.f.identity, self.f.generation,
                         document=self.manifest.record, expected_sha256=self.manifest.sha256,
                         quiescent=lambda: True), self.manifest)
        self.assertEqual(test_report_staging.contents(self.f.source), original)
        self.assertTrue(self.reconcile().generation_present)
        self.assertFalse(self.reconcile().stage_present)
        with self.assertRaises(GenerationPublicationError):
            self.publish()

    def test_existing_destination_never_replaced(self):
        """Reject even an empty existing generation directory."""
        self.final.mkdir()
        before = self.final.stat().st_ino
        with self.assertRaises(GenerationPublicationError):
            self.publish()
        self.assertEqual(self.final.stat().st_ino, before)
        self.assertEqual(list(self.final.iterdir()), [])
        self.assertFalse((self.stage.directory / MANIFEST_NAME).exists())

    def test_late_destination_collision(self):
        """The kernel no-replace operation also rejects a late competing destination."""
        from noctis_lorica import generation_publication
        actual = generation_publication._rename_noreplace

        def collide(parent, source, destination):
            """Inject a competing empty directory immediately before rename."""
            self.final.mkdir()
            actual(parent, source, destination)

        with patch.object(generation_publication, "_rename_noreplace", side_effect=collide):
            with self.assertRaises(IndeterminateGenerationPublication):
                self.publish()
        self.assertEqual(list(self.final.iterdir()), [])
        self.assertTrue(self.stage.directory.is_dir())

    def test_pre_rename_failure_and_quarantine(self):
        """Retain incomplete stage; quarantine only with explicit authority."""
        with patch("noctis_lorica.generation_publication._write_manifest",
                   side_effect=OSError("fixture failure")):
            with self.assertRaises(GenerationPublicationError):
                self.publish()
        self.assertFalse(self.final.exists())
        self.assertTrue(self.reconcile().stage_present)
        with self.assertRaises(GenerationPublicationError):
            self.reconcile(quarantine=True, authorized=lambda: False)
        result = self.reconcile(quarantine=True)
        self.assertFalse(result.stage_present)
        self.assertFalse(result.generation_present)
        self.assertTrue(result.quarantine_present)
        retained = self.f.parent / (ABANDONED_PREFIX + self.f.staging_id)
        self.assertEqual(test_report_staging.contents(retained / REPORT_NAME),
                         test_report_staging.contents(self.f.source))
        with self.assertRaises(GenerationPublicationError):
            self.reconcile(quarantine=True)

    def test_uncertain_post_rename_flush(self):
        """A failed flush after rename never authorizes rollback or retry."""
        from noctis_lorica import generation_publication
        actual = generation_publication.os.fsync

        def fail_after(fd):
            """Fail only when the final generation has become visible."""
            if self.final.exists():
                raise OSError("fixture flush failure")
            return actual(fd)

        with patch.object(generation_publication.os, "fsync", side_effect=fail_after):
            with self.assertRaises(IndeterminateGenerationPublication):
                self.publish()
        self.assertTrue(self.reconcile().generation_present)
        self.assertFalse(self.reconcile().stage_present)
        self.assertEqual((self.final / MANIFEST_NAME).read_bytes(), self.manifest.record)
        with self.assertRaises(GenerationPublicationError):
            self.publish()

    def test_tampered_stage_and_existing_manifest(self):
        """Do not publish altered files or resume partially finalized staging."""
        target = self.stage.reports / ".hidden"
        original = target.read_bytes()
        target.write_bytes(b"changed")
        with self.assertRaises(GenerationPublicationError):
            self.publish()
        target.write_bytes(original)
        (self.stage.directory / MANIFEST_NAME).write_bytes(self.manifest.record)
        with self.assertRaises(GenerationPublicationError):
            self.publish()
        self.assertFalse(self.final.exists())

    def test_lock_and_current_authority(self):
        """Contending or unauthorized work cannot rename the stage."""
        with self.publisher.lock(self.f.generation):
            with self.assertRaises(GenerationPublicationError):
                self.publish()
        with self.assertRaises(GenerationPublicationError):
            self.publish(quiescent=lambda: False)
        self.assertFalse(self.final.exists())
        self.assertFalse((self.stage.directory / MANIFEST_NAME).exists())

    def test_distinct_retry_identity(self):
        """A new independently authorized generation leaves the first intact."""
        self.assertEqual(self.publish(), self.manifest)
        generation = new_generation_identity(self.f.generation.deployment_id,
                                               self.f.generation.run_id,
                                               self.f.generation.project_id,
                                               self.f.generation.scanner_instance_id)
        self.assertNotEqual(generation.generation_id, self.f.generation.generation_id)
        with self.publisher.lock(generation):
            stage = stage_report_tree(self.f.identity, generation, self.f.source,
                                      staging_id=str(uuid4()), quiescent=lambda: True)
            self.fixture.request["parameters"]["generation_id"] = generation.generation_id
            self.fixture.response["result"]["generation_id"] = generation.generation_id
            manifest = self.fixture.build(stage)
        self.assertEqual(self.publisher.publish(stage, document=manifest.record,
                         expected_sha256=manifest.sha256, authorized=lambda: True,
                         quiescent=lambda: True), manifest)
        self.assertEqual((self.final / MANIFEST_NAME).read_bytes(), self.manifest.record)
        self.assertTrue((self.f.parent / generation.generation_id / MANIFEST_NAME).is_file())
