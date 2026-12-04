"""Capture safe repository-list page evidence without exposing vendor payloads."""

from collections.abc import Iterator

from noctis_lorica.adapters.rest_transport import RestClientError
from noctis_lorica.errors import ApplicationError
from noctis_lorica.page_coverage import MAX_PAGES


def classify(error: ApplicationError) -> str:
    """Map only known adapter failures to fixed non-reflecting evidence codes.

    :param error: Local adapter exception, never reflected in the response.
    :returns: Normalized failure reason.
    """
    if isinstance(error, RestClientError):
        code = str(error)
        if code in ("rate_limited", "pagination_limit"):
            return code
        if code in ("invalid_pagination", "invalid_page", "unexpected_pagination"):
            return "pagination_failed"
        if code in ("unauthenticated", "forbidden", "identity_mismatch", "credential_unavailable"):
            return "authentication_failed"
        return "transport_failed"
    return "observation_failed"


class PageTrace:
    """Own one attempt-local inventory enumeration trace, not branch page data."""

    def __init__(self) -> None:
        """Initialize a trace before authentication or enumeration."""
        self.authentication = "failed"
        self.enumeration = "not_started"
        self.reason = "authentication_failed"
        self.records = []

    def note(self, error: ApplicationError) -> None:
        """Record a safe reason for incomplete observation.

        :param error: Local fixed-category adapter failure.
        """
        self.reason = classify(error)

    def pages(self, iterator: Iterator[list[dict]]) -> Iterator[list[dict]]:
        """Record received pages and the first unsuccessful next-page position.

        Normal exhaustion alone establishes completed enumeration. Abandonment
        while processing a received page leaves enumeration incomplete.

        :param iterator: Already bounded repository listing iterator.
        :yields: Validated transport page for normalization.
        :raises ApplicationError: Underlying enumeration failure.
        """
        self.enumeration = "incomplete"
        try:
            for number, page in enumerate(iterator, 1):
                if number > MAX_PAGES:
                    raise ApplicationError("inventory page bound exceeded")
                self.records.append({"number": number, "outcome": "received",
                                     "rows": len(page), "reason": "completed"})
                yield page
        except ApplicationError as error:
            self.note(error)
            self.records.append({
                "number": len(self.records) + 1,
                "outcome": "not_attempted" if self.reason == "pagination_limit" else "failed",
                "rows": None, "reason": self.reason,
            })
            raise
        else:
            self.enumeration = "complete"

    def evidence(self, outcome: str) -> dict:
        """Project only fixed status, sequential page positions and row counts.

        :param outcome: Final adapter outcome.
        :returns: Negotiated normalized evidence object.
        """
        return {
            "authentication": self.authentication, "enumeration": self.enumeration,
            "reason": "completed" if outcome == "success" else self.reason,
            "pages": [dict(item) for item in self.records],
        }
