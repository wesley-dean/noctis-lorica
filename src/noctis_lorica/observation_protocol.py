"""Validate scanner and consumer payloads under ADR-045 without I/O.

These checks establish document consistency, not actual source identity,
coverage, artifact integrity, authorization, or confirmed remote effects.
"""

import re
import unicodedata
from uuid import UUID

from noctis_lorica.plugin_protocol import (
    ProtocolValidationError, parse_request, parse_response,
)

_OPERATIONS = ("scan", "consume_sarif", "consume_sarif_with_source")
_ID = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_IDENTITY = {"project_id", "generation_id", "revision"}
_STREAM = {"scanner_instance_id", "analyzer_id"}
_BINDINGS = {"project", "context", "stream"}
_COMPLETE = ("complete", "excluded", "inapplicable")
_REASONS = {"complete": None, "excluded": "policy_exclusion",
            "inapplicable": "not_applicable", "partial": "incomplete",
            "failed": "execution_failed", "unknown": "missing_evidence"}


def _object(value: object, keys: set[str]) -> dict[str, object]:
    """Require exact object members.

    :param value: Decoded JSON value.
    :param keys: Required and allowed members.
    :returns: Validated object.
    :raises ProtocolValidationError: Incorrect shape.
    """
    if not isinstance(value, dict) or value.keys() != keys:
        raise ProtocolValidationError("invalid observation fields")
    return value


def _text(value: object, limit: int = 1024) -> str:
    """Require bounded nonempty metadata without controls or edge whitespace.

    :param value: Decoded metadata string.
    :param limit: Maximum character count.
    :returns: Unmodified string.
    :raises ProtocolValidationError: Invalid string.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ProtocolValidationError("invalid observation metadata")
    return value


def _token(value: object) -> str:
    """Validate an application instance identifier.

    :param value: Decoded identifier.
    :returns: Exact bounded identifier.
    :raises ProtocolValidationError: Invalid token.
    """
    token = _text(value, 128)
    if re.fullmatch(_ID, token) is None:
        raise ProtocolValidationError("invalid observation identifier")
    return token


def _digest(value: object) -> None:
    """Validate a lower-case SHA-256 digest without verifying its contents.

    :param value: Decoded hexadecimal digest.
    :raises ProtocolValidationError: Invalid digest.
    """
    if re.fullmatch(r"[0-9a-f]{64}", _text(value, 64)) is None:
        raise ProtocolValidationError("invalid observation digest")


def _identity(value: dict) -> None:
    """Validate application UUIDs and exact Git commit representation.

    :param value: Object containing project, generation and revision fields.
    :raises ProtocolValidationError: Invalid identity or revision.
    """
    for key in ("project_id", "generation_id"):
        text = _text(value[key], 36)
        try:
            parsed = UUID(text)
        except ValueError:
            raise ProtocolValidationError("invalid observation UUID") from None
        if str(parsed) != text or not parsed.int:
            raise ProtocolValidationError("invalid observation UUID")
    revision = _object(value["revision"], {"algorithm", "oid"})
    algorithm = revision["algorithm"]
    if algorithm not in ("sha1", "sha256"):
        raise ProtocolValidationError("unsupported observation revision algorithm")
    length = 40 if algorithm == "sha1" else 64
    oid = _text(revision["oid"], length)
    if re.fullmatch(rf"[0-9a-f]{{{length}}}", oid) is None or not oid.strip("0"):
        raise ProtocolValidationError("invalid observation revision")


def _path(value: object, *, absolute: bool) -> str:
    """Validate lexical POSIX paths, without establishing actual containment.

    :param value: Decoded path.
    :param absolute: Require absolute rather than relative path form.
    :returns: Unmodified path string.
    :raises ProtocolValidationError: Unsafe lexical form.
    """
    path = _text(value, 4096)
    parts = path[1:].split("/") if absolute else path.split("/")
    if (path.startswith("/") != absolute or "\\" in path
            or any(part in ("", ".", "..") for part in parts)):
        raise ProtocolValidationError("invalid observation path")
    return path


def _bindings(value: object, *, complete: bool) -> dict:
    """Validate destination-native associations without remote lookup.

    :param value: Destination binding object.
    :param complete: Require all three native IDs when confirmed.
    :returns: Validated native bindings.
    :raises ProtocolValidationError: Invalid or inconsistent binding shape.
    """
    bindings = _object(value, _BINDINGS)
    for key in ("project", "context", "stream"):
        if complete or bindings[key] is not None:
            _text(bindings[key])
    if ((bindings["context"] is not None and bindings["project"] is None)
            or (bindings["stream"] is not None and bindings["context"] is None)):
        raise ProtocolValidationError("inconsistent destination bindings")
    return bindings


def parse_observation_request(document: bytes) -> dict[str, object]:
    """Validate a common request and its scanner or consumer parameters.

    :param document: Complete bounded common request bytes.
    :returns: Fresh decoded request with validated parameters.
    :raises ProtocolValidationError: Invalid envelope or capability parameters.
    """
    request = parse_request(document)
    operation = request["operation"]
    if operation not in _OPERATIONS:
        raise ProtocolValidationError("unsupported observation operation")
    if operation == "scan":
        params = _object(request["parameters"], _IDENTITY | {
            "source_workspace", "output_root", "configuration_digest", "expected_analyzers",
        })
        for key in ("source_workspace", "output_root"):
            _path(params[key], absolute=True)
        source, output = params["source_workspace"], params["output_root"]
        if source == output or source.startswith(output + "/") or output.startswith(source + "/"):
            raise ProtocolValidationError("overlapping scanner workspaces")
        _digest(params["configuration_digest"])
        expected = params["expected_analyzers"]
        if not isinstance(expected, list) or not expected:
            raise ProtocolValidationError("invalid expected analyzer coverage")
        tokens = [_text(item) for item in expected]
        if len(set(tokens)) != len(tokens):
            raise ProtocolValidationError("duplicate expected analyzer")
    else:
        params = _object(request["parameters"], _IDENTITY | _STREAM | {
            "artifact", "artifact_root", "bindings", "source_workspace",
        })
        _token(params["scanner_instance_id"])
        _text(params["analyzer_id"])
        _path(params["artifact_root"], absolute=True)
        artifact = _object(params["artifact"], {"path", "sha256", "role"})
        if artifact["role"] != "individual_sarif":
            raise ProtocolValidationError("unsupported consumer artifact")
        _path(artifact["path"], absolute=False)
        _digest(artifact["sha256"])
        _bindings(params["bindings"], complete=False)
        if operation == "consume_sarif_with_source":
            _path(params["source_workspace"], absolute=True)
        elif params["source_workspace"] is not None:
            raise ProtocolValidationError("unexpected consumer source workspace")
    _identity(params)
    return request


def _scan_result(result: object, params: dict, outcome: str) -> None:
    """Check scanner coverage, evidence references and execution consistency.

    :param result: Decoded scanner result object.
    :param params: Validated scanner request parameters.
    :param outcome: Validated common outcome.
    :raises ProtocolValidationError: Inconsistent observation or coverage.
    """
    result = _object(result, _IDENTITY | {"output_root", "configuration_digest",
                      "tool", "execution", "analyzers", "artifacts"})
    if any(result[key] != params[key] for key in _IDENTITY | {"output_root", "configuration_digest"}):
        raise ProtocolValidationError("inconsistent scanner identity")
    tool = _object(result["tool"], {"name", "version", "image_digest"})
    _text(tool["name"])
    _text(tool["version"])
    if tool["image_digest"] is not None:
        _digest(tool["image_digest"])
    if result["execution"] not in ("completed", "failed"):
        raise ProtocolValidationError("invalid scanner execution status")
    if not isinstance(result["analyzers"], list) or not isinstance(result["artifacts"], list):
        raise ProtocolValidationError("invalid scanner evidence arrays")
    analyzers = {}
    for item in result["analyzers"]:
        record = _object(item, {"analyzer_id", "status", "reason", "findings_count", "sarif_supported"})
        analyzer = _text(record["analyzer_id"])
        status, count = record["status"], record["findings_count"]
        if (not isinstance(status, str) or status not in _REASONS
                or record["reason"] != _REASONS[status]
                or type(record["sarif_supported"]) is not bool or analyzer in analyzers):
            raise ProtocolValidationError("invalid analyzer coverage record")
        if status == "complete":
            if type(count) is not int or count < 0:
                raise ProtocolValidationError("invalid complete finding count")
        elif count is not None:
            raise ProtocolValidationError("incomplete finding count must be unknown")
        analyzers[analyzer] = record
    if analyzers.keys() != set(params["expected_analyzers"]):
        raise ProtocolValidationError("missing or unexpected analyzer coverage")
    paths, individual = set(), set()
    for item in result["artifacts"]:
        artifact = _object(item, {"path", "role", "analyzer_id"})
        path = _path(artifact["path"], absolute=False)
        role, analyzer = artifact["role"], artifact["analyzer_id"]
        if path in paths or role not in ("individual_sarif", "aggregate_sarif", "auxiliary", "diagnostic"):
            raise ProtocolValidationError("invalid scanner artifact reference")
        paths.add(path)
        if analyzer is not None and _text(analyzer) not in analyzers:
            raise ProtocolValidationError("unknown artifact analyzer")
        if role == "individual_sarif":
            if analyzer is None or analyzer in individual or not analyzers[analyzer]["sarif_supported"]:
                raise ProtocolValidationError("invalid individual SARIF reference")
            individual.add(analyzer)
        elif role == "aggregate_sarif" and analyzer is not None:
            raise ProtocolValidationError("invalid aggregate SARIF reference")
    for analyzer, record in analyzers.items():
        if record["status"] == "complete" and record["sarif_supported"] and analyzer not in individual:
            raise ProtocolValidationError("missing complete analyzer SARIF reference")
    complete = result["execution"] == "completed" and all(
        record["status"] in _COMPLETE for record in analyzers.values()
    )
    if complete != (outcome == "success"):
        raise ProtocolValidationError("inconsistent scanner outcome")


def _consumer_result(result: object, params: dict, outcome: str) -> None:
    """Check exact artifact correlation and confirmed or indeterminate bindings.

    :param result: Decoded consumer result object.
    :param params: Validated consumer request parameters.
    :param outcome: Validated common outcome.
    :raises ProtocolValidationError: Inconsistent consumer evidence.
    """
    echoed = _IDENTITY | _STREAM | {"artifact"}
    result = _object(result, echoed | {"status", "bindings"})
    if any(result[key] != params[key] for key in echoed):
        raise ProtocolValidationError("inconsistent consumed artifact identity")
    if outcome == "success":
        if result["status"] != "confirmed":
            raise ProtocolValidationError("unconfirmed consumer success")
        bindings = _bindings(result["bindings"], complete=True)
        if any(old is not None and bindings[key] != old for key, old in params["bindings"].items()):
            raise ProtocolValidationError("unexpected destination rebinding")
    elif result["status"] != "indeterminate" or result["bindings"] is not None:
        raise ProtocolValidationError("invalid indeterminate consumer outcome")


def parse_observation_response(document: bytes, *, request: bytes) -> dict[str, object]:
    """Validate a correlated scanner or consumer response without execution.

    :param document: Complete bounded response bytes.
    :param request: Original validated request bytes.
    :returns: Fresh decoded response, with consistency but not truth established.
    :raises ProtocolValidationError: Invalid or inconsistent operation response.
    """
    expected = parse_observation_request(request)
    response = parse_response(document, request=request)
    if response["outcome"] != "failure":
        validator = _scan_result if expected["operation"] == "scan" else _consumer_result
        validator(response["result"], expected["parameters"], response["outcome"])
    return response
