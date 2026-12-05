"""Check the selected operator-run POC C evidence without remote I/O."""

import json
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1] / "fixtures/empirical/defectdojo"


def _events(name):
    """Load the selected JSONL records, not raw provider responses."""
    return [json.loads(line) for line in (_ROOT / name).read_text(encoding="utf-8").splitlines()]


def _of(records, event):
    """Return records for the given journal event in observed order."""
    return [row for row in records if row["event"] == event]


class DefectDojoEmpiricalTests(unittest.TestCase):
    """Preserve observed identities, policy fields and ambiguity distinctions."""

    def setUp(self):
        """Load both preserved offline journals."""
        self.baseline = _events("observations.jsonl")
        self.followup = _events("reconciliation.jsonl")

    def test_provenance(self):
        """Require the recorded version and original archive references."""
        self.assertEqual((len(self.baseline), len(self.followup)), (172, 46))
        first = _of(self.baseline, "schema")[0]
        self.assertEqual(first, _of(self.followup, "schema")[0])
        self.assertEqual(first["version"], "3.5.400")
        manifest = dict((name, digest) for digest, name in
                        (line.split() for line in (_ROOT.parent / "megalinter/SHA256SUMS")
                         .read_text(encoding="utf-8").splitlines() if line.strip()))
        inputs = _of(self.baseline, "fixture_inputs")[0]
        for key, digest in inputs["archives"].items():
            name = "noctis-lorica-test-repo-" + key + "-megalinter_reports.tar.gz"
            self.assertEqual(manifest[name], digest)

    def test_context_identity(self):
        """Correlate explicit creation, retrieval and occupancy evidence."""
        expected = {"product_types": 2, "products": 1, "engagements": 1}
        for row in _of(self.baseline, "created"):
            self.assertEqual(row["response"], row["retrieved"])
            self.assertEqual(row["retrieved"]["id"], expected[row["resource"]])
        for resource, identity in expected.items():
            rows = [row for row in _of(self.baseline, "listing")
                    if row["resource"] == resource]
            self.assertEqual([row["count"] for row in rows], [0, 1])
            self.assertEqual(rows[1]["rows"][0]["id"], identity)

    def test_import_contract(self):
        """Check observed request fields and independently selected Test IDs."""
        records = self.baseline + self.followup
        intents = [row for row in _of(records, "mutation_intent")
                   if row["path"] in ("import-scan/", "reimport-scan/")]
        self.assertEqual(len(intents), 10)
        builds = set()
        for row in intents:
            fields = row["fields"]
            self.assertEqual(fields["scan_type"], "SARIF")
            self.assertEqual(fields["minimum_severity"], "Info")
            for key in ("auto_create_context", "close_old_findings",
                        "close_old_findings_product_scope", "push_to_jira", "verified"):
                self.assertIs(fields[key], False)
            self.assertNotIn(fields["build_id"], builds)
            builds.add(fields["build_id"])
            if row["path"] == "import-scan/":
                self.assertEqual(fields["engagement"], 1)
                self.assertIn(fields["test_title"], ("megalinter-trivy", "megalinter-semgrep"))
            else:
                self.assertIn(fields["test"], (1, 2))
                self.assertIs(fields["do_not_reactivate"], True)
        responses = _of(records, "import_response")
        self.assertEqual(len(responses), 8)
        for row in responses:
            response = row["response"]
            self.assertIs(response["deduplication_complete"], True)
            self.assertEqual(response["test"], response["test_id"])
            self.assertEqual(response["engagement_id"], 1)
            self.assertEqual(response["product_id"], 1)
            self.assertEqual(response["product_type_id"], 2)
            self.assertIn(response["build_id"], builds)
        self.assertEqual(responses[-1]["response"]["deduplication_execution_mode"], "async_wait")

    def test_history_and_finding_identity(self):
        """Observe distinct operation history despite stable finding identity."""
        observations = _of(self.baseline + self.followup, "observation")
        self.assertEqual(len(observations), 8)
        for row, expected in zip(observations, range(1, 9)):
            self.assertEqual(set(row["history_ids"]) - set(row["previous_history_ids"]), {expected})
            self.assertEqual(row["finding_ids"], [1, 2, 3] if row["test"] == 1 else [])
        triage = _of(self.baseline, "triage")[0]["finding"]
        self.assertIs(triage["verified"], True)
        after = [row for row in _of(self.followup, "listing")
                 if row["resource"] == "findings"]
        self.assertTrue(after)
        for row in after:
            self.assertEqual(row["count"], 3)
            findings = sorted(row["rows"], key=lambda item: item["id"])
            self.assertEqual([item["id"] for item in findings], [1, 2, 3])
            self.assertEqual(findings[0], triage)
            self.assertTrue(all(item["active"] and not item["duplicate"] for item in findings))

    def test_rejection_and_unobserved_completion(self):
        """Keep observed HTTP rejection and missing response distinct."""
        malformed = _of(self.baseline, "malformed_response")[0]
        self.assertEqual(malformed["status"], 400)
        comparison = _of(self.baseline, "malformed_comparison")[0]
        self.assertEqual(comparison["before_ids"], comparison["after_ids"])
        self.assertEqual(comparison["before_history"], comparison["after_history"])
        uncertain = _of(self.followup, "reconciliation")[0]
        self.assertEqual(uncertain["matching_import_ids"], [9])
        self.assertEqual(uncertain["new_history_ids"], [9])
        self.assertEqual(uncertain["deduplication_completion"], "unobserved")
        self.assertIs(uncertain["selected_findings_unchanged"], True)
        last_intent = _of(self.followup, "mutation_intent")[-1]
        last_test = _of(self.followup, "test")[-1]["test"]
        self.assertNotEqual(last_test["build_id"], last_intent["fields"]["build_id"])
        self.assertIs(_of(self.followup, "response_unobserved")[0]["request_send_returned"], True)
