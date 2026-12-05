"""Verify original SARIF selection against empirical and synthetic controls."""

import hashlib
import json
import os
import unittest
from dataclasses import replace
from pathlib import Path

from noctis_lorica.adapters.defectdojo_policy import ImportPolicyError, map_import_policy
from noctis_lorica.adapters.defectdojo_stream import StreamKey
from noctis_lorica.adapters.defectdojo_sarif import SarifSelectionError, select_individual_sarif
from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.scan_manifest import build_manifest
from test_megalinter_coverage import _copy_reports
import test_report_inventory

_SEMGREP = "REPOSITORY_SEMGREP"
_TRIVY = "REPOSITORY_TRIVY"
_EXPECTED = [_SEMGREP, _TRIVY]


class SarifSelectionTests(unittest.TestCase):
    """Select only complete parser-candidate original bytes, without live I/O."""

    def setUp(self):
        """Reuse the existing isolated inventory and provenance test setup."""
        self.fixture = test_report_inventory.ReportInventoryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f

    def prepare(self, control="findings", *, extra=False):
        """Construct a synthetic published layout from checksummed original members.

        The rename is fixture setup, not an implementation or qualification
        of immutable publication. Source and execution provenance are synthetic.
        """
        f = self.fixture
        root = self.f.source.parent / "empirical" / REPORT_NAME
        root.parent.mkdir()
        _copy_reports(control, root)
        if extra:
            # Nine extra synthetic structural candidates, not empirical reports.
            for name in ("CHECKOV", "DEVSKIM", "DUSTILOCK", "GITLEAKS", "GRYPE",
                         "KICS", "KINGFISHER", "SECRETLINT", "TRIVY_SBOM"):
                (root / "sarif" / ("REPOSITORY_" + name + ".sarif")).write_bytes(b"{}")
            (root / "sarif/REPOSITORY_TRIVY.sarif.aux.json").write_bytes(b"{}")
        coverage = classify_reports(root, _EXPECTED)
        f.provenance["scope"]["expected_analyzers"] = _EXPECTED.copy()
        f.provenance["tool"]["version"] = coverage.version
        f.request["parameters"].update(expected_analyzers=_EXPECTED.copy(),
                                       output_root=str(root.parent))
        f.response["result"].update(output_root=str(root.parent), analyzers=list(coverage.analyzers),
                                    artifacts=list(coverage.artifacts))
        if any(row["status"] != "complete" for row in coverage.analyzers):
            f.response.update(outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
        staged = stage_report_tree(self.f.identity, self.f.generation, root,
                                   staging_id=self.f.staging_id, quiescent=lambda: True)
        self.manifest = f.build(staged)
        self.generation_dir = self.f.parent / self.f.generation.generation_id
        staged.directory.rename(self.generation_dir)
        self.reports = self.generation_dir / REPORT_NAME
        (self.generation_dir / "manifest.json").write_bytes(self.manifest.record)

    def select(self, analyzer=_TRIVY, **changes):
        """Call the exact generation selector with independently synthetic guards."""
        options = {"document": self.manifest.record, "expected_sha256": self.manifest.sha256,
                   "analyzer_id": analyzer, "observed_version": "3.5.400",
                   "authorized_published": lambda: True, "quiescent": lambda: True}
        options.update(changes)
        return select_individual_sarif(self.f.identity, self.f.generation, **options)

    def use_document(self, value):
        """Build a synthetic internally consistent alternative manifest."""
        self.manifest = build_manifest(value)

    def test_empirical_original_and_structural_exclusions(self):
        """Select two original reports from eleven structural names, never aggregate/aux."""
        self.prepare(extra=True)
        before = {str(p.relative_to(self.reports)): p.read_bytes()
                  for p in self.reports.rglob("*") if p.is_file()}
        self.assertEqual(len(list((self.reports / "sarif").glob("*.sarif"))), 11)
        for analyzer, count, digest in (
                (_SEMGREP, 0, "b9932b70239e9e2534137c9fb9ff5aad8291f5f39a200d0077023c7f69244899"),
                (_TRIVY, 3, "839c95a479c3b3a72144e5ff02cb88b4f031c2dfc7aee34604617fe5292bc5bd")):
            with self.subTest(analyzer=analyzer):
                result = self.select(analyzer)
                self.assertEqual(result.data, before[result.path])
                self.assertEqual(result.sha256, hashlib.sha256(result.data).hexdigest())
                self.assertEqual(result.sha256, digest)
                self.assertEqual(result.findings_count, count)
                self.assertEqual(result.manifest_sha256, self.manifest.sha256)
                self.assertEqual(result.generation, self.f.generation)
                self.assertNotIn("CVE-", repr(result))
        for name in ("REPOSITORY_TRIVY_SBOM", "REPOSITORY_GITLEAKS", "../outside"):
            with self.assertRaises(SarifSelectionError):
                self.select(name)
        self.assertEqual(before, {str(p.relative_to(self.reports)): p.read_bytes()
                                 for p in self.reports.rglob("*") if p.is_file()})

    def test_empty_original(self):
        """A complete verified empty original is valid evidence, not missing output."""
        self.prepare("empty")
        result = self.select()
        self.assertEqual(result.findings_count, 0)
        self.assertEqual(result.sha256, "91f4af1972b50834410dfa3b63f6711acd1e542a24d40dacf8ca0aab8967db7b")

    def test_failed_analyzer_and_independent_complete_stream(self):
        """Do not select failed Semgrep; retain independent complete Trivy evidence."""
        self.prepare("empty-failure")
        with self.assertRaises(SarifSelectionError):
            self.select(_SEMGREP)
        self.assertEqual(self.select().findings_count, 0)

    def test_integrity_and_authority(self):
        """Reject wrong version/digest, denied authority, tampering and linked paths."""
        self.prepare()
        for overrides in ({"observed_version": "3.5.401"}, {"expected_sha256": "0" * 64},
                          {"authorized_published": lambda: False}, {"quiescent": lambda: False}):
            with self.subTest(overrides=overrides), self.assertRaises(SarifSelectionError):
                self.select(**overrides)
        target = self.reports / "sarif" / (_TRIVY + ".sarif")
        original = target.read_bytes()
        target.write_bytes(original + b" ")
        with self.assertRaises(SarifSelectionError):
            self.select()
        target.unlink()
        outside = self.f.source / "outside.sarif"
        outside.write_bytes(original)
        for link in (lambda: target.symlink_to(outside), lambda: os.link(outside, target)):
            link()
            with self.assertRaises(SarifSelectionError):
                self.select()
            target.unlink()

    def test_wrong_artifact_role_or_path(self):
        """Reject a manifest referencing aggregate or auxiliary bytes as individual."""
        self.prepare(extra=True)
        original = self.manifest.document()
        for path in ("megalinter-report.sarif", "sarif/REPOSITORY_TRIVY.sarif.aux.json",
                     "sarif/REPOSITORY_TRIVY_SBOM.sarif"):
            value = json.loads(json.dumps(original))
            row = next(item for item in value["artifacts"] if item["analyzer_id"] == _TRIVY)
            row["path"] = path
            value["artifacts"].sort(key=lambda item: item["path"])
            self.use_document(value)
            with self.assertRaises(SarifSelectionError):
                self.select()

    def test_invalid_semantics_with_matching_inventory(self):
        """A consistent checksum cannot substitute for actual report semantics."""
        self.prepare()
        target = self.reports / "sarif" / (_TRIVY + ".sarif")
        source = json.loads(target.read_bytes())
        original = self.manifest.document()
        for modification in ("invalid_json", "wrong_driver", "missing_message", "wrong_rule_index"):
            data = json.loads(json.dumps(source))
            run = data["runs"][0]
            if modification == "wrong_driver":
                run["tool"]["driver"]["name"] = "unrelated"
            elif modification == "missing_message":
                del run["results"][0]["message"]
            elif modification == "wrong_rule_index":
                run["results"][0]["ruleIndex"] = -1
            encoded = b"not JSON" if modification == "invalid_json" else json.dumps(data).encode()
            target.write_bytes(encoded)
            value = json.loads(json.dumps(original))
            entry = next(item for item in value["inventory"] if item["path"] == "sarif/" + target.name)
            entry.update(size=len(encoded), sha256=hashlib.sha256(encoded).hexdigest())
            self.use_document(value)
            with self.subTest(modification=modification), self.assertRaises(SarifSelectionError):
                self.select()

    def test_private_stage_not_published(self):
        """A verified private layout is not a selectable generation."""
        self.prepare()
        self.generation_dir.rename(self.f.expected)
        with self.assertRaises(SarifSelectionError):
            self.select()

    def policy(self, selected, *, stream=None, generation=None, **changes):
        """Map the trusted synthetic selector output with closed test settings."""
        settings = {"server_url": "https://dojo.example.invalid", "api_path": "/api/v2/",
                    "import_path": "import-scan/", "reimport_path": "reimport-scan/",
                    "product_type": "Source Repositories", "engagement": "nightly",
                    "timeout_seconds": 30}
        generation = self.f.generation if generation is None else generation
        if stream is None:
            stream = StreamKey("dojo", self.f.generation.project_id,
                               self.f.generation.scanner_instance_id, _TRIVY)
        options = {"observed_version": "3.5.400", "recurring": False}
        options.update(changes.pop("options", {}))
        settings.update(changes)
        return map_import_policy(settings, selected, stream=stream, generation=generation, **options)

    def test_import_policy_matches_observed_fields(self):
        """Use the same explicit conservative fields for eligible positive and empty evidence."""
        self.prepare()
        journal = Path(__file__).resolve().parents[1] / "fixtures/empirical/defectdojo/observations.jsonl"
        intents = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
        for analyzer in (_TRIVY, _SEMGREP):
            selected = self.select(analyzer)
            stream = StreamKey("dojo", self.f.generation.project_id,
                               self.f.generation.scanner_instance_id, analyzer)
            for recurring in (False, True):
                with self.subTest(analyzer=analyzer, recurring=recurring):
                    fields = self.policy(selected, stream=stream, options={"recurring": recurring})
                    expected = {"scan_type": "SARIF", "minimum_severity": "Info",
                                "verified": False, "close_old_findings": False,
                                "close_old_findings_product_scope": False,
                                "push_to_jira": False, "auto_create_context": False}
                    if recurring:
                        expected["do_not_reactivate"] = True
                    self.assertEqual(fields, expected)
                    path = "reimport-scan/" if recurring else "import-scan/"
                    observed = [row["fields"] for row in intents
                                if row["event"] == "mutation_intent" and row["path"] == path]
                    self.assertTrue(observed)
                    for record in observed:
                        self.assertEqual({key: record[key] for key in fields}, fields)
                    fields["verified"] = True
                    self.assertEqual(self.policy(selected, stream=stream,
                                                 options={"recurring": recurring}), expected)

    def test_import_policy_rejects_overrides_and_wrong_scope(self):
        """Reject unsupported settings, missing selections and inconsistent identity."""
        self.prepare()
        selected = self.select()
        for changes in ({"verified": True}, {"close_old_findings": True},
                        {"minimum_severity": "Low"}, {"minimum_severity": "Critical"},
                        {"close_old_findings_product_scope": True}, {"push_to_jira": True},
                        {"auto_create_context": True}, {"do_not_reactivate": False},
                        {"options": {"observed_version": "3.5.401"}},
                        {"options": {"recurring": 1}}):
            with self.subTest(changes=changes), self.assertRaises(ImportPolicyError):
                self.policy(selected, **changes)
        for candidate in (None, replace(selected, findings_count=0),
                          replace(selected, path="megalinter-report.sarif"),
                          replace(selected, data=b""),
                          replace(selected, data=selected.data + b" ")):
            with self.assertRaises(ImportPolicyError):
                self.policy(candidate)
        wrong = StreamKey("dojo", self.f.generation.project_id,
                          self.f.generation.scanner_instance_id, _SEMGREP)
        with self.assertRaises(ImportPolicyError):
            self.policy(selected, stream=wrong)

    def test_import_policy_partial_independent_stream(self):
        """Never synthesize an empty upload for a failed analyzer in a partial scan."""
        self.prepare("empty-failure")
        selected = self.select()
        self.assertEqual(selected.findings_count, 0)
        self.assertIs(self.policy(selected, options={"recurring": True})["do_not_reactivate"], True)
        with self.assertRaises(SarifSelectionError):
            self.select(_SEMGREP)
        with self.assertRaises(ImportPolicyError):
            self.policy(None)
