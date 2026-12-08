"""Validate subordinate version-two scan checkpoint evidence under ADR-121.

The pure contract does not prove publication, actual coverage or authority.
The coordinated store independently observes the exact generation before
committing terminal evidence. No analyzer creates an execution reservation.
"""

from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _digest, _path, _text
from noctis_lorica.scan_manifest import MAX_ANALYZERS, ScanManifest, _coverage


class ScanEvidenceError(ApplicationError):
    """Indicate inconsistent or unavailable scan outcome evidence."""


def unknown_analyzers(expected: list[str]) -> list[dict]:
    """Represent absence of trustworthy analyzer evidence without zero counts.

    :param expected: Independently selected ordered analyzer identities.
    :returns: Fresh unknown coverage records without artifact references.
    """
    return [{"analyzer_id": analyzer, "status": "unknown", "reason": "missing_evidence",
             "findings_count": None, "sarif_supported": None, "analyzer_version": None,
             "rule_version": None, "database_version": None, "artifact": None}
            for analyzer in expected]


def unresolved_evidence(expected_analyzers: list[str], *,
                        prepared_manifest_sha256: str | None = None) -> dict:
    """Construct a fresh unresolved intent or preparation projection.

    :param expected_analyzers: Independently selected ordered analyzer inventory.
    :param prepared_manifest_sha256: Independently constructed manifest digest.
    :returns: Unresolved evidence; no claimed execution or publication.
    """
    return {"expected_analyzers": list(expected_analyzers),
            "prepared_manifest_sha256": prepared_manifest_sha256,
            "publication": "unresolved", "execution": None, "outcome": None,
            "analyzers": []}


def published_evidence(manifest: ScanManifest) -> dict:
    """Project normalized analyzer outcomes from a verified original manifest.

    Keep only individual references for independently complete analyzers.
    References are original report-relative paths and exact file hashes,
    not parser qualification or consumption authorization. Caller verifies
    actual complete inventory and exact sibling manifest before use.

    :param manifest: Independently verified canonical selected manifest.
    :returns: Published evidence for the exact attempt.
    """
    document = manifest.document()
    inventory = {row["path"]: row for row in document["inventory"]}
    individual = {row["analyzer_id"]: row["path"] for row in document["artifacts"]
                  if row["role"] == "individual_sarif"}
    rows = []
    for row in document["analyzers"]:
        artifact = None
        if row["status"] == "complete" and row["sarif_supported"] is True:
            path = individual[row["analyzer_id"]]
            artifact = {"path": path, "sha256": inventory[path]["sha256"]}
        retained = {key: row[key] for key in (
            "analyzer_id", "status", "reason", "findings_count", "sarif_supported",
            "analyzer_version", "rule_version", "database_version",
        )}
        rows.append(dict(retained, artifact=artifact))
    return {"expected_analyzers": document["scope"]["expected_analyzers"],
            "prepared_manifest_sha256": manifest.sha256, "publication": "published",
            "execution": document["execution"], "outcome": document["outcome"],
            "analyzers": rows}


def no_effect_evidence(intent: dict) -> dict:
    """Retain unknown coverage after independently established no publication.

    :param intent: Original validated unresolved attempt evidence.
    :returns: Definite failed outcome without published artifact references.
    """
    return dict(intent, publication="no_effect", execution="unknown", outcome="failure",
                analyzers=unknown_analyzers(intent["expected_analyzers"]))


def validate_scan_evidence(event: dict) -> None:
    """Validate closed scan evidence and its relationship to checkpoint state.

    :param event: Complete version-two scan checkpoint event.
    :raises ScanEvidenceError: Invalid coverage, digest, state or references.
    """
    state, value = event["state"], event["scan_evidence"]
    if state in ("pending", "skipped"):
        if value is not None:
            raise ScanEvidenceError("unattempted scan cannot claim evidence")
        return
    fields = {"expected_analyzers", "prepared_manifest_sha256", "publication",
              "execution", "outcome", "analyzers"}
    if type(value) is not dict or value.keys() != fields:
        raise ScanEvidenceError("invalid scan evidence fields")
    expected = value["expected_analyzers"]
    if (type(expected) is not list or not 1 <= len(expected) <= MAX_ANALYZERS
            or len({_text(item) for item in expected}) != len(expected)):
        raise ScanEvidenceError("invalid expected analyzer inventory")
    prepared = value["prepared_manifest_sha256"]
    if prepared is not None:
        _digest(prepared)
    actual = event["generation"]["manifest_sha256"]
    if state in ("running", "indeterminate"):
        if value != unresolved_evidence(expected, prepared_manifest_sha256=prepared) or actual is not None:
            raise ScanEvidenceError("unresolved scan cannot claim publication or coverage")
        if event["reason"] == "started" and prepared is not None:
            raise ScanEvidenceError("new attempt cannot claim prepared evidence")
        return
    if value["publication"] == "no_effect":
        if state != "failed" or actual is not None or value != no_effect_evidence(value):
            raise ScanEvidenceError("invalid no-effect scan outcome")
        return
    if (value["publication"] != "published" or prepared is None or actual != prepared
            or (state == "success") != (value["outcome"] == "success")):
        raise ScanEvidenceError("invalid published scan outcome")
    rows = value["analyzers"]
    if type(rows) is not list or len(rows) != len(expected):
        raise ScanEvidenceError("incomplete analyzer evidence")
    coverage, paths = [], set()
    for row in rows:
        if type(row) is not dict or "artifact" not in row:
            raise ScanEvidenceError("invalid analyzer evidence")
        artifact = row["artifact"]
        required = row.get("status") == "complete" and row.get("sarif_supported") is True
        if required:
            if type(artifact) is not dict or artifact.keys() != {"path", "sha256"}:
                raise ScanEvidenceError("complete individual artifact missing")
            path = _path(artifact["path"], absolute=False)
            _digest(artifact["sha256"])
            if path in paths:
                raise ScanEvidenceError("duplicate individual artifact")
            paths.add(path)
        elif artifact is not None:
            raise ScanEvidenceError("incomplete analyzer cannot claim individual artifact")
        coverage.append({key: item for key, item in row.items() if key != "artifact"})
    _coverage({"scope": {"include": [], "exclude": [], "expected_analyzers": expected},
               "outcome": value["outcome"], "execution": value["execution"], "analyzers": coverage})


def validate_scan_step(previous: dict, event: dict) -> None:
    """Preserve original analyzer scope and any previously anchored digest.

    :param previous: Prior validated event for the same attempt.
    :param event: Proposed next event.
    :raises ScanEvidenceError: Scope/digest substitution or invalid preparation.
    """
    old, new = previous["scan_evidence"], event["scan_evidence"]
    if old["expected_analyzers"] != new["expected_analyzers"]:
        raise ScanEvidenceError("scan analyzer inventory changed")
    before, after = old["prepared_manifest_sha256"], new["prepared_manifest_sha256"]
    if event["reason"] == "prepared":
        if before is not None or after is None:
            raise ScanEvidenceError("invalid or repeated scan preparation")
    elif before != after:
        raise ScanEvidenceError("prepared scan digest changed")
