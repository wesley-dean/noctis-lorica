"""Exercise compact independent selection and protected retained metadata.

All records are fictional and do not establish upstream authenticity, native
database compatibility, independent external protection, or live analysis.
"""

import copy
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import (
    MegaLinterSettingsError, parse_megalinter_settings,
)
from noctis_lorica.intelligence_selection import (
    IntelligenceSelectionError, REFERENCE_IMAGE, check_intelligence_scope,
    parse_intelligence_selection, read_pinned_record, verify_intelligence_selection,
)
from noctis_lorica.plugin_protocol import MAX_REQUEST_BYTES

LOCAL_IMAGE = "sha256:" + "b" * 64
TRIVY = "REPOSITORY_TRIVY"
NOW = datetime(2026, 12, 5, 21, tzinfo=timezone.utc)


def canonical(value):
    """Encode fixture metadata using the canonical governed representation."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True).encode("ascii")


def trivy_selection(base, *, extra_entries=0):
    """Retain an independently selected fictional record under a protected root.

    The synthetic inventory is intentionally not a real native database.
    Optionally make the canonical record exceed the common request bound
    without exceeding the separate prepared-intelligence record bound.
    """
    root = base / "trivy"
    root.mkdir(mode=0o700)
    records = base / "records"
    records.mkdir(mode=0o700)
    metadata = {"schema": "trivy-db-v2", "distribution": "fictional provider",
                "verification_record_id": "fixture-verification", "upstream_release": None,
                "built_at": "2026-12-05T18:00:00Z", "acquired_at": "2026-12-05T19:00:00Z",
                "prepared_at": "2026-12-05T20:00:00Z", "expires_at": "2026-12-05T21:30:00Z",
                "max_age_seconds": 86400}
    inventory = [
        {"path": "db", "kind": "directory", "size": None, "sha256": None},
        {"path": "db/trivy.db", "kind": "file", "size": 1, "sha256": "a" * 64},
    ]
    for index in range(extra_entries):
        inventory.append({"path": f"db/z{index:05d}-" + "x" * 110,
                          "kind": "file", "size": 1, "sha256": "a" * 64})
    document = {"schema_version": 1, "snapshot_id": "fixture-trivy",
                "analyzer_id": TRIVY, "analyzer_version": "0.76.1",
                "local_image_id": LOCAL_IMAGE, "inputs": {"db": metadata},
                "inventory": inventory}
    raw = canonical(document)
    digest = hashlib.sha256(raw).hexdigest()
    record = records / (digest + ".json")
    record.write_bytes(raw)
    record.chmod(0o600)
    expected = {key: document[key] for key in ("snapshot_id", "analyzer_id",
                                               "analyzer_version", "local_image_id")}
    expected["inputs"] = {"db": {"schema": "trivy-db-v2", "max_age_seconds": 86400}}
    return {"schema_version": 1, "minimum_free_bytes": 1,
            "analyzers": {TRIVY: {"root": str(root), "record_path": str(record),
                                 "sha256": digest, "expected": expected}}}


class IntelligenceSelectionTests(unittest.TestCase):
    """Verify exact selection, independent freshness and historical metadata access."""

    def setUp(self):
        """Prepare protected fixture ancestry and a separately retained record."""
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.selection = trivy_selection(self.base)
        self.row = self.selection["analyzers"][TRIVY]
        self.record = Path(self.row["record_path"])

    def verify(self, value=None, **overrides):
        """Observe the exact selected metadata, without executing any analyzer."""
        options = {"expected_analyzers": [TRIVY], "local_image_id": LOCAL_IMAGE,
                   "excluded_roots": (self.base / "unrelated",), "now": NOW}
        options.update(overrides)
        return verify_intelligence_selection(
            parse_intelligence_selection(self.selection if value is None else value), **options)

    def test_pure_historical_configuration_and_retained_record(self):
        """Historical settings remain readable after record loss, unlike current admission."""
        value = {"image": REFERENCE_IMAGE, "digest": "sha256:" + "a" * 64,
                 "config_path": str(self.base / "central.yml"),
                 "execution_identity": {"uid": 1000, "gid": 1000},
                 "prepared_intelligence": self.selection}
        selected = parse_megalinter_settings(value)
        original, = self.verify()
        self.assertEqual(original.record, self.record.read_bytes())
        self.assertEqual(original.sha256, self.row["sha256"])
        self.record.unlink()
        self.assertEqual(parse_megalinter_settings(value), selected)
        with self.assertRaises(IntelligenceSelectionError):
            self.verify()
        legacy = dict(value)
        del legacy["prepared_intelligence"]
        self.assertIsNone(parse_megalinter_settings(legacy).prepared_intelligence)
        for change in ({"image": "example/scanner"}, {"execution_identity": None}):
            with self.assertRaises(MegaLinterSettingsError):
                parse_megalinter_settings(dict(value, **change))

    def test_closed_policy_and_scope(self):
        """Reject noncanonical, partial, substituted or unsupported selections."""
        pin = parse_intelligence_selection(self.selection)
        for change in ({"schema_version": True}, {"schema_version": 2},
                       {"minimum_free_bytes": 0}, {"minimum_free_bytes": True},
                       {"analyzers": {}}, {"unexpected": True}):
            with self.subTest(change=change), self.assertRaises(IntelligenceSelectionError):
                parse_intelligence_selection(dict(self.selection, **change))
        for field, value in (("sha256", "0" * 64), ("root", "relative"),
                             ("record_path", str(self.base / "wrong.json")),
                             ("root", str(self.record.parent))):
            bad = copy.deepcopy(self.selection)
            bad["analyzers"][TRIVY][field] = value
            with self.subTest(field=field), self.assertRaises(IntelligenceSelectionError):
                parse_intelligence_selection(bad)
        for field, value in (("analyzer_version", "0.0.0"), ("analyzer_id", "other"),
                             ("inputs", {"db": {"schema": "wrong", "max_age_seconds": 86400}})):
            bad = copy.deepcopy(self.selection)
            bad["analyzers"][TRIVY]["expected"][field] = value
            with self.subTest(field=field), self.assertRaises(IntelligenceSelectionError):
                parse_intelligence_selection(bad)
        for options in ({"expected_analyzers": []}, {"expected_analyzers": [TRIVY, TRIVY]},
                        {"expected_analyzers": [TRIVY, "REPOSITORY_SEMGREP"]},
                        {"local_image_id": "sha256:" + "c" * 64},
                        {"excluded_roots": (self.base,)}):
            with self.subTest(options=options), self.assertRaises(IntelligenceSelectionError):
                self.verify(**options)
        with self.assertRaises(IntelligenceSelectionError):
            check_intelligence_scope(pin + b" ", expected_analyzers=[TRIVY],
                                     local_image_id=LOCAL_IMAGE)

    def test_current_freshness_and_exact_policy(self):
        """Historical metadata can be read after expiry; current selection must fail."""
        later = datetime(2026, 12, 5, 21, 30, tzinfo=timezone.utc)
        with self.assertRaises(IntelligenceSelectionError):
            self.verify(now=later)
        self.assertEqual(read_pinned_record(self.row).sha256, self.row["sha256"])
        for field, value in (("snapshot_id", "different"), ("inputs", {
                "db": {"schema": "trivy-db-v2", "max_age_seconds": 86399}})):
            bad = copy.deepcopy(self.selection)
            bad["analyzers"][TRIVY]["expected"][field] = value
            with self.subTest(field=field), self.assertRaises(IntelligenceSelectionError):
                self.verify(bad)

    def test_unsafe_or_changed_retained_record(self):
        """Reject changed bytes, write exposure, hard links and symbolic links."""
        original = self.record.read_bytes()
        self.record.write_bytes(original + b" ")
        with self.assertRaises(IntelligenceSelectionError):
            self.verify()
        self.record.write_bytes(original)
        self.record.chmod(0o666)
        with self.assertRaises(IntelligenceSelectionError):
            self.verify()
        self.record.chmod(0o600)
        other = self.record.with_name("other.json")
        os.link(self.record, other)
        with self.assertRaises(IntelligenceSelectionError):
            self.verify()
        other.unlink()
        self.record.rename(other)
        self.record.symlink_to(other)
        with self.assertRaises(IntelligenceSelectionError):
            self.verify()

    def test_large_record_stays_out_of_wire_selection(self):
        """A record exceeding the 1 MiB wire limit has only a small digest reference."""
        large = self.base / "large"
        large.mkdir(mode=0o700)
        selection = trivy_selection(large, extra_entries=6500)
        row = selection["analyzers"][TRIVY]
        record, = self.verify(selection)
        self.assertGreater(len(record.record), MAX_REQUEST_BYTES)
        self.assertEqual(row["sha256"], record.sha256)
        self.assertLess(len(parse_intelligence_selection(selection)), 65536)
