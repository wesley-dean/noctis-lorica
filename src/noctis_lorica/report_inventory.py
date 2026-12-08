"""Inventory and independently verify protected report trees under ADR-115.

The caller owns exact provenance, source/stage correspondence, stable
protected storage, current authority and applicable coordination. These
read-only operations do not publish a generation or authorize delivery.
"""

import hashlib
import os
import stat
from collections.abc import Callable

from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import (
    _digest, _path, parse_observation_request, parse_observation_response,
)
from noctis_lorica.record_publication import _directory_identity, _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.report_staging import (
    CHUNK_BYTES, MAX_DEPTH, REPORT_NAME, STAGING_PREFIX, StagedReport, _walk,
)
from noctis_lorica.scan_manifest import (
    MAX_INVENTORY_ENTRIES, MAX_SAFE_INTEGER, GenerationIdentity, ScanManifest,
    _uuid, build_manifest, parse_manifest,
)
from noctis_lorica.storage_preflight import (
    StorageIdentity, _DIRECTORY_FLAGS, _READ_FLAGS, _root_path,
)


class InventoryError(ApplicationError):
    """Indicate unavailable, unsafe or inconsistent manifest evidence."""


def _parts(identity, generation, staging_id):
    """Derive only the selected private stage or immutable generation path."""
    if (type(identity) is not StorageIdentity or type(generation) is not GenerationIdentity
            or generation.deployment_id != identity.deployment_id):
        raise InventoryError("invalid report inventory scope")
    name = generation.generation_id
    if staging_id is not None:
        selected = _uuid(staging_id)
        if selected in (generation.project_id, generation.run_id, generation.generation_id):
            raise InventoryError("invalid staging identity")
        name = STAGING_PREFIX + selected
    return "reports", generation.project_id, generation.run_id, name, REPORT_NAME


def _file(parent, name, original):
    """Hash exactly the observed regular-file bytes with bounded memory."""
    if not 0 <= original.st_size <= MAX_SAFE_INTEGER:
        raise InventoryError("unsupported report file size")
    stamp = _stamp(original)
    digest = hashlib.sha256()
    fd = os.open(name, _READ_FLAGS, dir_fd=parent)
    try:
        if _stamp(os.fstat(fd)) != stamp:
            raise InventoryError("report file changed")
        remaining = original.st_size
        while remaining:
            block = os.read(fd, min(CHUNK_BYTES, remaining))
            if not block:
                raise InventoryError("report file shortened")
            digest.update(block)
            remaining -= len(block)
        if os.read(fd, 1) or _stamp(os.fstat(fd)) != stamp:
            raise InventoryError("report file changed")
    finally:
        os.close(fd)
    return digest.hexdigest()


def _inventory(directory, device, prefix, depth, rows, stamps):
    """Observe all original paths, rejecting unsafe or changed entries."""
    if depth > MAX_DEPTH:
        raise InventoryError("report depth exceeded")
    _directory_identity(directory, device)
    before = _stamp(os.fstat(directory))
    with os.scandir(directory) as entries:
        for entry in entries:
            name = entry.name
            path = _path(prefix + "/" + name if prefix else name, absolute=False)
            if path in stamps or len(rows) >= MAX_INVENTORY_ENTRIES:
                raise InventoryError("duplicate or excessive report entries")
            info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            stamp = _stamp(info)
            if info.st_dev != device or info.st_mode & 0o002:
                raise InventoryError("unsafe report object")
            stamps[path] = stamp
            if stat.S_ISDIR(info.st_mode):
                rows.append({"path": path, "kind": "directory", "size": None, "sha256": None})
                child = os.open(name, _DIRECTORY_FLAGS, dir_fd=directory)
                try:
                    if _stamp(os.fstat(child)) != stamp:
                        raise InventoryError("report directory changed")
                    _inventory(child, device, path, depth + 1, rows, stamps)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                rows.append({"path": path, "kind": "file", "size": info.st_size,
                             "sha256": _file(directory, name, info)})
            else:
                raise InventoryError("unsafe report object")
            if _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False)) != stamp:
                raise InventoryError("report entry changed")
    if _stamp(os.fstat(directory)) != before:
        raise InventoryError("report directory changed")


def _observe(identity, parts, quiescent):
    """Hash the exact tree and independently reobserve its complete metadata.

    The second pass reopens protected storage and the selected report
    root. Metadata cannot prove quiescence or defeat a hostile writer.
    """
    if not callable(quiescent) or quiescent() is not True:
        raise InventoryError("report quiescence unverified")
    rows, stamps = [], {}
    with _parent(identity, parts) as parent:
        parent_stamp = _stamp(os.fstat(parent))
        fd = os.open(REPORT_NAME, _DIRECTORY_FLAGS, dir_fd=parent)
        try:
            root_stamp = _stamp(os.fstat(fd))
            _inventory(fd, identity.device, "", 0, rows, stamps)
            if _stamp(os.fstat(fd)) != root_stamp:
                raise InventoryError("report root changed")
            with _parent(identity, parts) as current:
                if _stamp(os.fstat(current)) != parent_stamp:
                    raise InventoryError("report parent changed")
                observed = os.open(REPORT_NAME, _DIRECTORY_FLAGS, dir_fd=current)
                try:
                    second = {}
                    if _stamp(os.fstat(observed)) != root_stamp:
                        raise InventoryError("report root changed")
                    _walk(observed, None, device=identity.device, prefix="", depth=0, observed=second)
                    if (second != stamps or _stamp(os.fstat(observed)) != root_stamp
                            or _stamp(os.stat(REPORT_NAME, dir_fd=current, follow_symlinks=False)) != root_stamp):
                        raise InventoryError("report tree changed")
                finally:
                    os.close(observed)
                if _stamp(os.fstat(current)) != parent_stamp:
                    raise InventoryError("report parent changed")
            if _stamp(os.fstat(parent)) != parent_stamp or quiescent() is not True:
                raise InventoryError("report stability unverified")
        finally:
            os.close(fd)
    return sorted(rows, key=lambda row: row["path"])


def build_staged_manifest(identity: StorageIdentity, staged: StagedReport, *,
                          provenance: dict, request: bytes, response: bytes | None,
                          quiescent: Callable[[], bool],
                          intelligence: dict | None = None,
                          known_credentials: tuple[str, ...] = ()) -> ScanManifest:
    """Construct canonical manifest bytes from correlated evidence and actual inventory.

    Trusted composition independently establishes actual source, plugin,
    tool/image, configuration, scope, timestamps and staged correspondence
    to the exact original request/output. The response must have already
    passed process/outcome and trust-boundary checks; protocol validation
    alone does not prove its truth. A failure/null response or independently
    established invocation failure without a trustworthy response records
    unknown execution and coverage, never inferred successful absence.
    None is not a fallback for rejected response bytes.
    Return the sibling manifest bytes for later exclusive publication.

    :param identity: Independently observed storage identity.
    :param staged: Exact private staging handle, not published evidence.
    :param provenance: Exact source, plugin, tool, configuration, scope,
        started_at and finished_at metadata from trusted composition.
    :param request: Original validated scanner request bytes.
    :param response: Correlated validated scanner response bytes, or None
        only for an independently established invocation failure.
    :param quiescent: Independent current tree quiescence/ownership guard.
    :param intelligence: Optional per-analyzer dictionary of independently
        observed analyzer_version, rule_version and database_version.
    :param known_credentials: Explicit known values for disclosure checks.
    :returns: Validated immutable canonical manifest.
    :raises InventoryError: Missing, conflicting, unsafe or changed evidence.
    """
    try:
        provenance_fields = {
            "source", "plugin", "tool", "configuration", "scope", "started_at", "finished_at",
        }
        if type(staged) is not StagedReport or type(provenance) is not dict:
            raise InventoryError("invalid manifest inputs")
        if set(provenance) == provenance_fields:
            version = 1
        elif set(provenance) == provenance_fields | {"execution_identity"}:
            version = 2
        else:
            raise InventoryError("invalid manifest inputs")
        generation = staged.generation
        parts = _parts(identity, generation, _uuid(staged.staging_id))
        if staged.directory != _root_path(identity.root).joinpath(*parts[:-1]):
            raise InventoryError("staging path mismatch")
        req = parse_observation_request(request)
        res = None if response is None else parse_observation_response(response, request=request)
        params = req["parameters"]
        expected = provenance["scope"]["expected_analyzers"]
        if (req["operation"] != "scan" or req["instance_id"] != generation.scanner_instance_id
                or params["project_id"] != generation.project_id
                or params["generation_id"] != generation.generation_id
                or params["revision"] != provenance["source"]["revision"]
                or params["configuration_digest"] != provenance["configuration"]["sha256"]
                or params["expected_analyzers"] != expected):
            raise InventoryError("scanner provenance mismatch")
        versions = {} if intelligence is None else intelligence
        version_fields = {"analyzer_version", "rule_version", "database_version"}
        if version == 2:
            version_fields.add("intelligence_sha256")
        if (type(versions) is not dict or not set(versions) <= set(expected)
                or any(type(value) is not dict or not set(value) <= version_fields
                       for value in versions.values())):
            raise InventoryError("invalid intelligence metadata")
        policy = req["configuration"].get("policy", {})
        if "prepared_intelligence" in policy:
            from noctis_lorica.intelligence_selection import parse_intelligence_selection
            from noctis_lorica.intelligence_provenance import selected_pins
            pins = selected_pins(parse_intelligence_selection(policy["prepared_intelligence"]))
            if (version != 2 or set(pins) != set(expected) or set(versions) != set(expected)
                    or any(versions[name].get("intelligence_sha256") != pins[name] for name in expected)):
                raise InventoryError("prepared intelligence manifest pins differ from exact request")
        result = None if res is None else res["result"]
        outcome = "failure" if res is None else res["outcome"]
        artifacts = []
        if result is None:
            execution = "unknown"
            coverage = {name: {"analyzer_id": name, "status": "unknown",
                               "reason": "missing_evidence", "findings_count": None,
                               "sarif_supported": None} for name in expected}
        else:
            if result["tool"] != provenance["tool"]:
                raise InventoryError("scanner tool provenance mismatch")
            execution = result["execution"]
            coverage = {row["analyzer_id"]: row for row in result["analyzers"]}
            prefix = REPORT_NAME + "/"
            for item in result["artifacts"]:
                if not item["path"].startswith(prefix):
                    raise InventoryError("artifact outside original report root")
                artifacts.append(dict(item, path=_path(item["path"][len(prefix):], absolute=False)))
        analyzers = [dict(coverage[name], **{field: versions.get(name, {}).get(field)
                                            for field in version_fields}) for name in expected]
        value = dict(provenance, schema_version=version, deployment_id=generation.deployment_id,
                     run_id=generation.run_id, project_id=generation.project_id,
                     scanner_instance_id=generation.scanner_instance_id,
                     generation_id=generation.generation_id, execution=execution,
                     outcome=outcome, analyzers=analyzers,
                     artifacts=sorted(artifacts, key=lambda item: item["path"]),
                     inventory=_observe(identity, parts, quiescent))
        return build_manifest(value, known_credentials=known_credentials)
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        raise InventoryError("manifest construction rejected or incomplete") from None


def verify_report_inventory(identity: StorageIdentity, generation: GenerationIdentity, *,
                            document: bytes, expected_sha256: str,
                            quiescent: Callable[[], bool], staging_id: str | None = None,
                            known_credentials: tuple[str, ...] = ()) -> ScanManifest:
    """Independently verify exact manifest bytes and the entire selected tree.

    Require independently obtained expected digest and scope. Staging ID
    selects the exact private stage; None selects the immutable generation
    path, not a latest alias. Verify all files, directories and references,
    not just consumer candidates. Neither this return nor a checksum proves
    trusted origin, atomic publication, current authority or future integrity.

    :param identity: Independently observed storage identity.
    :param generation: Exact independently selected generation.
    :param document: Exact externally supplied manifest bytes.
    :param expected_sha256: Independently recorded canonical byte digest.
    :param quiescent: Independent current protection and quiescence guard.
    :param staging_id: Explicit private stage ID, or None for generation path.
    :param known_credentials: Explicit known disclosure values.
    :returns: Validated manifest after successful observed inventory comparison.
    :raises InventoryError: Any invalid, missing, unsafe or differing evidence.
    """
    try:
        parts = _parts(identity, generation, staging_id)
        _digest(expected_sha256)
        manifest = parse_manifest(document, known_credentials=known_credentials)
        if (manifest.record != document or manifest.sha256 != expected_sha256
                or manifest.identity != generation):
            raise InventoryError("manifest identity or byte digest mismatch")
        if _observe(identity, parts, quiescent) != manifest.document()["inventory"]:
            raise InventoryError("report inventory mismatch")
        return manifest
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        raise InventoryError("manifest inventory verification rejected or incomplete") from None
