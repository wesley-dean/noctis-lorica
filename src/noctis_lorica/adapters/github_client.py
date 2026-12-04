"""Read-only, attempt-scoped GitHub REST client under ADR-076 and ADR-078."""

from collections.abc import Iterator

from noctis_lorica.adapters.rest_transport import ReadOnlyRestClient, RestClientError, validate_rest_settings

_LOGIN = r"[A-Za-z0-9][A-Za-z0-9-]{0,99}"


class GitHubClientError(RestClientError):
    """Report a fixed GitHub integration failure code."""


def validate_github_settings(value: object) -> None:
    """Validate the closed GitHub settings using its canonical login grammar.

    :param value: Decoded integration configuration.
    :raises GitHubClientError: Invalid settings.
    """
    validate_rest_settings(value, login_pattern=_LOGIN, error=GitHubClientError)


class GitHubClient(ReadOnlyRestClient):
    """Use GitHub-specific authentication and Link pagination on shared HTTPS."""

    __slots__ = ()
    _error = GitHubClientError
    _authorization_scheme = "Bearer"
    _accept = "application/vnd.github+json"
    _content_types = ("application/json", "application/vnd.github+json")
    _validate_settings = staticmethod(validate_github_settings)

    @staticmethod
    def _extra_headers() -> dict[str, str]:
        """Pin the existing GitHub REST API version."""
        return {"X-GitHub-Api-Version": "2022-11-28"}

    def pages(self, path: str, *, query: dict[str, str] | None = None) -> Iterator[list[dict]]:
        """Yield validated pages; only normal exhaustion indicates complete paging.

        :param path: Literal API-relative list endpoint.
        :param query: Fixed nonsecret filters; page and per_page are owned here.
        :yields: One bounded list of raw guarded objects, not normalized observations.
        :raises GitHubClientError: Invalid response, paging failure or bound exceeded.
        """
        if not self._verified:
            raise GitHubClientError("identity_unverified")
        filters = {} if query is None else query.copy() if type(query) is dict else None
        if filters is None or "page" in filters or "per_page" in filters:
            raise GitHubClientError("invalid_request_query")
        filters["per_page"] = "100"
        for page in range(1, self._max_pages + 1):
            payload, headers = self._read(path, dict(filters, page=str(page)))
            if type(payload) is not list or len(payload) > 100 or any(type(item) is not dict for item in payload):
                raise GitHubClientError("invalid_page")
            more = self._next(headers.get("link"), path, filters, page)
            yield payload
            if not more:
                return
        raise GitHubClientError("pagination_limit")
