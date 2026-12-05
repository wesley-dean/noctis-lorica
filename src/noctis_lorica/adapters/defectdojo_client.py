"""Implement the adapter-local DefectDojo HTTPS boundary under ADR-087.

This is a trusted reference integration component, not an authorization
engine or remote completion verifier. Never expose a credential-bearing
client to untrusted code or persist a raw response.
"""

from __future__ import annotations

import http.client
import json
import math
import re
import ssl
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl, urlencode, urlsplit

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError

if TYPE_CHECKING:
    from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif
    from noctis_lorica.adapters.defectdojo_stream import StreamKey
    from noctis_lorica.checkpoint import Checkpoint
    from noctis_lorica.scan_manifest import GenerationIdentity

_MAX_BODY = 8 * 1024 * 1024
_PAGE_SIZE = 100
_SEGMENT = r"[A-Za-z0-9._~-]+"


class DefectDojoClientError(ApplicationError):
    """Expose a fixed diagnostic code, outcome category and optional HTTP status.

    A mutation rejection is an observed HTTP rejection, not proof that
    remote state was unchanged. An indeterminate mutation requires
    reconciliation before any repeat. Never include response or request data.
    """

    def __init__(self, code: str, outcome: str, status: int | None = None) -> None:
        """Retain only locally selected failure metadata.

        :param code: Fixed developer-controlled diagnostic category.
        :param outcome: local_failure, read_failure, http_rejection or indeterminate.
        :param status: Observed HTTP status, if available.
        """
        super().__init__(code)
        self.outcome = outcome
        self.status = status


@dataclass(frozen=True, slots=True, weakref_slot=True)
class AcceptedSubmission:
    """Represent a validated HTTP acceptance, not confirmed remote completion.

    Payload is guarded, transient untrusted evidence for later semantic
    validation. Exclude it from automatic representations. Permit a weak
    reference for ADR-149 receipt correlation without retaining the payload.
    """

    status: int
    payload: dict | None = field(repr=False)


def _literal_path(value: object) -> bool:
    """Check an exact API-relative path without decoding or normalization.

    :param value: Candidate path with optional final slash.
    :returns: Whether its literal syntax is permitted.
    """
    return (type(value) is str and 1 <= len(value) <= 2048
            and all(part not in (".", "..") and re.fullmatch(_SEGMENT, part)
                    for part in value.removesuffix("/").split("/")))


def _pairs(pairs: list) -> dict:
    """Reject duplicate JSON member names at every depth."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate member")
        result[key] = value
    return result


def _constant(value: str) -> None:
    """Reject non-JSON numeric constants without reflecting them."""
    raise ValueError("invalid numeric constant")


def _float(value: str) -> float:
    """Reject numeric overflow when decoding otherwise valid JSON numbers."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite number")
    return number


class DefectDojoClient:
    """Perform only explicitly authorized method/path pairs for one attempt.

    Trusted composition selects current settings and obtains a scoped
    environment through ADR-047. The supplied endpoint allowlist is an
    additional local consistency boundary, not a permission grant. The
    caller must independently authorize target, query, body and operation.
    No ambient environment, proxy discovery, redirect following, fallback
    credentials or retries. Create a new client per authorized attempt.
    """

    __slots__ = ("_api", "_prefix", "_credential", "_timeout", "_allowed", "_max_pages",
                 "_limited", "_settings", "_multipart_used", "_scope")

    def __init__(
        self, settings: object, environment: Mapping[str, str] | None, *,
        allowed_endpoints: tuple[tuple[str, str], ...], max_pages: int = 1000,
        scope=None,
    ) -> None:
        """Validate settings and bind a scoped credential to exact endpoints.

        :param settings: Independently authorized DefectDojo configuration.
        :param environment: Explicit scoped child environment, not a provider.
        :param allowed_endpoints: Nonempty exact GET/POST method/path pairs.
        :param max_pages: Positive pagination ceiling, at most 1000.
        :param scope: Optional ADR-149 one-use trusted request scope; requires deferred environment.
        :raises DefectDojoClientError: Invalid scope or unavailable credential.
        """
        parsed = parse_defectdojo_settings(settings)
        if (type(allowed_endpoints) is not tuple or not 1 <= len(allowed_endpoints) <= 100
                or any(type(pair) is not tuple or len(pair) != 2
                       or type(pair[0]) is not str or pair[0] not in ("GET", "POST")
                       or not _literal_path(pair[1]) for pair in allowed_endpoints)
                or len(set(allowed_endpoints)) != len(allowed_endpoints)
                or type(max_pages) is not int or not 1 <= max_pages <= 1000):
            raise DefectDojoClientError("invalid_endpoint_scope", "local_failure")
        self._api = urlsplit(parsed["server_url"])
        self._prefix = self._api.path + parsed["api_path"]
        self._credential = None
        self._timeout = parsed["timeout_seconds"]
        self._allowed = frozenset(allowed_endpoints)
        self._max_pages = max_pages
        self._limited = False
        self._settings = parsed
        self._multipart_used = False
        self._scope = scope
        if scope is None:
            self._set_credential(environment)
        elif environment is not None:
            raise DefectDojoClientError("invalid_deferred_credential_scope", "local_failure")

    def _set_credential(self, environment):
        """Resolve the already authorized scoped environment into this call-local client."""
        try:
            credential = environment["NOCTIS_CREDENTIAL"]
        except Exception:
            raise DefectDojoClientError("credential_unavailable", "local_failure") from None
        if (type(credential) is not str or not 1 <= len(credential) <= 16384
                or not re.fullmatch(r"[A-Za-z0-9._~-]+", credential)):
            raise DefectDojoClientError("credential_unavailable", "local_failure")
        try:
            guard_nonsecret_json(self._settings, known_credentials=(credential,))
            guard_nonsecret_json([list(pair) for pair in self._allowed],
                                 known_credentials=(credential,))
        except ApplicationError:
            raise DefectDojoClientError("invalid_settings", "local_failure") from None
        self._credential = credential

    def _begin(self, method, path, fields, *, submission=None):
        """Authorize exact actual invocation before any deferred credential lookup."""
        if self._scope is not None:
            self._scope.begin(method, path, fields, submission=submission)
            self._set_credential(self._scope.environment())

    def _end(self):
        """Drop the scoped credential after the one logical invocation."""
        if self._scope is not None:
            self._credential = None
            self._scope.end()

    def __reduce__(self):
        """Prohibit serialization of a credential-bearing client."""
        raise TypeError("DefectDojo client is not serializable")

    def _target(self, method: str, path: str, query: dict[str, str]) -> str:
        """Build an exact same-origin target after scope and disclosure checks."""
        if not _literal_path(path) or (method, path) not in self._allowed:
            raise DefectDojoClientError("endpoint_not_authorized", "local_failure")
        if (type(query) is not dict or len(query) > 32
                or any(type(key) is not str or not re.fullmatch(r"[a-zA-Z0-9_]{1,128}", key)
                       or type(value) is not str or len(value) > 1024
                       or any(ord(c) < 32 or ord(c) == 127 for c in value)
                       for key, value in query.items())):
            raise DefectDojoClientError("invalid_query", "local_failure")
        try:
            guard_nonsecret_json({"path": path, "query": query},
                                 known_credentials=(self._credential,))
            encoded = urlencode(query)
        except (ApplicationError, UnicodeError):
            raise DefectDojoClientError("invalid_query", "local_failure") from None
        target = self._prefix + path + ("?" + encoded if encoded else "")
        if len(target) > 16384:
            raise DefectDojoClientError("invalid_query", "local_failure")
        return target

    def _body(self, payload: object) -> bytes:
        """Encode a bounded guarded JSON object for explicitly selected POST.

        This does not validate vendor-specific mutation semantics or accept
        multipart files. The trusted operation layer owns those contracts.
        """
        if type(payload) is not dict:
            raise DefectDojoClientError("invalid_request_body", "local_failure")
        try:
            guard_nonsecret_json(payload, known_credentials=(self._credential,))
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")).encode("utf-8")
        except (ApplicationError, ValueError, TypeError, RecursionError):
            raise DefectDojoClientError("invalid_request_body", "local_failure") from None
        if len(body) > _MAX_BODY:
            raise DefectDojoClientError("request_too_large", "local_failure")
        return body

    def _decode(self, response, status: int) -> dict | None:
        """Read bounded identity-encoded JSON with strict framing and disclosure checks.

        A 204 response has no representation. Other supported successes
        require an object; endpoint-specific semantic validation is separate.
        """
        headers = {}
        for key, value in response.getheaders():
            key = key.lower()
            if key not in {"content-type", "content-length", "content-encoding", "transfer-encoding"}:
                continue
            if key in headers:
                raise ValueError("duplicate response header")
            headers[key] = value
        length = headers.get("content-length")
        transfer = headers.get("transfer-encoding")
        if (headers.get("content-encoding", "identity").lower() != "identity"
                or (transfer is not None and (transfer.lower() != "chunked" or length is not None))
                or (length is not None and
                    (not re.fullmatch(r"[0-9]{1,12}", length) or int(length) > _MAX_BODY))):
            raise ValueError("invalid response framing")
        if status == 204:
            if transfer is not None or length not in (None, "0"):
                raise ValueError("invalid empty response")
            return None
        if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise ValueError("invalid response media type")
        body = response.read(_MAX_BODY + 1)
        if len(body) > _MAX_BODY or (length is not None and len(body) != int(length)):
            raise ValueError("invalid response length")
        payload = json.loads(body.decode("utf-8"), object_pairs_hook=_pairs,
                             parse_constant=_constant, parse_float=_float)
        if type(payload) is not dict:
            raise ValueError("invalid response shape")
        guard_nonsecret_json(payload, known_credentials=(self._credential,))
        return payload

    def _request(self, method: str, path: str, query: dict[str, str],
                 body: bytes | None = None, *,
                 content_type: str = "application/json") -> tuple[int, dict | None]:
        """Execute a single request and classify observed HTTP/transport outcomes.

        After a POST is attempted, uncertain transport or malformed success
        evidence is indeterminate. Even 2xx is only acceptance, never proof
        of completion. Error bodies and response headers are not returned.
        """
        if self._limited:
            raise DefectDojoClientError("rate_limited", "local_failure")
        target = self._target(method, path, query)
        if self._scope is not None:
            self._scope.check()
        connection = None
        attempted = False
        status = None
        try:
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            tls.load_default_certs()
            connection = http.client.HTTPSConnection(self._api.hostname, self._api.port,
                                                     timeout=self._timeout, context=tls)
            connection.set_debuglevel(0)
            headers = {"Authorization": "Token " + self._credential,
                       "Accept": "application/json", "Accept-Encoding": "identity",
                       "User-Agent": "noctis-lorica"}
            if body is not None:
                headers["Content-Type"] = content_type
            attempted = True
            connection.request(method, target, body=body, headers=headers)
            response = connection.getresponse()
            status = response.status
            if status == 429:
                self._limited = True
            if type(status) is not int or not 100 <= status <= 599:
                status = None
                raise ValueError("invalid status")
            if 400 <= status < 500 and status != 408:
                raise DefectDojoClientError(
                    {401: "unauthenticated", 403: "forbidden", 404: "not_found",
                     429: "rate_limited"}.get(status, "http_rejection"),
                    "http_rejection", status)
            if status not in ((200,) if method == "GET" else (200, 201, 202, 204)):
                code = ("redirect_denied" if 300 <= status < 400 else
                        "server_error" if status >= 500 else
                        "timeout" if status == 408 else "unexpected_status")
                raise DefectDojoClientError(
                    code, "indeterminate" if method == "POST" else "read_failure", status)
            return status, self._decode(response, status)
        except DefectDojoClientError:
            raise
        except (OSError, http.client.HTTPException, ValueError, RecursionError, ApplicationError) as error:
            outcome = ("indeterminate" if method == "POST" and attempted else
                       "read_failure" if attempted else "local_failure")
            code = ("tls_failure" if isinstance(error, ssl.SSLError) else
                    "timeout" if isinstance(error, TimeoutError) else
                    "invalid_response" if isinstance(error, (ValueError, RecursionError, ApplicationError))
                    else "transport_failure")
            raise DefectDojoClientError(code, outcome, status) from None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except (OSError, http.client.HTTPException):
                    pass

    def get(self, path: str, *, query: dict[str, str] | None = None) -> dict:
        """Read one guarded JSON object through an explicitly permitted GET.

        :param path: Exact API-relative path.
        :param query: Independently authorized nonsecret filters.
        :returns: Transient guarded object, not confirmed identity evidence.
        """
        filters = {} if query is None else query
        try:
            self._begin("GET", path, filters)
            _, payload = self._request("GET", path, filters)
            return payload
        finally:
            self._end()

    def post(self, path: str, payload: dict) -> AcceptedSubmission:
        """Submit an explicitly permitted JSON POST exactly once.

        The caller must record applicable operation intent and reconcile
        ambiguity before retrying. No provisioning or import policy is
        implemented here. An accepted HTTP status is not semantic success.

        :param path: Exact authorized API-relative mutation path.
        :param payload: Independently validated and authorized JSON object.
        :returns: Accepted HTTP submission with transient guarded evidence.
        """
        try:
            self._begin("POST", path, payload)
            status, result = self._request("POST", path, {}, self._body(payload))
            receipt = AcceptedSubmission(status, result)
            if self._scope is not None:
                self._scope.capture(receipt)
            return receipt
        finally:
            self._end()

    def submit_sarif(self, selected: SelectedSarif, *, stream: StreamKey,
                     generation: GenerationIdentity, running: Checkpoint,
                     observed_version: str, recurring: bool) -> AcceptedSubmission:
        """Submit one bounded original individual SARIF after durable intent.

        Trusted composition independently verifies persistence, current
        authority, native identities, title inventory/occupancy, freshness,
        and exact original publication while holding applicable coordination.
        This method derives all wire fields; it does not confirm completion.

        :param selected: Independently selected original individual SARIF.
        :param stream: Exact authorized stream.
        :param generation: Independently selected original generation.
        :param running: Exact durable running checkpoint.
        :param observed_version: Independently observed installed version.
        :param recurring: Explicit initial or recurring selection.
        :returns: Transient guarded HTTP acceptance, not semantic success.
        :raises DefectDojoClientError: Invalid scope/evidence or HTTP/transport failure.
        """
        # Import locally to keep existing lookup/client initialization independent.
        from noctis_lorica.adapters.defectdojo_multipart import (
            MultipartEvidenceError, prepare_sarif_submission,
        )

        from noctis_lorica.adapters.defectdojo_multipart import submission_fields

        if self._multipart_used:
            raise DefectDojoClientError("multipart_attempt_already_used", "local_failure")
        try:
            if self._scope is not None:
                try:
                    path, fields = submission_fields(
                        self._settings, selected, stream=stream, generation=generation,
                        running=running, observed_version=observed_version, recurring=recurring)
                except MultipartEvidenceError:
                    raise DefectDojoClientError("invalid_multipart_evidence", "local_failure") from None
                self._begin("POST", path, fields, submission=(selected, stream, generation,
                            running, observed_version, recurring))
            try:
                path, body, content_type = prepare_sarif_submission(
                    self._settings, selected, stream=stream, generation=generation,
                    running=running, observed_version=observed_version, recurring=recurring,
                    credential=self._credential)
            except MultipartEvidenceError:
                raise DefectDojoClientError("invalid_multipart_evidence", "local_failure") from None
            self._target("POST", path, {})
            if self._scope is not None:
                self._scope.check()
            self._multipart_used = True
            status, result = self._request("POST", path, {}, body, content_type=content_type)
            receipt = AcceptedSubmission(status, result)
            if self._scope is not None:
                self._scope.capture(receipt)
            return receipt
        finally:
            self._end()

    def _next(self, link: object, path: str, expected: dict[str, str]) -> None:
        """Require an exact same-origin next link; never follow a supplied URL."""
        if (type(link) is not str or not 1 <= len(link) <= 16384
                or any(not 33 <= ord(c) <= 126 for c in link)
                or "#" in link or self._credential in link):
            raise DefectDojoClientError("invalid_pagination", "read_failure")
        try:
            parsed = urlsplit(link)
            pairs = parse_qsl(parsed.query, strict_parsing=True,
                              max_num_fields=32, errors="strict")
            valid = (parsed.scheme == "https" and parsed.netloc == self._api.netloc
                     and parsed.path == self._prefix + path
                     and len(pairs) == len(expected) and dict(pairs) == expected)
        except ValueError:
            valid = False
        if not valid:
            raise DefectDojoClientError("invalid_pagination", "read_failure")

    def pages(self, path: str, *, query: dict[str, str] | None = None) -> Iterator[list[dict]]:
        """Yield bounded DRF-style limit/offset pages with conservative coverage.

        Require count, next, previous and results. Verify count consistency,
        exact sequential offsets and terminal count; never claim snapshot
        isolation or completeness if iteration stops early. The installed
        API's pagination semantics remain to be empirically characterized.

        :param path: Explicitly permitted list GET endpoint.
        :param query: Fixed authorized filters; limit and offset are owned here.
        :yields: Guarded object lists in response order.
        :raises DefectDojoClientError: Missing or inconsistent page evidence.
        """
        if query is not None and (type(query) is not dict or {"limit", "offset"} & query.keys()):
            raise DefectDojoClientError("invalid_query", "local_failure")
        try:
            self._begin("GET", path, {} if query is None else query)
            filters = {} if query is None else query.copy()
            filters["limit"] = str(_PAGE_SIZE)
            count = None
            seen = 0
            for _ in range(self._max_pages):
                if self._scope is None:
                    payload = self.get(path, query=dict(filters, offset=str(seen)))
                else:
                    self._scope.check()
                    _, payload = self._request("GET", path, dict(filters, offset=str(seen)))
                if not {"count", "next", "previous", "results"} <= payload.keys():
                    raise DefectDojoClientError("invalid_pagination", "read_failure")
                total, results, link = payload["count"], payload["results"], payload["next"]
                if (type(total) is not int or not 0 <= total <= self._max_pages * _PAGE_SIZE
                        or (count is not None and total != count)
                        or type(results) is not list or len(results) > _PAGE_SIZE
                        or any(type(item) is not dict for item in results)):
                    raise DefectDojoClientError("invalid_pagination", "read_failure")
                count = total
                seen += len(results)
                if seen > count or (link is None and seen != count):
                    raise DefectDojoClientError("invalid_pagination", "read_failure")
                if link is not None:
                    if len(results) != _PAGE_SIZE or seen >= count:
                        raise DefectDojoClientError("invalid_pagination", "read_failure")
                    self._next(link, path, dict(filters, offset=str(seen)))
                yield results
                if link is None:
                    return
            raise DefectDojoClientError("pagination_limit", "read_failure")
        finally:
            self._end()
