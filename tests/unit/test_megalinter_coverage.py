"""Verify bounded coverage against original MegaLinter empirical reports."""

import hashlib
import json
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.adapters.megalinter_coverage import (
    CoverageEvidenceError, classify_reports,
)
from noctis_lorica.adapters.megalinter_scanner import REPORT_NAME, execute_request
from noctis_lorica.observation_protocol import parse_observation_response
import test_megalinter_scanner

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/empirical/megalinter"
_SEMGREP = "REPOSITORY_SEMGREP"
_TRIVY = "REPOSITORY_TRIVY"
_EXPECTED = [_SEMGREP, _TRIVY]


def _copy_reports(control, output):
    """Copy selected original regular members after checking archive integrity."""
    name = "noctis-lorica-test-repo-" + control + "-megalinter_reports.tar.gz"
    manifest = dict((filename, digest) for digest, filename in
                    (line.split() for line in (_FIXTURES / "SHA256SUMS").read_text().splitlines()
                     if line.strip()))
    archive = _FIXTURES / name
    if hashlib.sha256(archive.read_bytes()).hexdigest() != manifest[name]:
        raise AssertionError("empirical archive checksum mismatch")
    output.mkdir(exist_ok=True)
    allowed = {"megalinter.log", "megalinter-report.sarif"}
    for analyzer in _EXPECTED:
        allowed.add("sarif/" + analyzer + ".sarif")
        for suffix in ("SUCCESS", "WARNING", "ERROR"):
            allowed.add("linters_logs/" + analyzer + "-" + suffix + ".log")
    copied = set()
    with tarfile.open(archive, "r:gz") as source:
        for member in source:
            parts = Path(member.name).parts
            if REPORT_NAME not in parts:
                continue
            relative = "/".join(parts[parts.index(REPORT_NAME) + 1:])
            if relative not in allowed:
                continue
            if not member.isfile() or relative in copied or member.size > 16 * 1024 * 1024:
                raise AssertionError("unexpected empirical member")
            destination = output / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source.extractfile(member) as stream:
                destination.write_bytes(stream.read())
            copied.add(relative)


class CoverageTests(unittest.TestCase):
    """Exercise unchanged empirical inputs and independently altered copies."""

    def setUp(self):
        """Create a private report workspace."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def test_original_controls(self):
        """Distinguish empty, positive, failed, and timed-out analyzer evidence."""
        for control, semgrep, trivy in (
                ("empty", ("complete", 0), ("complete", 0)),
                ("clean", ("complete", 0), ("complete", 0)),
                ("findings", ("complete", 0), ("complete", 3)),
                ("empty-failure", ("failed", None), ("complete", 0)),
                ("empty-timeout", ("failed", None), ("complete", 0))):
            with self.subTest(control=control):
                root = self.root / control / REPORT_NAME
                root.parent.mkdir()
                _copy_reports(control, root)
                before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
                result = classify_reports(root, _EXPECTED)
                self.assertEqual(result.version, "v10.2.0")
                self.assertTrue(result.summary_completed)
                self.assertEqual([(item["status"], item["findings_count"])
                                  for item in result.analyzers], [semgrep, trivy])
                self.assertEqual([item["analyzer_id"] for item in result.artifacts],
                                 _EXPECTED if semgrep[0] == "complete" else [_TRIVY])
                self.assertTrue(all(item["role"] == "individual_sarif"
                                    for item in result.artifacts))
                self.assertEqual(before, {path: path.read_bytes()
                                          for path in root.rglob("*") if path.is_file()})

    def test_missing_invalid_and_contradictory(self):
        """Do not infer zero from missing or conflicting evidence."""
        for alteration, expected in (("missing", "unknown"), ("invalid", "partial"),
                                     ("conflicting", "partial"), ("skipped", "partial")):
            with self.subTest(alteration=alteration):
                root = self.root / alteration / REPORT_NAME
                root.parent.mkdir()
                _copy_reports("findings", root)
                sarif = root / "sarif" / (_SEMGREP + ".sarif")
                if alteration == "missing":
                    sarif.unlink()
                elif alteration == "invalid":
                    sarif.write_bytes(b"{")
                elif alteration == "conflicting":
                    (root / "linters_logs" / (_SEMGREP + "-ERROR.log")).write_bytes(b"contradiction")
                else:
                    with (root / "megalinter.log").open("ab") as stream:
                        stream.write(b"\nSkipped linters: REPOSITORY_SEMGREP\n")
                result = classify_reports(root, _EXPECTED)
                self.assertEqual(result.analyzers[0]["status"], expected)
                self.assertIsNone(result.analyzers[0]["findings_count"])
                self.assertEqual(result.analyzers[1]["findings_count"], 3)
                self.assertEqual([item["analyzer_id"] for item in result.artifacts], [_TRIVY])

    def test_unsafe_evidence(self):
        """Reject unsafe fixed-path evidence rather than following it."""
        for kind in ("symlink", "hardlink", "fifo"):
            with self.subTest(kind=kind):
                root = self.root / kind / REPORT_NAME
                root.parent.mkdir()
                _copy_reports("empty", root)
                target = root / "sarif" / (_SEMGREP + ".sarif")
                other = root.parent / "other"
                target.rename(other)
                if kind == "symlink":
                    target.symlink_to(other)
                elif kind == "hardlink":
                    os.link(other, target)
                else:
                    os.mkfifo(target)
                with self.assertRaises(CoverageEvidenceError):
                    classify_reports(root, _EXPECTED)

    def test_unsupported_identity(self):
        """Refuse unsupported tool or analyzer identity."""
        root = self.root / REPORT_NAME
        _copy_reports("empty", root)
        with self.assertRaises(CoverageEvidenceError):
            classify_reports(root, ["UNOBSERVED"])
        main = root / "megalinter.log"
        main.write_bytes(main.read_bytes().replace(b"v10.2.0", b"v99.0.0"))
        with self.assertRaises(CoverageEvidenceError):
            classify_reports(root, _EXPECTED)


class CoverageWireTests(unittest.TestCase):
    """Check integration with the actual raw scanner wire boundary."""

    def _run(self, control, exit_code, cleanup_failure=False):
        """Run the existing fake Docker boundary with original report copies."""
        fixture = test_megalinter_scanner.ScannerAdapterTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.request["parameters"]["expected_analyzers"] = _EXPECTED.copy()
        fixture.exit_code = exit_code
        fixture.cleanup_failure = cleanup_failure
        fixture.produce_reports = False

        def command(args, deadline):
            """Copy original reports at the simulated container start."""
            if args[:2] == ("container", "start"):
                _copy_reports(control, fixture.output / REPORT_NAME)
            return fixture.command(args, deadline)

        fixture.runtime.command.side_effect = command
        raw = json.dumps(fixture.request).encode()
        # The Docker process is synthetic; local ownership is exercised separately.
        with patch("noctis_lorica.adapters.megalinter_scanner.verify_local_execution_identity"):
            response, status = execute_request(raw, {}, runtime_factory=fixture.factory)
        return parse_observation_response(response, request=raw), status

    def test_wire_outcomes(self):
        """Keep execution status independent of finding and analyzer coverage."""
        for control, exit_code, outcome, execution in (
                ("findings", 0, "success", "completed"),
                ("empty-failure", 0, "partial", "completed"),
                ("findings", 1, "partial", "failed")):
            with self.subTest(control=control, exit_code=exit_code):
                result, status = self._run(control, exit_code)
                self.assertEqual(result["outcome"], outcome)
                self.assertEqual(status, 0 if outcome == "success" else 1)
                self.assertEqual(result["result"]["execution"], execution)
                self.assertEqual(result["result"]["tool"]["version"], "v10.2.0")

    def test_uncertain_cleanup(self):
        """Do not interpret even valid reports after uncertain cleanup."""
        with patch("noctis_lorica.adapters.megalinter_scanner.classify_reports") as classify:
            result, status = self._run("findings", 0, cleanup_failure=True)
        classify.assert_not_called()
        self.assertEqual(status, 1)
        self.assertEqual(result["outcome"], "failure")
        self.assertIsNone(result["result"])
