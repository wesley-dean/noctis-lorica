"""Shared adapter-local read-only REST transport under ADR-078.

This integration module is for trusted executable plugin composition; the
application core must not import it to select or dispatch implementations.
"""

import http.client
import json
import re
import ssl
from collections.abc import Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError

_MAX_BODY = 8 * 1024 * 1024
_ACCOUNT = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_SEGMENT = r"[A-Za-z0-9._~-]+"


class RestClientError(ApplicationError):
    """Report a fixed integration failure code without remote data or secrets."""


def _endpoint(value: object, error: type[RestClientError]) -> str:
    """Validate a restricted HTTPS base URL, not actual endpoint authority.

    :param value: Explicit operator-approved base URL.
    :returns: Exact validated URL, without a trailing slash.
    :raises RestClientError: Unsupported URL syntax.
    """
    if (type(value) is not str or not 1 <= len(value) <= 4096
            or not value.startswith("https://")
            or any(c in value for c in "?#%\\")
            or any(not 33 <= ord(c) <= 126 for c in value)):
        raise error("invalid_endpoint")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise error("invalid_endpoint") from None
    if (not re.fullmatch(r"[A-Za-z0-9.-]+(?::[0-9]+)?", parsed.netloc)
            or port == 0 or not parsed.hostname
            or any(not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", part)
                   for part in parsed.hostname.split("."))
            or (parsed.path and any(part in (".", "..") or not re.fullmatch(_SEGMENT, part)
                                    for part in parsed.path[1:].split("/")))):
        raise error("invalid_endpoint")
    return value


def validate_rest_settings(value: object, *, login_pattern: str, error: type[RestClientError]) -> None:
    """Validate the closed, nonsecret REST integration settings schema.

    The account map binds configured account IDs to expected canonical remote
    login and positive decimal REST user ID strings. An approved API origin
    is explicit and independent of the server URL; do not derive one from the
    other. The trusted caller must separately authorize both endpoints.

    :param value: Decoded integration configuration.
    :raises RestClientError: Invalid or unsupported settings.
    """
    if type(value) is not dict or value.keys() != {
        "server_url", "api_url", "account_identities", "timeout_seconds", "max_pages",
    }:
        raise error("invalid_settings")
    _endpoint(value["server_url"], error)
    _endpoint(value["api_url"], error)
    for key, limit in (("timeout_seconds", 300), ("max_pages", 1000)):
        if type(value[key]) is not int or not 1 <= value[key] <= limit:
            raise error("invalid_settings")
    identities = value["account_identities"]
    if type(identities) is not dict or not 1 <= len(identities) <= 1000:
        raise error("invalid_settings")
    for account, identity in identities.items():
        if (type(account) is not str or len(account) > 128 or not re.fullmatch(_ACCOUNT, account)
                or type(identity) is not dict or identity.keys() != {"login", "native_id"}
                or type(identity["login"]) is not str or not re.fullmatch(login_pattern, identity["login"])
                or type(identity["native_id"]) is not str
                or not re.fullmatch(r"[1-9][0-9]{0,63}", identity["native_id"])):
            raise error("invalid_settings")
    try:
        guard_nonsecret_json(value)
    except ApplicationError:
        raise error("invalid_settings") from None


def _pairs(pairs: list) -> dict:
    """Reject duplicate decoded JSON member names at every depth."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def _constant(value: str) -> None:
    """Reject non-JSON numeric constants without reflecting remote data."""
    raise ValueError("invalid JSON constant")


def _path(value: object, error: type[RestClientError]) -> str:
    """Accept an API-relative literal path, never an arbitrary URL."""
    if (type(value) is not str or not 1 <= len(value) <= 2048
            or any(part in (".", "..") or not re.fullmatch(_SEGMENT, part)
                   for part in value.split("/"))):
        raise error("invalid_request_path")
    return value


class ReadOnlyRestClient:
    """One independently authorized REST account invocation.

    Only NOCTIS_CREDENTIAL is read from the supplied child environment.
    No redirects, proxy discovery, retries, remote mutations or account
    fallback. Create a new client for each attempt. Never serialize it.
    Socket timeouts bound individual I/O waits; the existing executable
    runner must enforce the whole-attempt deadline.
    """

    __slots__ = ("_api", "_identity", "_credential", "_timeout", "_max_pages", "_verified", "_limited")

    _error = RestClientError
    _authorization_scheme = ""
    _accept = "application/json"
    _content_types = ("application/json",)

    @staticmethod
    def _validate_settings(value: object) -> None:
        """Require an implementation-specific closed settings validator."""
        raise NotImplementedError

    @staticmethod
    def _extra_headers() -> dict[str, str]:
        """Supply implementation-specific constant HTTP headers."""
        return {}

    def __init__(self, settings: dict, account_id: str, environment: Mapping[str, str]) -> None:
        """Validate settings and select exactly one already injected credential.

        :param settings: Trusted integration configuration.
        :param account_id: Explicit authorized configured account identity.
        :param environment: Explicit scoped child environment, not a provider.
        :raises RestClientError: Invalid configuration or missing credential.
        """
        self._validate_settings(settings)
        if type(account_id) is not str or account_id not in settings["account_identities"]:
            raise self._error("unknown_account")
        try:
            credential = environment["NOCTIS_CREDENTIAL"]
        except Exception:
            raise self._error("credential_unavailable") from None
        if (type(credential) is not str or not 1 <= len(credential) <= 16384
                or not re.fullmatch(r"[A-Za-z0-9._~-]+", credential)):
            raise self._error("credential_unavailable")
        try:
            guard_nonsecret_json(settings, known_credentials=(credential,))
        except ApplicationError:
            raise self._error("invalid_settings") from None
        self._api = urlsplit(settings["api_url"])
        identity = settings["account_identities"][account_id]
        self._identity = (identity["login"], identity["native_id"])
        self._credential = credential
        self._timeout = settings["timeout_seconds"]
        self._max_pages = settings["max_pages"]
        self._verified = False
        self._limited = False

    def __reduce__(self):
        """Reject serialization of a client holding a live credential."""
        raise TypeError("GitHub client is not serializable")

    def _target(self, path: str, query: dict[str, str]) -> str:
        """Build a same-origin request target from validated literal components."""
        path = _path(path, self._error)
        if (type(query) is not dict or len(query) > 32
                or any(type(key) is not str or not re.fullmatch(r"[a-z_]+", key)
                       or key == "sudo"
                       or type(value) is not str or len(value) > 1024
                       or any(ord(c) < 32 or ord(c) == 127 for c in value)
                       for key, value in query.items())):
            raise self._error("invalid_request_query")
        try:
            guard_nonsecret_json({"path": path, "query": query}, known_credentials=(self._credential,))
        except ApplicationError:
            raise self._error("invalid_request_query") from None
        try:
            encoded = urlencode(query)
        except UnicodeError:
            raise self._error("invalid_request_query") from None
        target = self._api.path + "/" + path + ("?" + encoded if encoded else "")
        if len(target) > 16384:
            raise self._error("invalid_request_query")
        return target

    def _read(self, path: str, query: dict[str, str]) -> tuple[object, dict[str, str]]:
        """Issue one GET with verified TLS and bounded JSON response.

        Only fixed failure codes cross the boundary; raw HTTP bodies, headers,
        URLs and exceptions are never used as diagnostics. No retry occurs.

        :param path: Literal API-relative path.
        :param query: Explicit nonsecret query mapping.
        :returns: Decoded guarded JSON and internal HTTP headers.
        :raises RestClientError: Transport, HTTP, size or response failure.
        """
        if self._limited:
            raise self._error("rate_limited")
        target = self._target(path, query)
        connection = None
        try:
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            tls.load_default_certs()
            connection = http.client.HTTPSConnection(self._api.hostname, self._api.port,
                                                     timeout=self._timeout, context=tls)
            connection.set_debuglevel(0)
            connection.request("GET", target, headers={
                "Authorization": self._authorization_scheme + " " + self._credential,
                "Accept": self._accept, "User-Agent": "noctis-lorica",
                "Accept-Encoding": "identity", **self._extra_headers(),
            })
            response = connection.getresponse()
            headers = {}
            for key, value in response.getheaders():
                key = key.lower()
                if key in headers and key in {"link", "content-type", "content-length", "content-encoding",
                                              "x-ratelimit-remaining", "retry-after", "transfer-encoding", "x-total-count"}:
                    raise self._error("invalid_response_headers")
                headers[key] = value
            status = response.status
            self._limited = headers.get("x-ratelimit-remaining") == "0" or status == 429
            if status == 429 or (status == 403 and (self._limited or "retry-after" in headers)):
                self._limited = True
                raise self._error("rate_limited")
            if status != 200:
                raise self._error({401: "unauthenticated", 403: "forbidden", 404: "not_found"}.get(
                    status, "server_error" if 500 <= status <= 599 else
                    "redirect_denied" if 300 <= status <= 399 else "unexpected_status"))
            if (headers.get("content-encoding", "identity").lower() != "identity"
                    or headers.get("content-type", "").split(";")[0].strip().lower()
                    not in self._content_types):
                raise self._error("invalid_response_content")
            length = headers.get("content-length")
            transfer = headers.get("transfer-encoding")
            if transfer is not None and (transfer.lower() != "chunked" or length is not None):
                raise self._error("invalid_response_headers")
            if length is not None:
                if not re.fullmatch(r"[0-9]{1,12}", length):
                    raise self._error("invalid_response_headers")
                if int(length) > _MAX_BODY:
                    raise self._error("response_too_large")
            body = response.read(_MAX_BODY + 1)
            if len(body) > _MAX_BODY:
                raise self._error("response_too_large")
            if length is not None and len(body) != int(length):
                raise self._error("invalid_response_content")
            payload = json.loads(body.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
            guard_nonsecret_json(payload, known_credentials=(self._credential,))
            return payload, headers
        except RestClientError:
            raise
        except ssl.SSLError:
            raise self._error("tls_failure") from None
        except TimeoutError:
            raise self._error("timeout") from None
        except (ValueError, RecursionError, ApplicationError):
            raise self._error("invalid_response") from None
        except (OSError, http.client.HTTPException):
            raise self._error("transport_failure") from None
        finally:
            if connection is not None:
                connection.close()

    def authenticate(self) -> None:
        """Verify the authenticated REST user against both configured identity fields."""
        self._verified = False
        payload, headers = self._read("user", {})
        if (type(payload) is not dict or "link" in headers
                or type(payload.get("id")) is not int or payload["id"] <= 0
                or (payload.get("login"), str(payload["id"])) != self._identity):
            raise self._error("identity_mismatch")
        self._verified = True

    def get(self, path: str, *, query: dict[str, str] | None = None) -> object:
        """Read a nonpaginated endpoint after identity verification.

        :param path: Literal relative API path selected by trusted adapter logic.
        :param query: Optional explicit nonsecret query parameters.
        :returns: Guarded decoded response, not normalized repository evidence.
        """
        if not self._verified:
            raise self._error("identity_unverified")
        payload, headers = self._read(path, {} if query is None else query)
        if "link" in headers:
            raise self._error("unexpected_pagination")
        return payload

    def _next(self, link: str | None, path: str, query: dict[str, str], page: int) -> bool:
        """Validate bounded Link pagination without forwarding supplied URLs.

        Require an absolute next URL with the identical approved origin, path,
        and non-page query values; only the sequential page may change. Other
        relations are never followed. Malformed or duplicate relations fail.
        """
        if link is None:
            return False
        if (not 1 <= len(link) <= 16384 or self._credential in link
                or any(ord(c) < 32 or ord(c) == 127 for c in link)):
            raise self._error("invalid_pagination")
        relations = set()
        for item in link.split(","):
            match = re.fullmatch(r'\s*<([^<>]+)>;\s*rel="(next|prev|first|last)"\s*', item)
            if not match or match[2] in relations:
                raise self._error("invalid_pagination")
            relations.add(match[2])
            if match[2] != "next":
                continue
            try:
                parsed = urlsplit(match[1])
                pairs = parse_qsl(parsed.query, strict_parsing=True, max_num_fields=32, errors="strict")
                expected = dict(query, page=str(page + 1))
                valid = (parsed.scheme == "https" and parsed.netloc == self._api.netloc
                         and parsed.path == self._api.path + "/" + path and not parsed.fragment
                         and len(pairs) == len(expected) and dict(pairs) == expected)
            except ValueError:
                valid = False
            if not valid:
                raise self._error("invalid_pagination")
        return "next" in relations
