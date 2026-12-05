"""Select bounded original SARIF bytes for the DefectDojo candidate contract.

Selection is not delivery authorization, publication, or confirmation.
Only the exact selected analyzer is considered; other preserved reports
remain unchanged. ADR-116 establishes the independent evidence boundary.
"""

import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.adapters.megalinter_coverage import (
    MAX_SARIF_BYTES, VERSION, _directory, _read, _sarif_results, classify_reports,
)
from noctis_lorica.errors import ApplicationError
from noctis_lorica.record_publication import _parent
from noctis_lorica.registry_reader import _stamp
from noctis_lorica.report_inventory import _parts, verify_report_inventory
from noctis_lorica.report_staging import REPORT_NAME
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.storage_preflight import StorageIdentity, _DIRECTORY_FLAGS

_PARSERS = {
    "REPOSITORY_SEMGREP": ("1.182.1", "Semgrep OSS (MegaLinter REPOSITORY_SEMGREP) Scan (SARIF)"),
    "REPOSITORY_TRIVY": ("0.76.1", "Trivy (MegaLinter REPOSITORY_TRIVY) Scan (SARIF)"),
}


class SarifSelectionError(ApplicationError):
    """Indicate ineligible, unsupported or unverified original evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class SelectedSarif:
    """Retain exact original bytes and correlated immutable provenance.

    Direct construction is not verification. The caller must retain this
    result within trusted composition and independently authorize delivery.
    The bytes may contain sensitive scanner findings; do not log them.
    """

    generation: GenerationIdentity
    manifest_sha256: str
    analyzer_id: str
    path: str
    sha256: str
    source_algorithm: str
    source_oid: str
    parser_name: str
    findings_count: int
    data: bytes


def _nonempty(value):
    """Require nonempty string metadata without interpreting or using it as a path."""
    return type(value) is str and bool(value.strip())


def _positive_trivy(data, results):
    """Check the observed vulnerability result, rule and location relationships.

    This is a conservative candidate shape, not general SARIF schema
    validation or proof that every matching vulnerability will import.
    No URI is opened, rewritten or resolved.
    """
    try:
        run = json.loads(data.decode("utf-8"))["runs"][0]
        rules = run["tool"]["driver"]["rules"]
        if type(rules) is not list or any(type(rule) is not dict for rule in rules):
            return False
        for result in results:
            rule_id = result["ruleId"]
            index = result["ruleIndex"]
            if (type(rule_id) is not str or re.fullmatch(r"CVE-[0-9]{4}-[0-9]{4,}", rule_id) is None
                    or result["level"] != "warning" or type(index) is not int
                    or not 0 <= index < len(rules) or rules[index]["id"] != rule_id
                    or not _nonempty(result["message"]["text"])):
                return False
            locations = result["locations"]
            if type(locations) is not list or len(locations) != 1:
                return False
            physical = locations[0]["physicalLocation"]
            artifact, region = physical["artifactLocation"], physical["region"]
            if not _nonempty(artifact["uri"]) or not _nonempty(artifact["uriBaseId"]):
                return False
            for key in ("startLine", "endLine", "startColumn", "endColumn"):
                if type(region[key]) is not int or region[key] < 0:
                    return False
            if region["endLine"] < region["startLine"]:
                return False
        return True
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
        return False


def select_individual_sarif(identity: StorageIdentity, generation: GenerationIdentity, *,
                            document: bytes, expected_sha256: str, analyzer_id: str,
                            observed_version: str, authorized_published: Callable[[], bool],
                            quiescent: Callable[[], bool],
                            known_credentials: tuple[str, ...] = ()) -> SelectedSarif:
    """Select one eligible original report from the independently selected generation.

    The trusted caller independently establishes exact installed DefectDojo
    version, selected scanner implementation, source/configuration/image
    provenance, actual immutable publication, destination authority and
    protection/coordination for the entire read. The publication/authority
    guard is bound to this precise generation and stream by composition;
    a pathname or successful hash comparison is not itself publication.
    No private stage is accepted.

    :param identity: Independently observed protected storage identity.
    :param generation: Exact independently selected published generation.
    :param document: Exact safely retrieved canonical sibling manifest bytes.
    :param expected_sha256: Independently recorded manifest digest.
    :param analyzer_id: Exact independently selected native analyzer ID.
    :param observed_version: Independently established installed DD version.
    :param authorized_published: Independent current publication and read authority.
    :param quiescent: Independent protection and writer-quiescence guard.
    :param known_credentials: Explicit known metadata disclosure values.
    :returns: Original verified bytes with immutable identity and digest.
    :raises SarifSelectionError: Ineligible, contradictory or unavailable evidence.
    """
    try:
        if (type(analyzer_id) is not str or analyzer_id not in _PARSERS
                or type(observed_version) is not str or observed_version != "3.5.400"
                or not callable(authorized_published) or authorized_published() is not True
                or not callable(quiescent) or quiescent() is not True):
            raise SarifSelectionError("unsupported or unauthorized selection")
        manifest = verify_report_inventory(
            identity, generation, document=document, expected_sha256=expected_sha256,
            quiescent=quiescent, known_credentials=known_credentials)
        value = manifest.document()
        if (value["outcome"] not in ("success", "partial")
                or value["tool"]["name"] != "MegaLinter" or value["tool"]["version"] != VERSION):
            raise SarifSelectionError("unsupported scanner observation")
        row = next((item for item in value["analyzers"] if item["analyzer_id"] == analyzer_id), None)
        if (row is None or row["status"] != "complete" or row["sarif_supported"] is not True
                or row["analyzer_version"] not in (None, _PARSERS[analyzer_id][0])):
            raise SarifSelectionError("incomplete or unsupported analyzer")
        name = analyzer_id + ".sarif"
        path = "sarif/" + name
        references = [item for item in value["artifacts"]
                      if item["role"] == "individual_sarif" and item["analyzer_id"] == analyzer_id]
        if references != [{"path": path, "role": "individual_sarif", "analyzer_id": analyzer_id}]:
            raise SarifSelectionError("unsupported original artifact reference")
        entry = next(item for item in value["inventory"] if item["path"] == path)
        if entry["kind"] != "file" or not 1 <= entry["size"] <= MAX_SARIF_BYTES:
            raise SarifSelectionError("unsupported artifact size")
        parts = _parts(identity, generation, None)
        with _parent(identity, parts) as parent:
            parent_stamp = _stamp(os.fstat(parent))
            root = os.open(REPORT_NAME, _DIRECTORY_FLAGS, dir_fd=parent)
            try:
                original = _stamp(os.fstat(root))
                if original[0] != identity.device:
                    raise SarifSelectionError("report device changed")
                # Recorroborate this analyzer's actual native logs and SARIF.
                # The caller guarantees protected ancestry and quiescence.
                coverage = classify_reports(identity.root.joinpath(*parts), [analyzer_id])
                observed = coverage.analyzers[0]
                if (observed["status"] != "complete"
                        or observed["findings_count"] != row["findings_count"]):
                    raise SarifSelectionError("coverage evidence changed")
                with _directory(root, "sarif", identity.device) as sarif:
                    data = _read(sarif, name, identity.device, MAX_SARIF_BYTES)
                if (data is None or len(data) != entry["size"]
                        or hashlib.sha256(data).hexdigest() != entry["sha256"]):
                    raise SarifSelectionError("artifact bytes differ")
                if (_stamp(os.fstat(root)) != original
                        or _stamp(os.stat(REPORT_NAME, dir_fd=parent, follow_symlinks=False)) != original
                        or _stamp(os.fstat(parent)) != parent_stamp):
                    raise SarifSelectionError("report path changed")
            finally:
                os.close(root)
        results = _sarif_results(data, analyzer_id)
        if results is None or len(results) != row["findings_count"]:
            raise SarifSelectionError("unsupported SARIF observation")
        if results and (analyzer_id != "REPOSITORY_TRIVY" or not _positive_trivy(data, results)):
            raise SarifSelectionError("unsupported positive report shape")
        # Fresh full-tree verification also detects changes to corroborating
        # evidence between the first read and the selected-byte read.
        verify_report_inventory(identity, generation, document=document,
                                expected_sha256=expected_sha256, quiescent=quiescent,
                                known_credentials=known_credentials)
        if authorized_published() is not True or quiescent() is not True:
            raise SarifSelectionError("selection authority changed")
        revision = value["source"]["revision"]
        return SelectedSarif(generation, manifest.sha256, analyzer_id, path, entry["sha256"],
                             revision["algorithm"], revision["oid"], _PARSERS[analyzer_id][1],
                             len(results), data)
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError,
            AttributeError, StopIteration, IndexError):
        raise SarifSelectionError("individual SARIF selection rejected or incomplete") from None
