"""Corroborate prepared intelligence from original intent to publication.

Historical checks compare immutable header and manifest pins without opening
current intelligence or requiring fresh authority. Active verification reads
protected raw evidence and independent stage records, then corroborates
native coverage using the original unmodified report tree. No evidence is
manufactured, and this module never authorizes delivery.
"""

import json
import os
import stat
from pathlib import Path

from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.adapters.megalinter_scanner import RAW_EVIDENCE_NAME, REPORT_NAME
from noctis_lorica.deployment_loader import _decode, _read_file
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.intelligence_selection import (
    NATIVE_VERSIONS, parse_intelligence_selection, verify_intelligence_selection,
)
from noctis_lorica.observation_protocol import parse_observation_request, parse_observation_response
from noctis_lorica.prepared_intelligence import verify_prepared_intelligence
from noctis_lorica.run_header import _canonical, _hash


class IntelligenceProvenanceError(ApplicationError):
    """Indicate missing or inconsistent prepared-intelligence provenance."""


def original_intelligence(header, instance_id):
    """Return exact canonical original selected profile, or None for legacy.

    :param header: Independently selected validated immutable run header.
    :param instance_id: Exact original scanner instance.
    :returns: Canonical selected profile bytes; no current I/O.
    """
    instance = next(row for row in header.document()["configuration"]["snapshot"]["deployment"]["instances"]
                    if row["id"] == instance_id and row["kind"] == "scanner")
    configuration = instance["configuration"]
    return (parse_intelligence_selection(configuration["prepared_intelligence"])
            if "prepared_intelligence" in configuration else None)


def selected_pins(profile):
    """Project every independently selected record digest, including failed work."""
    value = json.loads(profile)
    return {analyzer: row["sha256"] for analyzer, row in value["analyzers"].items()}


def verify_manifest_intelligence(header, manifest):
    """Require exact original prepared intelligence pins in a published manifest.

    Historical legacy formats remain readable. A selected digest is an
    intent association, not proof of successful use; native coverage and
    actual evidence remain separately verified during publication. Neither
    current freshness nor availability of old input trees is needed.

    :param header: Independently selected original or derived run header.
    :param manifest: Independently verified canonical manifest.
    :raises IntelligenceProvenanceError: Missing or substituted selected pins.
    """
    profile = original_intelligence(header, manifest.identity.scanner_instance_id)
    if profile is None:
        return
    document = manifest.document()
    if (document["schema_version"] != 2
            or {row["analyzer_id"]: row["intelligence_sha256"]
                for row in document["analyzers"]} != selected_pins(profile)):
        raise IntelligenceProvenanceError("manifest intelligence differs from original intent")


def _read_raw(path):
    """Read the exact protected child record, rejecting links and changes."""
    private_directory(path.parent)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600):
        raise IntelligenceProvenanceError("unsafe raw scanner evidence")
    resolved, raw = _read_file(path, protected=True)
    after = path.lstat()
    if (resolved != path or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
        raise IntelligenceProvenanceError("raw scanner evidence changed")
    value = _decode(raw)
    if _canonical(value) != raw:
        raise IntelligenceProvenanceError("noncanonical raw scanner evidence")
    return value


def verify_offline_execution(profile, request, response, *, output, clock, protected,
                             known_credentials=()):
    """Independently verify actual raw and native evidence for managed publication.

    Every published attempt retains the exact selected digest map, including
    failed/unknown coverage. Only a correlated response with complete
    independent stage corroboration and actual native report verification can
    establish structured coverage. Failed/null invocations do not infer
    measured analyzer versions. Missing or contradictory structured evidence
    fails closed, preserving the private attempt for reconciliation.

    :param profile: Canonical original independent selection.
    :param request: Actual exact encoded executable request.
    :param response: Validated correlated response or None after invocation failure.
    :param output: Exact managed private output root.
    :param clock: Trusted UTC clock.
    :param protected: Current independent quiescence and integrity guard.
    :param known_credentials: Explicit known disclosure values.
    :returns: Exact selected pins and independently observed native versions.
    :raises IntelligenceProvenanceError: Unverified structured evidence.
    """
    try:
        if protected() is not True:
            raise IntelligenceProvenanceError("raw scanner evidence protection unavailable")
        req = parse_observation_request(request)
        config, params = req["configuration"], req["parameters"]
        if (parse_intelligence_selection(config["policy"]["prepared_intelligence"]) != profile
                or params["output_root"] != str(output)):
            raise IntelligenceProvenanceError("raw scanner request differs from original selection")
        from noctis_lorica.offline_scan_handoff import OfflineScanHandoff
        handoff = OfflineScanHandoff(request, clock=clock)
        pins = selected_pins(profile)
        verify_admitted_intelligence(profile, expected_analyzers=params["expected_analyzers"],
            local_image_id=config["local_image_id"],
            excluded_roots=(config["storage_root"], config["workspace_root"],
                config["policy"]["config_path"], *config["runtime"].values(),
                *config["excluded_roots"]), clock=clock, protected=protected,
            known_credentials=known_credentials)
        result = None if response is None else parse_observation_response(response, request=request)["result"]
        metadata = {name: {"intelligence_sha256": pin} for name, pin in pins.items()}
        path = Path(output) / RAW_EVIDENCE_NAME
        try:
            raw = _read_raw(path)
        except FileNotFoundError:
            if result is not None:
                raise IntelligenceProvenanceError("structured result lacks raw evidence") from None
            if protected() is not True or not handoff.current():
                raise IntelligenceProvenanceError("failed attempt protection unavailable")
            return metadata
        guard_nonsecret_json(raw, known_credentials=known_credentials)
        fields = {"schema_version", "request_id", "instance_id", "identity", "repository_digest",
                  "local_image_id", "declared_version", "execution_identity", "report_path",
                  "process", "offline_intelligence"}
        if (type(raw) is not dict or set(raw) != fields
                or type(raw["schema_version"]) is not int or raw["schema_version"] != 2
                or raw["request_id"] != req["request_id"] or raw["instance_id"] != req["instance_id"]
                or _canonical(raw["identity"]) != _canonical({key: params[key] for key in
                    ("project_id", "generation_id", "revision", "configuration_digest")})
                or any(raw[key] != config[key] for key in
                       ("repository_digest", "local_image_id", "declared_version"))
                or _canonical(raw["execution_identity"]) != _canonical(config["policy"]["execution_identity"])
                or raw["report_path"] != REPORT_NAME):
            raise IntelligenceProvenanceError("raw scanner identity differs")
        observed = raw["offline_intelligence"]
        if (type(observed) is not dict or set(observed) != {"selected_sha256", "request_sha256",
                "prepare", "mounts_sha256", "mounts", "launch", "quiescent", "final"}
                or observed["selected_sha256"] != pins or observed["request_sha256"] != _hash(request)):
            raise IntelligenceProvenanceError("raw scanner selection differs")
        if result is not None:
            process = raw["process"]
            if (type(process) is not dict or set(process) != {"stage", "exit_code", "timed_out",
                    "cleanup", "container_name", "container_id", "report_state", "configuration_unchanged"}
                    or process["stage"] != "exited" or process["cleanup"] != "confirmed"
                    or process["timed_out"] is not False or process["configuration_unchanged"] is not True
                    or process["report_state"] != "present"
                    or process["container_name"] != "noctis-scan-" + params["generation_id"]
                    or type(process["exit_code"]) is not int or not 0 <= process["exit_code"] <= 255):
                raise IntelligenceProvenanceError("structured result lacks completed raw process evidence")
            mounts = {"/tmp/lint": False, "/etc/noctis/central.yml": False, "/tmp/noctis-reports": True}
            if "REPOSITORY_SEMGREP" in pins:
                mounts["/etc/noctis/semgrep-rules"] = False
            if "REPOSITORY_TRIVY" in pins:
                mounts["/tmp/noctis-trivy-cache"] = True
            expected_mounts = {"snapshot_sha256": pins,
                "mounts": [{"destination": key, "writable": mounts[key]} for key in sorted(mounts)]}
            if (_canonical(observed["mounts"]) != _canonical(expected_mounts)
                    or _canonical(observed["final"]) != _canonical(
                        {"snapshot_sha256": pins, "originals_unchanged": True})):
                raise IntelligenceProvenanceError("actual prepared intelligence observation differs")
            handoff.corroborate("offline_prepare", observed["prepare"])
            for claim, key in (("offline_launch", "launch"), ("offline_quiescent", "quiescent")):
                handoff.corroborate(claim, observed[key], container_id=process["container_id"],
                                    mounts_sha256=observed["mounts_sha256"])
            coverage = classify_reports(Path(output) / REPORT_NAME, params["expected_analyzers"])
            execution = ("completed" if process["exit_code"] == 0 and coverage.summary_completed
                         else "failed")
            expected = {key: params[key] for key in
                ("project_id", "generation_id", "revision", "output_root", "configuration_digest")}
            expected.update(tool={"name": "MegaLinter", "version": coverage.version,
                                  "image_digest": config["repository_digest"].removeprefix("sha256:")},
                            execution=execution, analyzers=list(coverage.analyzers),
                            artifacts=list(coverage.artifacts))
            if _canonical(result) != _canonical(expected):
                raise IntelligenceProvenanceError("native report coverage differs from scanner response")
            for row in coverage.analyzers:
                if row["status"] == "complete":
                    metadata[row["analyzer_id"]]["analyzer_version"] = NATIVE_VERSIONS[row["analyzer_id"]]
        if protected() is not True or not handoff.current() or _canonical(_read_raw(path)) != _canonical(raw):
            raise IntelligenceProvenanceError("raw scanner evidence protection changed")
        return metadata
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError, StopIteration):
        raise IntelligenceProvenanceError("prepared intelligence publication evidence rejected") from None

def verify_admitted_intelligence(profile, *, expected_analyzers, local_image_id,
                                 excluded_roots, clock, protected, known_credentials=()):
    """Corroborate the actual selected protected trees before managed admission.

    Reuse the bounded canonical tree verifier rather than introduce an
    unqualified cache. The external supervisor establishes current
    protection, actual local storage semantics and an independent deadline.
    The child repeats verification against the actual started attempt.

    :param profile: Exact canonical independently selected profile.
    :param expected_analyzers: Complete independently required analyzer IDs.
    :param local_image_id: Exact selected local image identity.
    :param excluded_roots: Independently protected disjoint runtime paths.
    :param clock: Trusted UTC clock.
    :param protected: Current independent admission/protection guard.
    :param known_credentials: Explicit known disclosure values.
    :raises ApplicationError: Missing, stale, incompatible or changed inputs.
    """
    if protected() is not True:
        raise IntelligenceProvenanceError("prepared intelligence admission denied")
    records = verify_intelligence_selection(
        profile, expected_analyzers=expected_analyzers, local_image_id=local_image_id,
        excluded_roots=excluded_roots, now=clock(), known_credentials=known_credentials)
    value = json.loads(profile)
    for analyzer, record in zip(expected_analyzers, records, strict=True):
        row = value["analyzers"][analyzer]
        verify_prepared_intelligence(record.record, expected_sha256=row["sha256"],
            expected=row["expected"], root=row["root"], excluded_roots=tuple(excluded_roots),
            now=clock(), minimum_free_bytes=value["minimum_free_bytes"],
            protected=protected, known_credentials=known_credentials)
    verify_intelligence_selection(profile, expected_analyzers=expected_analyzers,
        local_image_id=local_image_id, excluded_roots=excluded_roots, now=clock(),
        known_credentials=known_credentials)
    if protected() is not True:
        raise IntelligenceProvenanceError("prepared intelligence admission protection changed")
