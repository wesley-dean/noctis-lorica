"""Exercise immutable scan generation manifest declarations with offline fixtures."""

import copy
import hashlib
import json
import unittest
from pathlib import Path

from noctis_lorica.scan_manifest import (
    GenerationIdentity, ManifestValidationError, build_manifest,
    new_generation_identity, parse_manifest,
)

FIXTURE = Path(__file__).resolve().parents[2] / "doc/scan-manifest-v1.example.json"


class ScanManifestTests(unittest.TestCase):
    """Validate provenance, conservative coverage and report inventory consistency."""

    def setUp(self) -> None:
        """Load the synthetic published-contract example for each test."""
        self.value = json.loads(FIXTURE.read_bytes())

    def test_identity_and_immutable_canonical_record(self) -> None:
        """Allocate separate retry identities without using timestamps or source SHA."""
        first = build_manifest(self.value)
        identity = first.identity
        retry = new_generation_identity(identity.deployment_id, identity.run_id,
                                        identity.project_id, identity.scanner_instance_id)
        later = new_generation_identity(identity.deployment_id, identity.run_id,
                                        identity.project_id, identity.scanner_instance_id)
        self.assertNotEqual(retry.generation_id, later.generation_id)
        self.assertNotEqual(retry.generation_id, identity.generation_id)
        self.assertEqual(retry.run_id, identity.run_id)
        self.assertEqual(parse_manifest(FIXTURE.read_bytes()), first)
        self.assertEqual(first.sha256, hashlib.sha256(first.record).hexdigest())
        self.assertEqual(first.record, json.dumps(self.value, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":")).encode("ascii"))
        detached = first.document()
        detached["source"]["branch"] = "changed"
        self.assertEqual(first.document()["source"]["branch"], "main")
        self.assertIsNone(first.document()["analyzers"][0]["database_version"])
        self.assertNotIn(identity.project_id, repr(first))
        with self.assertRaises(ManifestValidationError):
            GenerationIdentity(identity.deployment_id, identity.run_id, identity.project_id,
                               identity.scanner_instance_id, identity.project_id)

    def test_required_provenance_and_strict_json(self) -> None:
        """Reject omitted provenance, malformed dates and ambiguous JSON."""
        for key in ("run_id", "source", "tool", "plugin", "configuration", "scope", "inventory"):
            with self.subTest(key=key):
                candidate = copy.deepcopy(self.value)
                del candidate[key]
                with self.assertRaises(ManifestValidationError):
                    build_manifest(candidate)
        for change in ({"schema_version": True}, {"run_id": "run"},
                       {"finished_at": "2026-12-04T01:00:00.000000Z"},
                       {"finished_at": "2026-02-30T02:00:00.000000Z"}):
            with self.subTest(change=change), self.assertRaises(ManifestValidationError):
                build_manifest(dict(self.value, **change))
        for document in (b'{"schema_version":1,"schema_version":1}', b'{"x":NaN}', b'\xff', b""):
            with self.subTest(document=document), self.assertRaises(ManifestValidationError):
                parse_manifest(document)
        self.value["tool"]["image_digest"] = None
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)

    def test_coverage_and_unknown_metadata(self) -> None:
        """Unknown intelligence does not imply missing findings or successful analysis."""
        row = self.value["analyzers"][0]
        row.update(status="partial", reason="incomplete", findings_count=None)
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)
        self.value["outcome"] = "partial"
        self.assertEqual(build_manifest(self.value).document()["analyzers"][0]["status"], "partial")
        row["findings_count"] = 0
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)
        row["findings_count"] = None
        self.value["outcome"] = "failure"
        self.value["execution"] = "unknown"
        row.update(status="unknown", reason="missing_evidence", sarif_supported=None)
        self.value["artifacts"] = []
        self.value["tool"]["version"] = None
        self.assertEqual(build_manifest(self.value).document()["outcome"], "failure")
        self.value["scope"]["expected_analyzers"].append("MISSING")
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)

    def test_artifact_reference_and_tree_consistency(self) -> None:
        """Reject missing files, traversal, duplicates and non-directory parents."""
        for path in ("../outside", "/absolute", "sarif//report", "sarif/../report",
                     "sarif\\report", "missing.sarif", "sarif"):
            with self.subTest(path=path):
                candidate = copy.deepcopy(self.value)
                candidate["artifacts"][0]["path"] = path
                with self.assertRaises(ManifestValidationError):
                    build_manifest(candidate)
        for inventory in (self.value["inventory"][::-1],
                          self.value["inventory"] + [self.value["inventory"][-1]],
                          [item for item in self.value["inventory"] if item["path"] != "sarif"]):
            with self.subTest(inventory=inventory), self.assertRaises(ManifestValidationError):
                build_manifest(dict(self.value, inventory=inventory))
        with self.assertRaises(ManifestValidationError):
            build_manifest(dict(self.value, artifacts=[]))
        self.value["inventory"][1]["size"] = True
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)

    def test_version_two_execution_identity_and_intelligence_digest(self) -> None:
        """Bind numeric execution identity while retaining exact version-one parsing."""
        legacy = build_manifest(self.value)
        candidate = copy.deepcopy(self.value)
        candidate["schema_version"] = 2
        candidate["execution_identity"] = {"uid": 1000, "gid": 1001}
        candidate["analyzers"][0]["intelligence_sha256"] = "c" * 64
        current = build_manifest(candidate)
        self.assertEqual(parse_manifest(current.record), current)
        self.assertEqual(current.document()["execution_identity"], {"uid": 1000, "gid": 1001})
        self.assertEqual(current.document()["analyzers"][0]["intelligence_sha256"], "c" * 64)
        self.assertEqual(parse_manifest(legacy.record), legacy)
        for identity in ({"uid": 0, "gid": 1001}, {"uid": 1000, "gid": "1001"}):
            changed = copy.deepcopy(candidate)
            changed["execution_identity"] = identity
            with self.subTest(identity=identity), self.assertRaises(ManifestValidationError):
                build_manifest(changed)
        changed = copy.deepcopy(candidate)
        changed["analyzers"][0]["intelligence_sha256"] = "not-a-digest"
        with self.assertRaises(ManifestValidationError):
            build_manifest(changed)
        changed = copy.deepcopy(self.value)
        changed["execution_identity"] = {"uid": 1000, "gid": 1001}
        with self.assertRaises(ManifestValidationError):
            build_manifest(changed)

    def test_credential_guard(self) -> None:
        """Suppress known credentials and recognized credential metadata."""
        secret = "synthetic-credential-secret"
        self.value["configuration"]["identity"] = secret
        with self.assertRaisesRegex(ManifestValidationError, "^invalid or inconsistent scan manifest$"):
            build_manifest(self.value, known_credentials=(secret,))
        self.value["configuration"]["identity"] = "central-policy"
        self.value["source"]["namespace"] = "https://user:secret@example.invalid"
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)
        self.value["source"]["namespace"] = "example"
        self.value["tool"]["token"] = secret
        with self.assertRaises(ManifestValidationError):
            build_manifest(self.value)
