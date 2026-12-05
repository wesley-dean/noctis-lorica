"""Check selected POC C disposition evidence without remote I/O."""

import json
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1] / "fixtures/empirical/defectdojo"


class DefectDojoTriageEvidenceTests(unittest.TestCase):
    """Verify recorded, version-specific disposition observations."""

    def setUp(self):
        """Load the compact operator journal projection."""
        self.evidence = json.loads((_ROOT / "triage-selected.json").read_text(encoding="utf-8"))
        self.snapshots = {row["label"]: row for row in self.evidence["snapshots"]}

    def test_analyst_actions(self):
        """Distinguish verified, false-positive, accepted-risk and mitigated states."""
        self.assertEqual(self.evidence["schema"]["version"], "3.5.400")
        baseline = self.snapshots["baseline"]["findings"]
        self.assertEqual([row[0] for row in baseline], [7, 8, 9])
        self.assertTrue(all(row[1:6] == [True, False, False, False, False] for row in baseline))
        triaged = self.snapshots["triaged"]["findings"]
        self.assertEqual(triaged[0][1:6], [True, True, False, False, False])
        self.assertEqual(triaged[1][1:6], [False, False, True, False, True])
        self.assertEqual(triaged[2][1:6], [False, False, False, True, False])
        self.assertEqual(triaged[2][-1], [2])
        self.assertEqual(self.evidence["risk"]["accepted_findings"], [9])
        self.assertEqual(self.snapshots["verified-identical"]["findings"], triaged)
        mitigated = self.snapshots["mitigated"]["findings"]
        self.assertEqual(mitigated[0][1:6], [False, True, False, False, True])
        self.assertIsNotNone(mitigated[0][6])

    def test_reimports_preserve_selected_state(self):
        """Require distinct correlated history and unchanged selected dispositions."""
        imports = self.evidence["imports"]
        self.assertEqual([row["history_id"] for row in imports], list(range(13, 21)))
        self.assertEqual(len({row["build_id"] for row in imports}), 8)
        self.assertTrue(all(row["deduplication_complete"] is True for row in imports))
        self.assertEqual(imports[-1]["deduplication_execution_mode"], "async_wait")
        self.assertEqual(imports[4]["findings_affected"], [])
        self.assertEqual(imports[5]["findings_affected"], [])
        self.assertEqual(imports[6]["findings_affected"], [8, 9])
        mitigated = self.snapshots["mitigated"]["findings"]
        for label in ("mitigated-identical", "reduced", "valid-empty", "positive-return",
                      "semgrep-independent", "missing-report-not-submitted", "malformed-after"):
            self.assertEqual(self.snapshots[label]["findings"], mitigated)
        before = self.snapshots["positive-return"]
        after = self.snapshots["semgrep-independent"]
        self.assertEqual(before["trivy_history"], after["trivy_history"])
        self.assertEqual(after["semgrep_history"], [14, 20])
        self.assertEqual(after["semgrep_findings"], [])

    def test_missing_and_malformed_controls(self):
        """Require non-submission for missing and observed rejection for malformed."""
        self.assertEqual(self.evidence["missing"], {"report_present": False, "submitted": False})
        self.assertEqual(self.evidence["malformed"]["status"], 400)
        before = self.snapshots["semgrep-independent"]
        for label in ("missing-report-not-submitted", "malformed-after"):
            for key in ("findings", "semgrep_findings", "trivy_history", "semgrep_history"):
                self.assertEqual(self.snapshots[label][key], before[key])
