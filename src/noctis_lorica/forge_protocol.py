"""Validate forge operation payloads under ADR-044 without performing I/O.

The common protocol validates raw JSON and correlation. This module validates
forge-specific shapes and consistency, not authorization, actual Git objects,
endpoint trust, completeness of remote discovery, or workspace containment.
"""

import re
from copy import deepcopy
import unicodedata
from urllib.parse import urlsplit

from noctis_lorica.page_coverage import PAGE_EVIDENCE_VERSION, parse_page_evidence
from noctis_lorica.plugin_protocol import (
    ProtocolValidationError, parse_request, parse_response,
)

_OPERATIONS = ("discover_repositories", "resolve_revision", "checkout")
_ID = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_SCOPE = {"forge_instance_id", "account_id", "namespace"}
_REPOSITORY = {"native_id", "namespace", "name", "canonical_path", "clone_url",
               "default_branch", "source_state", "revision", "archived", "fork", "private"}


def _object(value: object, keys: set[str]) -> dict[str, object]:
    """Require an object with the exact specified members.

    :param value: Decoded JSON value.
    :param keys: Required and allowed member names.
    :returns: Validated object shape.
    :raises ProtocolValidationError: Wrong type or members.
    """
    if not isinstance(value, dict) or value.keys() != keys:
        raise ProtocolValidationError("invalid forge payload fields")
    return value


def _text(value: object, limit: int = 1024) -> str:
    """Validate opaque metadata without interpreting it as commands or paths.

    :param value: Decoded metadata value.
    :param limit: Maximum character count.
    :returns: Original nonempty string without control or boundary whitespace.
    :raises ProtocolValidationError: Invalid string.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise ProtocolValidationError("invalid forge metadata string")
    return value


def _segment(value: object) -> str:
    """Validate one namespace or repository name component.

    :param value: Decoded name.
    :returns: Original component, not a local filesystem path.
    :raises ProtocolValidationError: Invalid or ambiguous component.
    """
    text = _text(value, 255)
    if text in (".", "..") or "/" in text or "\\" in text:
        raise ProtocolValidationError("invalid forge name component")
    return text


def _scope(value: object) -> dict[str, object]:
    """Validate one explicit installation/account/namespace access scope.

    :param value: Decoded access reference, not an authorization grant.
    :returns: Validated scope.
    :raises ProtocolValidationError: Invalid identity or namespace.
    """
    scope = _object(value, _SCOPE)
    for key in ("forge_instance_id", "account_id"):
        if re.fullmatch(_ID, _text(scope[key], 128)) is None:
            raise ProtocolValidationError("invalid forge access identifier")
    namespace = _text(scope["namespace"])
    for component in namespace.split("/"):
        _segment(component)
    return scope


def _revision(value: object) -> dict[str, object]:
    """Require a full nonzero Git object ID with an explicit hash algorithm.

    :param value: Decoded commit reference.
    :returns: Validated exact revision; existence and object type unverified.
    :raises ProtocolValidationError: Invalid algorithm or object ID.
    """
    revision = _object(value, {"algorithm", "oid"})
    algorithm = revision["algorithm"]
    if algorithm not in ("sha1", "sha256"):
        raise ProtocolValidationError("unsupported forge revision algorithm")
    length = 40 if algorithm == "sha1" else 64
    oid = _text(revision["oid"], length)
    if re.fullmatch(rf"[0-9a-f]{{{length}}}", oid) is None or not oid.strip("0"):
        raise ProtocolValidationError("invalid forge revision")
    return revision


def _clone_url(value: object) -> None:
    """Require a narrow credential-free HTTPS URL shape, not endpoint trust.

    :param value: Decoded clone metadata.
    :raises ProtocolValidationError: Unsafe or unsupported lexical URL form.
    """
    url = _text(value, 4096)
    if not url.startswith("https://") or any(c in url for c in "?#%\\"):
        raise ProtocolValidationError("invalid forge clone URL")
    try:
        parsed = urlsplit(url)
        port = parsed.port
        host = parsed.hostname
    except ValueError:
        raise ProtocolValidationError("invalid forge clone URL") from None
    if (not host or re.fullmatch(r"[A-Za-z0-9.-]+", host) is None
            or re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]+)?", parsed.netloc) is None
            or port == 0 or parsed.username is not None or parsed.password is not None
            or not parsed.path.startswith("/")):
        raise ProtocolValidationError("invalid forge clone URL")
    for component in parsed.path[1:].split("/"):
        if component in (".", "..") or re.fullmatch(r"[A-Za-z0-9._~-]+", component) is None:
            raise ProtocolValidationError("invalid forge clone URL")


def _workspace(value: object) -> None:
    """Check lexical workspace form without resolving or opening it.

    :param value: Caller-allocated absolute POSIX workspace path.
    :raises ProtocolValidationError: Invalid path form.
    """
    path = _text(value, 4096)
    if not path.startswith("/") or "\\" in path or any(
        part in ("", ".", "..") for part in path[1:].split("/")
    ):
        raise ProtocolValidationError("invalid forge workspace path")


def _repository(value: object, namespace: str) -> str:
    """Validate a normalized observation within one requested namespace.

    :param value: Decoded repository record.
    :param namespace: Exact requested namespace.
    :returns: Opaque native ID, scoped by the caller's forge installation.
    :raises ProtocolValidationError: Invalid or inconsistent observation.
    """
    record = _object(value, _REPOSITORY)
    native_id = _text(record["native_id"])
    name = _segment(record["name"])
    if record["namespace"] != namespace or record["canonical_path"] != f"{namespace}/{name}":
        raise ProtocolValidationError("inconsistent forge repository namespace")
    _clone_url(record["clone_url"])
    if any(type(record[key]) is not bool for key in ("archived", "fork", "private")):
        raise ProtocolValidationError("invalid forge repository attributes")
    branch, state, revision = record["default_branch"], record["source_state"], record["revision"]
    if branch is not None:
        _text(branch)
    if state == "resolved":
        _text(branch)
        _revision(revision)
    elif state not in ("empty", "unresolved") or revision is not None:
        raise ProtocolValidationError("invalid forge source state")
    return native_id


def validate_repository_observation(value: object, *, namespace: str) -> dict:
    """Validate one decoded discovery observation and return an independent copy.

    Reuse the ADR-044 normalized record validator. This helper does not
    establish response correlation, provenance, endpoint trust or freshness;
    callers must independently establish those properties before use.

    :param value: Finite decoded normalized repository object.
    :param namespace: Independently selected exact namespace.
    :returns: Fresh validated observation.
    :raises ProtocolValidationError: Invalid or inconsistent observation.
    """
    observed = deepcopy(value)
    _repository(observed, namespace)
    return observed


def parse_forge_request(document: bytes) -> dict[str, object]:
    """Validate a common request and its forge operation parameters.

    :param document: Complete raw common request bytes.
    :returns: Fresh decoded request with validated forge parameters.
    :raises ProtocolValidationError: Invalid envelope or forge parameters.
    """
    request = parse_request(document)
    operation = request["operation"]
    if operation not in _OPERATIONS:
        raise ProtocolValidationError("unsupported forge operation")
    keys = {"scope"}
    if operation == "discover_repositories" and "coverage_detail" in request["parameters"]:
        keys.add("coverage_detail")
        if request["parameters"]["coverage_detail"] != PAGE_EVIDENCE_VERSION:
            raise ProtocolValidationError("unsupported discovery page evidence")
    if operation != "discover_repositories":
        keys.update(("native_id", "clone_url"))
        keys.update(("branch",) if operation == "resolve_revision" else ("revision", "workspace"))
    parameters = _object(request["parameters"], keys)
    _scope(parameters["scope"])
    if operation != "discover_repositories":
        _text(parameters["native_id"])
        _clone_url(parameters["clone_url"])
        if operation == "resolve_revision":
            _text(parameters["branch"])
        else:
            _revision(parameters["revision"])
            _workspace(parameters["workspace"])
    return request


def parse_forge_response(document: bytes, *, request: bytes) -> dict[str, object]:
    """Validate a correlated forge response and its requested scope or revision.

    :param document: Complete raw common response bytes.
    :param request: Original forge request bytes.
    :returns: Fresh decoded response; actual operation evidence remains unverified.
    :raises ProtocolValidationError: Invalid or inconsistent response.
    """
    expected = parse_forge_request(request)
    response = parse_response(document, request=request)
    operation, outcome = expected["operation"], response["outcome"]
    parameters = expected["parameters"]
    if outcome == "failure":
        return response
    if operation == "discover_repositories":
        keys = {"scope", "coverage", "repositories"}
        if parameters.get("coverage_detail") == PAGE_EVIDENCE_VERSION:
            keys.add("page_evidence")
        result = _object(response["result"], keys)
        if result["scope"] != parameters["scope"] or result["coverage"] != (
            "complete" if outcome == "success" else "partial"
        ):
            raise ProtocolValidationError("inconsistent forge discovery coverage")
        records = result["repositories"]
        if not isinstance(records, list):
            raise ProtocolValidationError("invalid forge repositories")
        if "page_evidence" in keys:
            parse_page_evidence(result["page_evidence"], outcome=outcome, records=len(records))
        seen = set()
        for record in records:
            native_id = _repository(record, parameters["scope"]["namespace"])
            if native_id in seen:
                raise ProtocolValidationError("duplicate forge repository observation")
            seen.add(native_id)
    else:
        if outcome != "success":
            raise ProtocolValidationError("partial forge revision or checkout")
        if operation == "resolve_revision":
            result = _object(response["result"], {"scope", "native_id", "branch", "source_state", "revision"})
            if any(result[key] != parameters[key] for key in ("scope", "native_id", "branch")):
                raise ProtocolValidationError("inconsistent forge revision identity")
            if result["source_state"] == "resolved":
                _revision(result["revision"])
            elif result["source_state"] != "empty" or result["revision"] is not None:
                raise ProtocolValidationError("invalid forge revision result")
        else:
            result = _object(response["result"], {"scope", "native_id", "revision", "workspace"})
            if any(result[key] != parameters[key] for key in result):
                raise ProtocolValidationError("inconsistent forge checkout result")
    return response
