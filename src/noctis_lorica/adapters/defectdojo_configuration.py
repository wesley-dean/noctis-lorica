"""Validate DefectDojo reference integration settings under ADR-086.

The configured consumer instance and external credential reference belong to
ADR-046, not this vendor-specific object. This module performs no I/O,
credential resolution, authorization, or discovery of remote API behavior.
"""

import re
import unicodedata
from typing import Literal, TypedDict
from urllib.parse import urlsplit

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError

_SEGMENT = r"[A-Za-z0-9._~-]+"
_REQUIRED = frozenset({
    "server_url", "api_path", "import_path", "reimport_path",
    "product_type", "engagement", "timeout_seconds",
})
_OPTIONAL = frozenset({"minimum_severity", "verified", "close_old_findings"})
_SEVERITIES = ("Info", "Low", "Medium", "High", "Critical")


class DefectDojoSettingsError(ConfigurationError):
    """Indicate invalid integration settings without reflecting input."""


class DefectDojoSettings(TypedDict):
    """Describe normalized nonsecret settings for one configured consumer.

    Endpoint paths are literal, not URLs. The two false policy fields are
    deliberately constrained until actual finding-lifecycle behavior is
    established. This mapping is not a grant or a remote identity record.
    """

    server_url: str
    api_path: str
    import_path: str
    reimport_path: str
    product_type: str
    engagement: str
    timeout_seconds: int
    minimum_severity: Literal["Info", "Low", "Medium", "High", "Critical"]
    verified: Literal[False]
    close_old_findings: Literal[False]


def _segments(value: str) -> bool:
    """Check nonempty literal path components without decoding or normalization.

    :param value: Slash-separated components with no surrounding slash.
    :returns: Whether all components are safe literal segments.
    """
    return all(part not in (".", "..") and re.fullmatch(_SEGMENT, part)
               for part in value.split("/"))


def _server(value: object) -> None:
    """Validate a restricted HTTPS origin with an optional deployment prefix.

    Reject credentials, query, fragment, escapes, whitespace, non-ASCII
    characters and ambiguous authority or path syntax. An origin is not proof
    of actual authority; transport must independently enforce that boundary.

    :param value: Decoded base URL without a trailing slash.
    :raises DefectDojoSettingsError: Unsupported URL.
    """
    if (type(value) is not str or not 1 <= len(value) <= 4096
            or not value.startswith("https://")
            or any(c in value for c in "?#%\\")
            or any(not 33 <= ord(c) <= 126 for c in value)):
        raise DefectDojoSettingsError("invalid DefectDojo server URL")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise DefectDojoSettingsError("invalid DefectDojo server URL") from None
    if (not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]+)?", parsed.netloc)
            or port == 0 or not parsed.hostname
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                   for part in parsed.hostname.split("."))
            or (parsed.path and not _segments(parsed.path[1:]))):
        raise DefectDojoSettingsError("invalid DefectDojo server URL")


def _endpoint(value: object, *, prefix: bool = False) -> None:
    """Validate an API prefix or API-relative endpoint without URL resolution.

    The API prefix has a leading and trailing slash. Operation paths have
    no leading slash and may have one trailing slash. No empty, dot,
    parent, encoded or query-bearing components are accepted.

    :param value: Decoded path.
    :param prefix: Whether the path is the API prefix.
    :raises DefectDojoSettingsError: Unsupported endpoint syntax.
    """
    if type(value) is not str or not 1 <= len(value) <= 2048:
        raise DefectDojoSettingsError("invalid DefectDojo endpoint")
    if prefix and not (value.startswith("/") and value.endswith("/")):
        raise DefectDojoSettingsError("invalid DefectDojo endpoint")
    interior = value[1:] if prefix else value
    if interior.endswith("/"):
        interior = interior[:-1]
    if not _segments(interior):
        raise DefectDojoSettingsError("invalid DefectDojo endpoint")


def _name(value: object) -> None:
    """Validate bounded operator-supplied context names without changing them.

    :param value: Product type or engagement name, not a native binding.
    :raises DefectDojoSettingsError: Invalid text.
    """
    if (type(value) is not str or not 1 <= len(value) <= 255
            or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise DefectDojoSettingsError("invalid DefectDojo context name")


def parse_defectdojo_settings(value: object) -> DefectDojoSettings:
    """Validate the closed vendor schema and return fresh effective settings.

    Omitted import-policy values receive conservative defaults; explicit null,
    true verification/closure, unknown keys, and unsupported severity values
    fail closed. The transport must preserve the configured path prefix and
    verify TLS independently. The caller must select the current configured
    consumer and separately establish authority before obtaining credentials.
    No arbitrary string validator can prove absence of all unknown secrets.

    :param value: Finite decoded integration-specific JSON object.
    :returns: Independent scalar settings with explicit policy defaults.
    :raises DefectDojoSettingsError: Invalid or unsupported configuration.
    """
    if type(value) is not dict or not _REQUIRED <= value.keys() <= _REQUIRED | _OPTIONAL:
        raise DefectDojoSettingsError("invalid DefectDojo settings fields")
    _server(value["server_url"])
    _endpoint(value["api_path"], prefix=True)
    for field in ("import_path", "reimport_path"):
        _endpoint(value[field])
    if value["import_path"].rstrip("/") == value["reimport_path"].rstrip("/"):
        raise DefectDojoSettingsError("duplicate DefectDojo operation endpoints")
    for field in ("product_type", "engagement"):
        _name(value[field])
    timeout = value["timeout_seconds"]
    if type(timeout) is not int or not 1 <= timeout <= 300:
        raise DefectDojoSettingsError("invalid DefectDojo HTTP timeout")
    severity = value.get("minimum_severity", "Info")
    if type(severity) is not str or severity not in _SEVERITIES:
        raise DefectDojoSettingsError("unsupported DefectDojo severity policy")
    for field in ("verified", "close_old_findings"):
        if value.get(field, False) is not False:
            raise DefectDojoSettingsError("unsupported DefectDojo finding policy")
    try:
        guard_nonsecret_json(value)
    except ApplicationError:
        raise DefectDojoSettingsError("invalid DefectDojo settings") from None
    return {
        "server_url": value["server_url"],
        "api_path": value["api_path"],
        "import_path": value["import_path"],
        "reimport_path": value["reimport_path"],
        "product_type": value["product_type"],
        "engagement": value["engagement"],
        "timeout_seconds": timeout,
        "minimum_severity": severity,
        "verified": False,
        "close_old_findings": False,
    }


def validate_defectdojo_settings(value: object) -> None:
    """Validate settings for use by a trusted deployment schema collaborator.

    The generic validator passes a copy and does not apply vendor defaults.
    Parse again at the adapter boundary when effective policy is needed.

    :param value: Decoded integration settings.
    :raises DefectDojoSettingsError: Invalid or unsupported settings.
    """
    parse_defectdojo_settings(value)
