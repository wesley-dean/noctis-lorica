"""Validate common executable plugin envelopes under ADR-043.

This standard-library boundary validates complete raw documents and correlation;
it does not execute processes, validate operation payload semantics, or certify
that arbitrary payloads are free of credentials.  Callers own those boundaries.
"""

import json
import math
import re
from typing import NoReturn

from noctis_lorica.errors import ApplicationError

MAX_REQUEST_BYTES = 1048576
MAX_RESPONSE_BYTES = 16777216
MAX_STDERR_BYTES = 65536
MAX_TIMEOUT_SECONDS = 86400
MAX_JSON_DEPTH = 64
MAX_SAFE_INTEGER = 9007199254740991
_IDENTIFIER = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_COMMON = frozenset({"contract_version", "request_id", "instance_id", "operation"})
_ERROR_CODES = frozenset({"invalid_request", "invalid_configuration", "unauthorized",
                          "unavailable", "operation_failed", "incomplete", "internal_error"})


class ProtocolValidationError(ApplicationError):
    """Indicate malformed or inconsistent common plugin protocol data."""


class ProtocolCompatibilityError(ProtocolValidationError):
    """Indicate an unsupported positive integer contract version."""


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate JSON members before decoding loses their identity.

    :param pairs: Decoded members in source order.
    :returns: Object with unique members.
    :raises ProtocolValidationError: Duplicate member.
    """
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolValidationError("duplicate protocol member")
        result[key] = value
    return result


def _reject_constant(value: str) -> NoReturn:
    """Reject decoder extensions without exposing their values.

    :param value: Non-JSON numeric constant.
    :raises ProtocolValidationError: Always.
    """
    raise ProtocolValidationError("invalid protocol number")


def _check_values(value: object) -> None:
    """Enforce interoperable numeric, Unicode, and nesting bounds.

    :param value: Decoded JSON document, including nested payloads.
    :raises ProtocolValidationError: Invalid scalar or excessive nesting.
    """
    pending = [(value, 1)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list)) and depth > MAX_JSON_DEPTH:
            raise ProtocolValidationError("protocol nesting limit exceeded")
        if isinstance(item, dict):
            pending.extend((key, depth + 1) for key in item)
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
        elif type(item) is int and abs(item) > MAX_SAFE_INTEGER:
            raise ProtocolValidationError("protocol integer out of range")
        elif isinstance(item, float) and not math.isfinite(item):
            raise ProtocolValidationError("invalid protocol number")
        elif isinstance(item, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in item):
            raise ProtocolValidationError("invalid protocol Unicode")


def _decode(document: bytes, limit: int, fields: frozenset[str]) -> dict[str, object]:
    """Decode bounded strict JSON and validate the closed common envelope.

    :param document: Complete raw UTF-8 document; caller must bound upstream reads.
    :param limit: Maximum raw byte length, including whitespace.
    :param fields: Exact required top-level member names.
    :returns: Fresh decoded envelope, not operation-validated or secret-checked.
    :raises ProtocolValidationError: Invalid raw document or envelope.
    :raises ProtocolCompatibilityError: Unsupported positive integer version.
    """
    if not isinstance(document, bytes) or len(document) > limit:
        raise ProtocolValidationError("invalid protocol input or size")
    try:
        value = json.loads(document.decode("utf-8"), object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise ProtocolValidationError("invalid protocol JSON") from None
    if not isinstance(value, dict):
        raise ProtocolValidationError("invalid protocol object")
    version = value.get("contract_version")
    if type(version) is not int or version < 1:
        raise ProtocolValidationError("invalid protocol version")
    if version != 1:
        raise ProtocolCompatibilityError("unsupported protocol version")
    if value.keys() != fields:
        raise ProtocolValidationError("invalid protocol fields")
    for key in ("request_id", "instance_id", "operation"):
        token = value[key]
        if (not isinstance(token, str) or not 1 <= len(token) <= 128
                or re.fullmatch(_IDENTIFIER, token) is None):
            raise ProtocolValidationError("invalid protocol identifier")
    _check_values(value)
    return value


def parse_request(document: bytes) -> dict[str, object]:
    """Validate a request envelope without interpreting operation parameters.

    :param document: Complete bounded request bytes.
    :returns: Fresh mutable decoded request; caller owns it and must preserve
        validated correlation values until the response is checked.
    :raises ProtocolValidationError: Invalid request.
    :raises ProtocolCompatibilityError: Unsupported contract version.
    """
    value = _decode(document, MAX_REQUEST_BYTES, _COMMON | {"configuration", "parameters"})
    if not all(isinstance(value[key], dict) for key in ("configuration", "parameters")):
        raise ProtocolValidationError("invalid request payload")
    return value


def parse_response(document: bytes, *, request: bytes) -> dict[str, object]:
    """Validate a response and correlate it with the original request bytes.

    This is data validation, not process-exit validation or evidence of
    successful execution.  Even a valid result needs operation-specific checks.

    :param document: Complete bounded response bytes.
    :param request: Original validated request bytes, retained for correlation.
    :returns: Fresh mutable decoded response, including declared outcome.
    :raises ProtocolValidationError: Invalid request, response, or correlation.
    :raises ProtocolCompatibilityError: Unsupported contract version.
    """
    expected = parse_request(request)
    value = _decode(document, MAX_RESPONSE_BYTES, _COMMON | {"outcome", "result", "errors"})
    if any(value[key] != expected[key] for key in _COMMON):
        raise ProtocolValidationError("protocol correlation mismatch")
    outcome, result, errors = value["outcome"], value["result"], value["errors"]
    if not isinstance(errors, list) or len(errors) > 128:
        raise ProtocolValidationError("invalid protocol errors")
    for error in errors:
        if (not isinstance(error, dict) or error.keys() != {"code", "retryable"}
                or not isinstance(error["code"], str) or error["code"] not in _ERROR_CODES
                or type(error["retryable"]) is not bool):
            raise ProtocolValidationError("invalid protocol error record")
    if not ((outcome == "success" and isinstance(result, dict) and not errors)
            or (outcome == "partial" and isinstance(result, dict) and bool(errors))
            or (outcome == "failure" and result is None and bool(errors))):
        raise ProtocolValidationError("invalid protocol outcome")
    return value
