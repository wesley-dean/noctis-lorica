"""Exercise incomplete scan preservation using real local publication fixtures."""

import json
import shutil
import unittest
from unittest.mock import patch

from noctis_lorica.diagnostic_preservation import (
    DiagnosticPreservationError, PreservationState, preserve_incomplete_scan,
)
from noctis_lorica.generation_publication import MANIFEST_NAME
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.report_inventory import verify_report_inventory
from noctis_lorica.report_staging import REPORT_NAME
import test_report_inventory
import test_report_staging


class DiagnosticPreservationTests(unittest.TestCase):
    """Separate incomplete primary scan outcome from preservation evidence."""

    def setUp(self):
        """Prepare protected isolated output and persistent storage."""
        self.fixture = test_report_inventory.ReportInventoryTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f = self.fixture.f
        (self.f.storage / "locks").mkdir(mode=0o700)
        output = self.f.source.parent / "output"
        output.mkdir(mode=0o700)
        source = output / REPORT_NAME
        self.f.source.rename(source)
        self.f.source = source
        self.fixture.request["parameters"]["output_root"] = str(output)
        self.fixture.response["result"]["output_root"] = str(output)
        self.final = self.f.parent / self.f.generation.generation_id

    def preserve(self, **overrides):
        """Invoke with independently synthetic attempt provenance and authority."""
        options = {
            "staging_id": self.f.staging_id, "provenance": self.fixture.provenance,
            "request": json.dumps(self.fixture.request).encode(),
            "response": json.dumps(self.fixture.response).encode(),
            "authorized": lambda: True, "quiescent": lambda: True,
        }
        options.update(overrides)
        return preserve_incomplete_scan(self.f.identity, self.f.generation, **options)

    def failure_response(self):
        """Represent a correlated failed scanner response with no structured result."""
        self.fixture.response.update(
            outcome="failure", result=None,
            errors=[{"code": "operation_failed", "retryable": False}])

    def partial_response(self):
        """Retain one corroborated analyzer while a second analyzer failed."""
        self.fixture.request["parameters"]["expected_analyzers"].append("OTHER")
        self.fixture.provenance["scope"]["expected_analyzers"].append("OTHER")
        self.fixture.response.update(
            outcome="partial", errors=[{"code": "incomplete", "retryable": False}])
        self.fixture.response["result"]["execution"] = "failed"
        self.fixture.response["result"]["analyzers"].append({
            "analyzer_id": "OTHER", "status": "failed", "reason": "execution_failed",
            "findings_count": None, "sarif_supported": True,
        })

    def assert_published(self, result, original):
        """Check unchanged source, exact published bytes and actual inventory."""
        self.assertIs(result.preservation, PreservationState.PUBLISHED)
        self.assertFalse(result.complete)
        self.assertEqual(test_report_staging.contents(self.f.source), original)
        self.assertEqual(test_report_staging.contents(self.final / REPORT_NAME), original)
        self.assertEqual((self.final / MANIFEST_NAME).read_bytes(), result.manifest.record)
        self.assertEqual(verify_report_inventory(
            self.f.identity, self.f.generation, document=result.manifest.record,
            expected_sha256=result.manifest.sha256, quiescent=lambda: True), result.manifest)
        return result.manifest.document()

    def test_failure_with_available_reports_and_logs(self):
        """Preserve all original files without manufacturing analyzer observations."""
        self.failure_response()
        before = test_report_staging.contents(self.f.source)
        result = self.preserve()
        document = self.assert_published(result, before)
        self.assertEqual(result.scan_outcome, "failure")
        self.assertEqual(result.diagnostic_code, "plugin_failure")
        self.assertEqual((document["outcome"], document["execution"]), ("failure", "unknown"))
        self.assertEqual(document["analyzers"][0]["status"], "unknown")
        self.assertIsNone(document["analyzers"][0]["findings_count"])
        self.assertIsNone(document["analyzers"][0]["sarif_supported"])
        self.assertEqual(document["artifacts"], [])
        again = self.preserve()
        self.assertIs(again.preservation, PreservationState.REJECTED)
        self.assertEqual((self.final / MANIFEST_NAME).read_bytes(), result.manifest.record)

    def test_partial_retains_independent_candidate(self):
        """Keep complete original references without changing failed scan outcome."""
        self.partial_response()
        before = test_report_staging.contents(self.f.source)
        result = self.preserve()
        document = self.assert_published(result, before)
        self.assertEqual(result.scan_outcome, "partial")
        self.assertEqual(result.diagnostic_code, "partial_result")
        self.assertEqual((document["outcome"], document["execution"]), ("partial", "failed"))
        self.assertEqual([row["status"] for row in document["analyzers"]], ["complete", "failed"])
        self.assertIsNone(document["analyzers"][1]["findings_count"])
        self.assertEqual(document["artifacts"], [
            {"path": "sarif/individual.sarif", "role": "individual_sarif", "analyzer_id": "SEMGREP"}])

    def test_timeout_with_absent_or_empty_output(self):
        """Record observed no-output states without creating an empty report."""
        shutil.rmtree(self.f.source)
        failure = InvocationTimeout("private diagnostic text")
        result = self.preserve(response=None, failure=failure)
        self.assertIs(result.preservation, PreservationState.NO_REPORT_ROOT)
        self.assertEqual((result.scan_outcome, result.diagnostic_code), ("failure", "timeout"))
        self.assertIsNone(result.manifest)
        self.assertFalse(result.complete)
        self.assertFalse(self.final.exists())
        self.assertFalse(self.f.expected.exists())
        self.f.source.mkdir(mode=0o700)
        result = self.preserve(response=None, failure=failure)
        self.assertIs(result.preservation, PreservationState.EMPTY_REPORT_ROOT)
        self.assertFalse(self.final.exists())
        self.assertFalse(self.f.expected.exists())

    def test_timeout_with_retained_output(self):
        """Keep original bytes with unknown coverage when no response survived."""
        before = test_report_staging.contents(self.f.source)
        self.fixture.provenance["tool"]["version"] = None
        result = self.preserve(response=None, failure=InvocationTimeout("private timeout"))
        document = self.assert_published(result, before)
        self.assertEqual(result.diagnostic_code, "timeout")
        self.assertEqual(document["outcome"], "failure")
        self.assertIsNone(document["tool"]["version"])
        self.assertEqual(document["analyzers"][0]["status"], "unknown")
        self.assertEqual(document["artifacts"], [])

    def test_unsafe_tree_and_unverified_quiescence(self):
        """Do not traverse live or unsafe output or mask the original failure."""
        self.failure_response()
        with patch("noctis_lorica.diagnostic_preservation._presence",
                   side_effect=AssertionError("unverified writer")) as observe:
            result = self.preserve(quiescent=lambda: False)
            observe.assert_not_called()
        self.assertIs(result.preservation, PreservationState.REJECTED)
        outside = self.f.source.parent / "outside"
        outside.write_bytes(b"external")
        link = self.f.source / "unsafe"
        link.symlink_to(outside)
        result = self.preserve()
        self.assertIs(result.preservation, PreservationState.REJECTED)
        self.assertEqual(result.scan_outcome, "failure")
        self.assertTrue(link.is_symlink())
        self.assertEqual(outside.read_bytes(), b"external")
        self.assertFalse(self.final.exists())

    def test_missing_declared_complete_artifact(self):
        """Do not publish a manifest that references missing original evidence."""
        self.partial_response()
        (self.f.source / "sarif" / "individual.sarif").unlink()
        result = self.preserve()
        self.assertIs(result.preservation, PreservationState.REJECTED)
        self.assertEqual(result.scan_outcome, "partial")
        self.assertFalse(self.final.exists())

    def test_uncertain_publication_does_not_retry(self):
        """Keep the incomplete primary outcome on a refused or uncertain rename."""
        self.failure_response()
        with patch("noctis_lorica.generation_publication._rename_noreplace",
                   side_effect=OSError("private failure")) as rename:
            result = self.preserve()
        rename.assert_called_once()
        self.assertIs(result.preservation, PreservationState.INDETERMINATE)
        self.assertEqual(result.scan_outcome, "failure")
        self.assertIsNone(result.manifest)
        self.assertTrue(self.f.expected.exists())
        self.assertFalse(self.final.exists())

    def test_reject_unestablished_or_invalid_attempt(self):
        """Never downgrade invalid response bytes or a successful attempt."""
        for options in ({}, {"response": b"{}"}, {"response": None}):
            with self.subTest(options=options), self.assertRaises(DiagnosticPreservationError):
                self.preserve(**options)
        self.assertFalse(self.final.exists())
        self.assertFalse(self.f.expected.exists())
