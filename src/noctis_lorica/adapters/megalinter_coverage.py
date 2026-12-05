"""Classify bounded native MegaLinter observations under ADR-106.

Only the empirically observed image revision and analyzer versions are
interpreted. The caller must establish the raw execution and cleanup boundary
before reading reports. Scanner reports remain untrusted; this is neither
SARIF schema validation nor authorization to publish or consume an artifact.
"""

import json
import os
import re
import stat
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_protocol import _check_values, _reject_constant, _unique_object
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.storage_preflight import _DIRECTORY_FLAGS, _READ_FLAGS, _open_root

VERSION = "v10.2.0"
IMAGE_REVISION = "f2fe8c1cba37091848df3e524066c8c23ef353ed"
MAX_LOG_BYTES = 4 * 1024 * 1024
MAX_SARIF_BYTES = 16 * 1024 * 1024
_REPORT_ROOT = "megalinter-reports"
_ANALYZERS = {
    "REPOSITORY_SEMGREP": ("semgrep", "1.182.1", "Semgrep OSS"),
    "REPOSITORY_TRIVY": ("trivy", "0.76.1", "Trivy"),
}
_REASONS = {"complete": None, "partial": "incomplete",
            "failed": "execution_failed", "unknown": "missing_evidence"}
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class CoverageEvidenceError(ApplicationError):
    """Indicate unsafe evidence or unrepresentable required scanner metadata."""


@dataclass(frozen=True, slots=True, repr=False)
class Coverage:
    """Retain normalized declarations and candidate paths, not trusted artifacts."""

    version: str
    summary_completed: bool
    analyzers: tuple[dict, ...]
    artifacts: tuple[dict, ...]


@contextmanager
def _directory(parent: int, name: str, device: int):
    """Open an optional fixed-name directory without following links.

    :param parent: Open report root descriptor.
    :param name: Adapter-owned single-component directory name.
    :param device: Expected report root device.
    :yields: Open checked descriptor, or None if absent.
    :raises CoverageEvidenceError: Unsafe directory or detected change.
    :raises OSError: Directory access failed.
    """
    try:
        original = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        yield None
        return
    if not stat.S_ISDIR(original.st_mode) or original.st_dev != device:
        raise CoverageEvidenceError("unsafe report directory")
    descriptor = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
    try:
        if _stamp(os.fstat(descriptor)) != _stamp(original):
            raise CoverageEvidenceError("report directory changed")
        yield descriptor
        if (_stamp(os.fstat(descriptor)) != _stamp(original)
                or _stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) != _stamp(original)):
            raise CoverageEvidenceError("report directory changed")
    finally:
        os.close(descriptor)


def _read(parent: int | None, name: str, device: int, limit: int) -> bytes | None:
    """Read one bounded, fixed-name regular file or observe its absence.

    :param parent: Open directory descriptor, or None for an absent directory.
    :param name: Adapter-owned single-component filename.
    :param device: Expected report root device.
    :param limit: Maximum permitted file bytes.
    :returns: Original bytes, or None if absent.
    :raises CoverageEvidenceError: Unsafe, excessive or changing file.
    :raises OSError: File inspection or access failed.
    """
    if parent is None:
        return None
    try:
        original = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(original.st_mode) or original.st_nlink != 1
            or original.st_dev != device or not 0 <= original.st_size <= limit):
        raise CoverageEvidenceError("unsafe or excessive report file")
    descriptor = os.open(name, _READ_FLAGS, dir_fd=parent)
    with os.fdopen(descriptor, "rb") as stream:
        if _stamp(os.fstat(stream.fileno())) != _stamp(original):
            raise CoverageEvidenceError("report file changed")
        data = stream.read(limit + 1)
        if len(data) != original.st_size or _stamp(os.fstat(stream.fileno())) != _stamp(original):
            raise CoverageEvidenceError("report file changed")
    if _stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) != _stamp(original):
        raise CoverageEvidenceError("report file changed")
    return data


def _text(data: bytes | None) -> str | None:
    """Decode native log text and remove observed ANSI color sequences.

    :param data: Original bounded bytes or missing evidence.
    :returns: UTF-8 text for interpretation, or None if unavailable or invalid.
    """
    if data is None:
        return None
    try:
        return _ANSI.sub("", data.decode("utf-8"))
    except UnicodeError:
        return None


def _main_observation(main: str, analyzer: str) -> tuple[int, int] | None:
    """Correlate one project-mode summary to its exact native identity.

    The error and warning counts characterize an observed status signature;
    they are not used as the finding count. Missing or inconsistent lines
    cannot establish completion.

    :param main: Bounded decoded MegaLinter main log.
    :param analyzer: Independently expected supported native analyzer ID.
    :returns: Observed error and warning counts, or None if ambiguous.
    :raises CoverageEvidenceError: Conflicting declared analyzer version.
    """
    name, version, _ = _ANALYZERS[analyzer]
    versions = re.findall(r"^- Using \[" + name + r" v([^\]\n]+)\]", main, re.MULTILINE)
    if versions and versions != [version]:
        raise CoverageEvidenceError("unsupported or conflicting analyzer version")
    skipped = re.findall(r"^Skipped linters: (.*)$", main, re.MULTILINE)
    if any(analyzer in (part.strip() for part in line.split(",")) for line in skipped):
        return None
    if versions != [version] or main.splitlines().count("- MegaLinter key: [" + analyzer + "]") != 1:
        return None
    summaries = re.findall(
        r"^[^\w\n]*Linted \[REPOSITORY\] files with \[" + name + r"\]"
        r"( successfully|: Found [0-9]+ non blocking error\(s\) and [0-9]+ non blocking warning\(s\))"
        r" - \([0-9.]+s\)$", main, re.MULTILINE,
    )
    if len(summaries) != 1:
        return None
    if summaries[0] == " successfully":
        counts = (0, 0)
    else:
        numbers = re.findall(r"[0-9]+", summaries[0])
        if any(len(number) > 9 for number in numbers):
            return None
        counts = (int(numbers[0]), int(numbers[1]))
    rows = []
    for line in main.splitlines():
        if not line.startswith("|") or not line.endswith("|"):
            continue
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if (len(cells) == 9 and cells[1] == name
                and re.fullmatch(r"(?:\u2705|\u26a0\ufe0f) REPOSITORY", cells[0])):
            rows.append(cells)
    if (len(rows) != 1 or rows[0][2:5] != ["project", "n/a", ""]
            or rows[0][5] != str(counts[0]) or rows[0][7] != str(counts[1])):
        return None
    marker = "\u2705" if counts == (0, 0) else "\u26a0\ufe0f"
    if rows[0][0] != marker + " REPOSITORY":
        return None
    return counts


def _sarif_results(data: bytes, analyzer: str) -> list[dict] | None:
    """Check the observed individual SARIF envelope and native attribution.

    This is deliberately narrower than SARIF 2.1.0 schema validation. The
    result array supplies the count only after independent log corroboration.

    :param data: Bounded original SARIF bytes.
    :param analyzer: Expected native analyzer ID.
    :returns: Observed result array, or None for unsupported or invalid evidence.
    """
    _, version, driver_name = _ANALYZERS[analyzer]
    try:
        document = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                              parse_constant=_reject_constant)
        _check_values(document)
        if document["version"] != "2.1.0" or type(document["runs"]) is not list or len(document["runs"]) != 1:
            return None
        run = document["runs"][0]
        driver = run["tool"]["driver"]
        identity = run["properties"]["megalinter"]
        if (driver["name"] != driver_name + " (MegaLinter " + analyzer + ")"
                or driver["version"] != version or identity["linterKey"] != analyzer
                or identity["linterVersion"] != version):
            return None
        results = run["results"]
        if type(results) is not list or any(type(result) is not dict for result in results):
            return None
        if analyzer == "REPOSITORY_SEMGREP":
            invocations = run["invocations"]
            if (type(invocations) is not list or len(invocations) != 1
                    or invocations[0]["executionSuccessful"] is not True):
                return None
            notifications = invocations[0].get("toolExecutionNotifications", [])
            if (type(notifications) is not list or any(
                    type(item) is not dict or item.get("level") in ("error", "warning")
                    for item in notifications)):
                return None
        elif "invocations" in run:
            # The observed Trivy format omits invocations; do not invent semantics.
            return None
        return results
    except (ApplicationError, KeyError, TypeError, ValueError, IndexError, RecursionError, AttributeError):
        return None


def _native_log(text: str | None, analyzer: str, marker: str) -> bool:
    """Require the observed native log identity and workspace marker.

    :param text: Bounded decoded native log, or None.
    :param analyzer: Expected native analyzer ID.
    :param marker: Exact observed workspace status line.
    :returns: Whether both independent markers occur exactly once.
    """
    name, version, _ = _ANALYZERS[analyzer]
    if text is None:
        return False
    lines = text.splitlines()
    return (bool(lines) and lines[0] == "Results of " + name + " linter (version " + version + ")"
            and lines.count(marker) == 1
            and sum(line.endswith(" for workspace /tmp/lint") for line in lines) == 1)


def _semgrep_failure(main: str, warning: str | None, counts: tuple[int, int] | None) -> bool:
    """Recognize the corroborated missing-report failure and timeout signatures.

    :param main: Decoded MegaLinter main log.
    :param warning: Decoded native Semgrep WARNING log, or None.
    :param counts: Correlated main summary counts, or None.
    :returns: Whether an empirically observed failure signature is corroborated.
    """
    if counts != (1, 1) or not _native_log(
            warning, "REPOSITORY_SEMGREP", "\u274c [ERROR] for workspace /tmp/lint"):
        return False
    pattern = (r"^semgrep scan: unknown option --[A-Za-z0-9][A-Za-z0-9-]*$"
               r"|^\[semgrep\] Timed out after [1-9][0-9]* seconds and was killed "
               r"\(REPOSITORY_SEMGREP_TIMEOUT_SECONDS=[1-9][0-9]*\)\.")
    match = re.search(pattern, warning, re.MULTILINE)
    return match is not None and match.group(0) in main


def _trivy_findings(results: list[dict], warning: str | None, counts: tuple[int, int]) -> bool:
    """Recognize the observed nonblocking Trivy vulnerability finding signature.

    The SARIF result count is authoritative for this classification only
    after the observed warning count and CVE identifiers corroborate it.
    Do not generalize this signature to misconfiguration or other output.

    :param results: Attributed individual SARIF results.
    :param warning: Decoded native warning log, or None.
    :param counts: Correlated main log error and warning counts.
    :returns: Whether the observed positive-result signature is consistent.
    """
    if (not results or counts != (1, len(results)) or not _native_log(
            warning, "REPOSITORY_TRIVY", "\u274c [ERROR] for workspace /tmp/lint")):
        return False
    ids = [result.get("ruleId") for result in results]
    if any(type(item) is not str or re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", item) is None for item in ids):
        return False
    if any(result.get("level") != "warning" for result in results):
        return False
    logged = re.findall(r"^Vulnerability (CVE-[0-9]{4}-[0-9]{4,})$", warning, re.MULTILINE)
    totals = re.findall(r"^warning: ([0-9]+) warnings emitted$", warning, re.MULTILINE)
    return Counter(ids) == Counter(logged) and totals == [str(len(results))]


def _classify(main: str, analyzer: str, sarif: bytes | None,
              success: bytes | None, warning: bytes | None) -> tuple[str, int | None]:
    """Map one independently expected analyzer to its bounded coverage outcome.

    Missing or skipped evidence remains unknown; present but ambiguous or
    invalid evidence is partial. Only observed complete signatures receive
    a count. No policy exclusion or applicability decision is inferred.

    :param main: Decoded main log with checked image identity.
    :param analyzer: Expected native analyzer ID.
    :param sarif: Original individual report bytes, or None.
    :param success: Original native SUCCESS log bytes, or None.
    :param warning: Original native WARNING log bytes, or None.
    :returns: Coverage status and count, if complete.
    :raises CoverageEvidenceError: Unrepresentable version evidence.
    """
    counts = _main_observation(main, analyzer)
    success_text, warning_text = _text(success), _text(warning)
    if sarif is None:
        if (analyzer == "REPOSITORY_SEMGREP" and success is None
                and _semgrep_failure(main, warning_text, counts)):
            return "failed", None
        return "unknown", None
    results = _sarif_results(sarif, analyzer)
    generated = [line for line in main.splitlines()
                 if line.startswith("[SARIF Reporter] Generated " + analyzer + " report: ")
                 and line.endswith("/sarif/" + analyzer + ".sarif")]
    if counts is None or results is None or len(generated) != 1:
        return "partial", None
    if (counts == (0, 0) and not results and warning is None
            and _native_log(success_text, analyzer, "\u2705 [SUCCESS] for workspace /tmp/lint")):
        return "complete", 0
    if (analyzer == "REPOSITORY_TRIVY" and success is None
            and _trivy_findings(results, warning_text, counts)):
        return "complete", len(results)
    return "partial", None


def classify_reports(reports: Path, expected_analyzers: list[str]) -> Coverage:
    """Interpret selected original evidence without traversing arbitrary paths.

    Call only after confirmed exact-ID removal and unchanged configuration,
    under the caller's protected exclusive workspace and quiescence policy.
    Unknown analyzer support or unsupported image identity cannot be
    represented truthfully by the current nonfailure wire contract.
    Unsafe filesystem evidence fails the classification; malformed local
    analyzer contents do not erase independently corroborated streams.

    :param reports: Absolute original megalinter-reports root.
    :param expected_analyzers: Independently authorized native analyzer IDs.
    :returns: Version-bounded coverage and complete individual SARIF candidates.
    :raises CoverageEvidenceError: Unsafe evidence or unsupported identity.
    :raises OSError: Filesystem observation failed.
    """
    if (not reports.is_absolute() or reports.name != _REPORT_ROOT or not expected_analyzers
            or len(set(expected_analyzers)) != len(expected_analyzers)
            or any(analyzer not in _ANALYZERS for analyzer in expected_analyzers)):
        raise CoverageEvidenceError("unsupported expected analyzer inventory")
    analyzers, artifacts = [], []
    with _open_root(reports) as root:
        original = os.fstat(root)
        device = original.st_dev
        main = _text(_read(root, "megalinter.log", device, MAX_LOG_BYTES))
        if (main is None or re.findall(r"^ - Image Version: (.*)$", main, re.MULTILINE) != [VERSION]
                or re.findall(r"^ - Image Revision: (.*)$", main, re.MULTILINE) != [IMAGE_REVISION]):
            raise CoverageEvidenceError("unsupported or missing MegaLinter identity")
        summaries = re.findall(
            r"^[^\w\n]*Successfully linted all files(?: without errors|, but with ignored errors)$",
            main, re.MULTILINE,
        )
        with _directory(root, "sarif", device) as sarif_dir, _directory(root, "linters_logs", device) as logs:
            for analyzer in expected_analyzers:
                filename = analyzer + ".sarif"
                sarif = _read(sarif_dir, filename, device, MAX_SARIF_BYTES)
                success = _read(logs, analyzer + "-SUCCESS.log", device, MAX_LOG_BYTES)
                warning = _read(logs, analyzer + "-WARNING.log", device, MAX_LOG_BYTES)
                error = _read(logs, analyzer + "-ERROR.log", device, MAX_LOG_BYTES)
                if error is not None:
                    status, count = ("partial" if sarif is not None else "unknown"), None
                else:
                    status, count = _classify(main, analyzer, sarif, success, warning)
                analyzers.append({"analyzer_id": analyzer, "status": status,
                                  "reason": _REASONS[status], "findings_count": count,
                                  "sarif_supported": True})
                if status == "complete":
                    artifacts.append({"path": _REPORT_ROOT + "/sarif/" + filename,
                                      "role": "individual_sarif", "analyzer_id": analyzer})
        if _stamp(os.fstat(root)) != _stamp(original):
            raise CoverageEvidenceError("report root changed")
        with _open_root(reports) as current:
            if _stamp(os.fstat(current)) != _stamp(original):
                raise CoverageEvidenceError("report root changed")
    return Coverage(VERSION, len(summaries) == 1, tuple(analyzers), tuple(artifacts))
