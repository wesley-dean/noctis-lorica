"""Read-only, attempt-scoped Gitea REST transport under ADR-078."""

import re
from collections.abc import Iterator

from noctis_lorica.adapters.rest_transport import ReadOnlyRestClient, RestClientError, validate_rest_settings

_LOGIN = r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}"
_PAGE_SIZE = 50


class GiteaClientError(RestClientError):
    """Report a fixed Gitea integration failure code."""


def validate_gitea_settings(value: object) -> None:
    """Validate the closed Gitea settings without inferring endpoint authority.

    :param value: Decoded integration configuration.
    :raises GiteaClientError: Invalid settings.
    """
    validate_rest_settings(value, login_pattern=_LOGIN, error=GiteaClientError)


class GiteaClient(ReadOnlyRestClient):
    """Use Gitea token authentication and bounded page/limit pagination.

    The caller authorizes the exact account, endpoints and routes. This
    client neither establishes remote permission scope nor normalizes rows.
    """

    __slots__ = ()
    _error = GiteaClientError
    _authorization_scheme = "token"
    _validate_settings = staticmethod(validate_gitea_settings)

    def pages(self, path: str, *, query: dict[str, str] | None = None) -> Iterator[list[dict]]:
        """Yield bounded pages and require consistent completion evidence.

        Use the documented page and limit parameters, with a fixed requested
        limit of 50. Validate sequential next links before yielding. If the
        total count is present, require a consistent count and agreement
        with next links; without a count, require a final empty page rather
        than assuming a server-capped short page means completion. A missing
        next link alone is not sufficient without count or an empty page.
        No retries, arbitrary links, impersonation or changed filters.

        :param path: Explicit literal API-relative list endpoint.
        :param query: Fixed nonsecret query filters.
        :yields: Raw guarded page of objects, not normalized observations.
        :raises GiteaClientError: Malformed, inconsistent or incomplete paging.
        """
        if not self._verified:
            raise GiteaClientError("identity_unverified")
        filters = {} if query is None else query.copy() if type(query) is dict else None
        if filters is None or any(key in filters for key in ("page", "limit", "per_page", "sudo")):
            raise GiteaClientError("invalid_request_query")
        filters["limit"] = str(_PAGE_SIZE)
        observed, total = 0, None
        for page in range(1, self._max_pages + 1):
            payload, headers = self._read(path, dict(filters, page=str(page)))
            if type(payload) is not list or len(payload) > _PAGE_SIZE or any(type(item) is not dict for item in payload):
                raise GiteaClientError("invalid_page")
            more = self._next(headers.get("link"), path, filters, page)
            count = headers.get("x-total-count")
            if count is not None:
                if not re.fullmatch(r"[0-9]{1,12}", count):
                    raise GiteaClientError("invalid_pagination")
                count = int(count)
            if page == 1:
                total = count
            elif total != count:
                raise GiteaClientError("invalid_pagination")
            observed += len(payload)
            if (not payload and more) or (total is not None and (
                    observed > total or more != (observed < total) or (not payload and observed < total))):
                raise GiteaClientError("invalid_pagination")
            yield payload
            if (total is not None and observed == total) or not payload:
                return
        raise GiteaClientError("pagination_limit")
