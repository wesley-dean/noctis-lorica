"""Define the negotiated, bounded discovery page evidence contract (ADR-084)."""

from dataclasses import dataclass

from noctis_lorica.plugin_protocol import ProtocolValidationError

PAGE_EVIDENCE_CAPABILITY = "discovery_pages_v1"
PAGE_EVIDENCE_VERSION = "pages-v1"
MAX_PAGES = 1000
REASONS = frozenset({
    "completed", "authentication_failed", "rate_limited", "pagination_failed",
    "pagination_limit", "transport_failed", "observation_failed",
})


@dataclass(frozen=True, slots=True)
class PageObservation:
    """Describe one inventory page, not a repository or a remote snapshot."""

    number: int
    outcome: str
    rows: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class PageEvidence:
    """Retain authentication and ordered repository-enumeration evidence."""

    authentication: str
    enumeration: str
    reason: str
    pages: tuple[PageObservation, ...]


def parse_page_evidence(value: object, *, outcome: str, records: int) -> PageEvidence:
    """Validate the closed evidence shape against the correlated discovery result.

    :param value: Decoded negotiated page evidence.
    :param outcome: Validated discovery outcome (success or partial).
    :param records: Number of normalized returned repository rows.
    :returns: Immutable bounded evidence, not proof of remote completeness.
    :raises ProtocolValidationError: Invalid or inconsistent page evidence.
    """
    if type(value) is not dict or value.keys() != {"authentication", "enumeration", "reason", "pages"}:
        raise ProtocolValidationError("invalid discovery page evidence")
    auth, enumeration, reason, pages = (value[key] for key in
                                        ("authentication", "enumeration", "reason", "pages"))
    if (auth not in ("verified", "failed") or enumeration not in ("complete", "incomplete", "not_started")
            or type(reason) is not str or reason not in REASONS
            or type(pages) is not list or len(pages) > MAX_PAGES + 1):
        raise ProtocolValidationError("invalid discovery page evidence")
    if (outcome not in ("success", "partial") or
            (outcome == "success") != (reason == "completed") or
            (outcome == "success" and (auth != "verified" or enumeration != "complete"))
            or (auth == "failed" and (enumeration != "not_started" or pages or records))
            or (enumeration == "not_started" and (pages or records))
            or (enumeration == "complete" and not pages)):
        raise ProtocolValidationError("inconsistent discovery page evidence")
    parsed = []
    total = 0
    for number, page in enumerate(pages, 1):
        if type(page) is not dict or page.keys() != {"number", "outcome", "rows", "reason"}:
            raise ProtocolValidationError("invalid discovery page")
        state, rows, why = page["outcome"], page["rows"], page["reason"]
        if (type(page["number"]) is not int or page["number"] != number
                or state not in ("received", "failed", "not_attempted")
                or type(why) is not str or why not in REASONS):
            raise ProtocolValidationError("invalid discovery page")
        if state == "received":
            if (number > MAX_PAGES or type(rows) is not int or not 0 <= rows <= 10000
                    or why != "completed"):
                raise ProtocolValidationError("invalid received discovery page")
            total += rows
        elif (number != len(pages) or rows is not None or enumeration != "incomplete"
              or why == "completed" or why != reason
              or (state == "not_attempted") != (why == "pagination_limit")):
            raise ProtocolValidationError("invalid incomplete discovery page")
        parsed.append(PageObservation(number, state, rows, why))
    if records > total or (outcome == "success" and records != total):
        raise ProtocolValidationError("inconsistent discovery row counts")
    return PageEvidence(auth, enumeration, reason, tuple(parsed))
