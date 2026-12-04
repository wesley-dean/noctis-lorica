"""Reject recognized credential disclosures at trusted JSON and diagnostic boundaries.

ADR-058 deliberately checks only decoded JSON strings, known credential
substrings and conventional HTTP credential shapes. It does not establish
that arbitrary data is secret-free or replace independent schema validation.
"""

import re
from urllib.parse import unquote, urlsplit

from noctis_lorica.errors import ApplicationError

_SECRET_FIELDS = frozenset({
    "authorization", "proxy_authorization", "cookie", "set_cookie", "x_api_key",
    "x_auth_token", "token", "access_token", "refresh_token", "password", "secret",
    "api_key", "private_key", "client_secret",
})
_QUERY_FIELDS = _SECRET_FIELDS | {"signature", "x_amz_signature", "x_amz_credential"}
_HTTP_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_HTTP_HEADER = re.compile(
    r"(?:^|[\r\n])[ \t]*(?:authorization|proxy-authorization|cookie|set-cookie|x-api-key|x-auth-token)[ \t]*:",
    re.IGNORECASE,
)


class CredentialDisclosureError(ApplicationError):
    """Indicate prohibited credential-shaped data or an invalid guard input."""


def _field(value: str) -> str:
    """Normalize only the conventional case and dash variants of field names.

    :param value: Decoded field or query member name.
    :returns: Comparison form, not a value for output.
    """
    return value.lower().replace("-", "_")


def _check_text(value: str, known: tuple[str, ...]) -> None:
    """Reject a known literal credential or conventional HTTP credential shape.

    HTTP userinfo, named sensitive query/fragment fields and credential
    header lines are prohibited. Decode percent escapes once within matched
    HTTP URLs only. Never include the inspected text in a diagnostic.

    :param value: Decoded JSON string or member name.
    :param known: Explicitly supplied current credential values.
    :raises CredentialDisclosureError: Recognized disclosure or malformed HTTP URL.
    """
    if any(secret in value for secret in known) or _HTTP_HEADER.search(value):
        raise CredentialDisclosureError("credential disclosure guard rejected data")
    for match in _HTTP_URL.finditer(value):
        url = match.group()
        try:
            parsed = urlsplit(url)
            userinfo = parsed.username is not None or parsed.password is not None
        except ValueError:
            raise CredentialDisclosureError("credential disclosure guard rejected HTTP metadata") from None
        if userinfo or any(secret in unquote(url) for secret in known):
            raise CredentialDisclosureError("credential disclosure guard rejected HTTP metadata")
        for component in (parsed.query, parsed.fragment):
            for pair in re.split(r"[&;]", component):
                name, separator, _ = pair.partition("=")
                if separator and _field(unquote(name)) in _QUERY_FIELDS:
                    raise CredentialDisclosureError("credential disclosure guard rejected HTTP metadata")


def guard_nonsecret_json(value: object, *, known_credentials: tuple[str, ...] = ()) -> None:
    """Reject recognized disclosure without redacting or changing record meaning.

    The caller supplies a bounded decoded JSON tree and only credential values
    already available for an authorized operation. No provider or ambient
    environment is accessed. The traversal also bounds nesting and node count.
    Literal substring checks can reject coincidental matches, especially for
    short values. Unknown secrets, arbitrary encodings and split values are not
    reliably detectable. Do not pass raw report evidence to this helper.

    :param value: Decoded JSON data, including object member names.
    :param known_credentials: At most 64 nonempty exact known credential strings.
    :raises CredentialDisclosureError: Invalid input or recognized disclosure.
    """
    if (type(known_credentials) is not tuple or len(known_credentials) > 64
            or any(type(secret) is not str or not 1 <= len(secret) <= 16384
                   for secret in known_credentials)):
        raise CredentialDisclosureError("invalid credential disclosure guard input")
    remaining = 1_000_000

    def visit(node: object, depth: int) -> None:
        """Inspect one bounded node, including member names, without retaining data."""
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 64:
            raise CredentialDisclosureError("credential disclosure guard input exceeds limits")
        if type(node) is dict:
            for key, item in node.items():
                if type(key) is not str or _field(key) in _SECRET_FIELDS:
                    raise CredentialDisclosureError("credential disclosure guard rejected data")
                visit(key, depth + 1)
                visit(item, depth + 1)
        elif type(node) is list:
            for item in node:
                visit(item, depth + 1)
        elif type(node) is str:
            _check_text(node, known_credentials)
        elif node is not None and type(node) not in (bool, int, float):
            raise CredentialDisclosureError("invalid credential disclosure guard input")

    visit(value, 0)
