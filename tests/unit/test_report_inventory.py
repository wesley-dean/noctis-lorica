"""Exercise complete report hashing with protected staging and immutable metadata."""

import copy
import hashlib
import json
import os
import tarfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.observation_protocol import _path
from noctis_lorica.report_inventory import (
    InventoryError, build_staged_manifest, verify_report_inventory,
)
from noctis_lorica.report_staging import REPORT_NAME
import test_report_staging
from test_scan_manifest import FIXTURE

_ROOT = Path(__file__).resolve().parents[1] / "fixtures/empirical/megalinter"


class ReportInventoryTests(unittest.TestCase):
    """Verify original paths and bytes independently of scanner declarations."""

    def setUp(self):
        """Reuse isolated storage, staging and synthetic provenance fixtures."""
        self.f = test_report_staging.ReportStagingTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        example = json.loads(FIXTURE.read_bytes())
        self.provenance = {key: example[key] for key in (
            "source", "plugin", "tool", "configuration", "scope", "started_at", "finished_at")}
        self.provenance["scope"]["expected_analyzers"] = ["SEMGREP"]
        self.request = {"contract_version": 1, "request_id": "scan-one",
                        "instance_id": self.f.generation.scanner_instance_id, "operation": "scan",
                        "configuration": {}, "parameters": {
                            "project_id": self.f.generation.project_id,
                            "generation_id": self.f.generation.generation_id,
                            "revision": self.provenance["source"]["revision"],
                            "configuration_digest": self.provenance["configuration"]["sha256"],
                            "source_workspace": "/synthetic-source",
                            "output_root": str(self.f.source.parent),
                            "expected_analyzers": ["SEMGREP"]}}
        self.response = {key: self.request[key] for key in
                         ("contract_version", "request_id", "instance_id", "operation")}
        self.response.update(outcome="success", errors=[], result={
            key: self.request["parameters"][key] for key in
            ("project_id", "generation_id", "revision", "output_root", "configuration_digest")})
        self.response["result"].update(
            tool=self.provenance["tool"], execution="completed",
            analyzers=[{"analyzer_id": "SEMGREP", "status": "complete", "reason": None,
                        "findings_count": 0, "sarif_supported": True}],
            artifacts=[{"path": REPORT_NAME + "/sarif/individual.sarif",
                        "role": "individual_sarif", "analyzer_id": "SEMGREP"}])

    def build(self, staged, **overrides):
        """Build from exact fixture request and response, not asserted hashes."""
        options = {"provenance": self.provenance, "request": json.dumps(self.request).encode(),
                   "response": json.dumps(self.response).encode(), "quiescent": lambda: True}
        options.update(overrides)
        return build_staged_manifest(self.f.identity, staged, **options)

    def verify(self, staged, manifest, **overrides):
        """Perform a separate complete inventory verification."""
        options = {"document": manifest.record, "expected_sha256": manifest.sha256,
                   "staging_id": staged.staging_id, "quiescent": lambda: True}
        options.update(overrides)
        return verify_report_inventory(self.f.identity, staged.generation, **options)

    def test_complete_and_stable(self):
        """Hash every original byte and directory, including unreferenced files."""
        staged = self.f.stage()
        before = test_report_staging.contents(staged.reports)
        manifest = self.build(staged, intelligence={"SEMGREP": {"analyzer_version": "1"}})
        value = manifest.document()
        self.assertEqual({row["path"]: row["sha256"] for row in value["inventory"]}, before)
        self.assertEqual([row["path"] for row in value["inventory"]], sorted(before))
        for row in value["inventory"]:
            if row["kind"] == "file":
                self.assertEqual(row["size"], (staged.reports / row["path"]).stat().st_size)
            else:
                self.assertIsNone(row["size"])
        self.assertEqual(value["artifacts"][0]["path"], "sarif/individual.sarif")
        self.assertEqual(value["analyzers"][0]["analyzer_version"], "1")
        self.assertIsNone(value["analyzers"][0]["rule_version"])
        self.assertEqual(manifest, self.build(staged, intelligence={"SEMGREP": {"analyzer_version": "1"}}))
        self.assertEqual(self.verify(staged, manifest), manifest)
        self.assertEqual(test_report_staging.contents(staged.reports), before)
        self.assertFalse((staged.directory / "manifest.json").exists())

    def test_version_two_execution_and_intelligence_provenance(self):
        """Construct v2 only when trusted execution identity is explicitly supplied."""
        staged = self.f.stage()
        provenance = copy.deepcopy(self.provenance)
        provenance["execution_identity"] = {"uid": 1000, "gid": 1000}
        manifest = self.build(staged, provenance=provenance, intelligence={
            "SEMGREP": {"analyzer_version": "1", "intelligence_sha256": "d" * 64},
        })
        document = manifest.document()
        self.assertEqual(document["schema_version"], 2)
        self.assertEqual(document["execution_identity"], {"uid": 1000, "gid": 1000})
        self.assertEqual(document["analyzers"][0]["intelligence_sha256"], "d" * 64)
        self.assertEqual(self.verify(staged, manifest), manifest)

    def test_modified_extra_missing(self):
        """Detect changed bytes of equal size and unreferenced missing/extra entries."""
        staged = self.f.stage()
        manifest = self.build(staged)
        target = staged.reports / ".hidden"
        original = target.read_bytes()
        target.write_bytes(b"x" * len(original))
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest)
        target.write_bytes(original)
        for extra in (staged.reports / "extra", staged.reports / "extra-dir"):
            if extra.name == "extra":
                extra.touch()
            else:
                extra.mkdir()
            with self.assertRaises(InventoryError):
                self.verify(staged, manifest)
            if extra.is_dir():
                extra.rmdir()
            else:
                extra.unlink()
        target.unlink()
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest)
        target.write_bytes(original)
        (staged.reports / "empty").rmdir()
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest)

    def test_unsafe_and_replaced_roots(self):
        """Reject linked objects, special files and unrepresentable paths."""
        staged = self.f.stage()
        manifest = self.build(staged)
        outside = self.f.source / ".hidden"
        bad = staged.reports / "unsafe"
        for create in (lambda: bad.symlink_to(outside), lambda: os.link(outside, bad),
                       lambda: os.mkfifo(bad)):
            with self.subTest(create=create):
                create()
                with self.assertRaises(InventoryError):
                    self.verify(staged, manifest)
                bad.unlink()
        invalid = staged.reports / "bad\\name"
        invalid.touch()
        with self.assertRaises(InventoryError):
            self.build(staged)
        invalid.unlink()
        moved = staged.directory / "moved"
        staged.reports.rename(moved)
        staged.reports.symlink_to(moved)
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest)

    def test_provenance_and_exact_digest(self):
        """Reject mismatched request, missing source SHA and unsafe references."""
        staged = self.f.stage()
        manifest = self.build(staged)
        missing = copy.deepcopy(self.provenance)
        del missing["source"]["revision"]
        with self.assertRaises(InventoryError):
            self.build(staged, provenance=missing)
        wrong = copy.deepcopy(self.provenance)
        wrong["tool"]["image_digest"] = "b" * 64
        with self.assertRaises(InventoryError):
            self.build(staged, provenance=wrong)
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest, expected_sha256="0" * 64)
        noncanonical = manifest.record + b"\n"
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest, document=noncanonical,
                        expected_sha256=hashlib.sha256(noncanonical).hexdigest())
        with self.assertRaises(InventoryError):
            self.build(replace(staged, staging_id=None))
        for path in ("outside.sarif", REPORT_NAME + "/../outside",
                     REPORT_NAME + "/sarif/missing.sarif"):
            self.response["result"]["artifacts"][0]["path"] = path
            with self.assertRaises(InventoryError):
                self.build(staged)

    def test_failure_and_sensitive_report_bytes(self):
        """Preserve raw sensitive bytes without copying their contents to metadata."""
        staged = self.f.stage()
        sentinel = "synthetic-report-secret-sentinel"
        (staged.reports / "logs/scanner.log").write_text(sentinel, encoding="utf-8")
        manifest = self.build(staged, known_credentials=(sentinel,))
        self.assertNotIn(sentinel.encode(), manifest.record)
        self.assertEqual(self.verify(staged, manifest, known_credentials=(sentinel,)), manifest)
        (staged.reports / sentinel).touch()
        with self.assertRaises(InventoryError):
            self.build(staged, known_credentials=(sentinel,))
        (staged.reports / sentinel).unlink()
        self.response.update(outcome="failure", result=None,
                             errors=[{"code": "incomplete", "retryable": False}])
        value = self.build(staged).document()
        self.assertEqual(value["execution"], "unknown")
        self.assertEqual(value["analyzers"][0]["status"], "unknown")
        self.assertIsNone(value["analyzers"][0]["findings_count"])
        self.assertEqual(value["artifacts"], [])

    def test_changed_tree_and_guard(self):
        """Reject metadata changes during observation and absent protection."""
        staged = self.f.stage()
        manifest = self.build(staged)
        with self.assertRaises(InventoryError):
            self.verify(staged, manifest, quiescent=lambda: False)
        from noctis_lorica import report_inventory
        actual = report_inventory._file

        def change(parent, name, original):
            """Alter a file immediately after its actual hash observation."""
            digest = actual(parent, name, original)
            fd = os.open(name, os.O_WRONLY | os.O_APPEND, dir_fd=parent)
            try:
                os.write(fd, b"change")
            finally:
                os.close(fd)
            return digest

        with patch.object(report_inventory, "_file", side_effect=change):
            with self.assertRaises(InventoryError):
                self.verify(staged, manifest)

    def test_complete_empirical_tree(self):
        """Inventory every original member of the checksummed findings control."""
        archive = _ROOT / "noctis-lorica-test-repo-findings-megalinter_reports.tar.gz"
        checksums = dict((name, digest) for digest, name in
                         (line.split() for line in (_ROOT / "SHA256SUMS").read_text().splitlines()
                          if line.strip()))
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), checksums[archive.name])
        original = self.f.source.parent / "empirical" / REPORT_NAME
        original.mkdir(parents=True)
        expected = {}
        with tarfile.open(archive, "r:gz") as source:
            for member in source:
                parts = Path(member.name).parts
                if REPORT_NAME not in parts:
                    continue
                relative = "/".join(parts[parts.index(REPORT_NAME) + 1:])
                if not relative:
                    self.assertTrue(member.isdir())
                    continue
                _path(relative, absolute=False)
                self.assertNotIn(relative, expected)
                target = original / relative
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    expected[relative] = None
                else:
                    self.assertTrue(member.isfile())
                    self.assertLessEqual(member.size, 16 * 1024 * 1024)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.extractfile(member) as stream:
                        data = stream.read()
                    self.assertEqual(len(data), member.size)
                    target.write_bytes(data)
                    expected[relative] = hashlib.sha256(data).hexdigest()
        self.assertEqual(sum(value is not None for value in expected.values()), 8)
        self.assertEqual(test_report_staging.contents(original), expected)
        analyzers = ["REPOSITORY_SEMGREP", "REPOSITORY_TRIVY"]
        coverage = classify_reports(original, analyzers)
        self.provenance["scope"]["expected_analyzers"] = analyzers
        self.provenance["tool"]["version"] = coverage.version
        self.request["parameters"].update(expected_analyzers=analyzers, output_root=str(original.parent))
        self.response["result"].update(output_root=str(original.parent), analyzers=list(coverage.analyzers),
                                       artifacts=list(coverage.artifacts))
        # Provenance and the wire envelope are synthetic; only reports are empirical.
        from noctis_lorica.report_staging import stage_report_tree
        staged = stage_report_tree(self.f.identity, self.f.generation, original,
                                   staging_id=self.f.staging_id, quiescent=lambda: True)
        manifest = self.build(staged)
        self.assertEqual({row["path"]: row["sha256"] for row in manifest.document()["inventory"]}, expected)
        self.assertEqual([row["findings_count"] for row in manifest.document()["analyzers"]], [0, 3])
        self.assertEqual(self.verify(staged, manifest), manifest)
