"""Validate version-three discovery phase evidence without filesystem effects.

ADR-129 binds one original attempt to a prepared immutable inventory digest.
Only the coordinated store can verify actual publication or no-effect.
"""

from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _digest

_FIELDS = {"prepared_inventory_sha256", "publication", "inventory_sha256", "disposition"}


class DiscoveryEvidenceError(ApplicationError):
    """Indicate invalid or inconsistent discovery attempt evidence."""


def unresolved_discovery_evidence(prepared_sha256: str | None = None) -> dict:
    """Construct unresolved intent, optionally with a prepared digest.

    :param prepared_sha256: Independently calculated candidate inventory digest.
    :returns: Fresh evidence declaration, not verified publication.
    """
    if prepared_sha256 is not None:
        _digest(prepared_sha256)
    return {"prepared_inventory_sha256": prepared_sha256, "publication": "unresolved",
            "inventory_sha256": None, "disposition": None}


def validate_discovery_evidence(event: dict) -> None:
    """Validate closed evidence shape and state/disposition consistency.

    :param event: One decoded checkpoint event.
    :raises DiscoveryEvidenceError: Invalid declaration.
    """
    state, evidence = event["state"], event["discovery_evidence"]
    if state == "pending":
        if evidence is not None:
            raise DiscoveryEvidenceError("pending discovery has attempt evidence")
        return
    if state == "skipped" or type(evidence) is not dict or evidence.keys() != _FIELDS:
        raise DiscoveryEvidenceError("invalid discovery evidence")
    prepared = evidence["prepared_inventory_sha256"]
    if prepared is not None:
        _digest(prepared)
    publication, digest, disposition = (evidence[name] for name in
                                        ("publication", "inventory_sha256", "disposition"))
    if state in ("running", "indeterminate"):
        if publication != "unresolved" or digest is not None or disposition is not None:
            raise DiscoveryEvidenceError("unresolved discovery claims an outcome")
    elif publication == "published":
        _digest(digest)
        if (digest != prepared or disposition not in ("complete", "partial", "failed")
                or (state == "success") != (disposition == "complete")):
            raise DiscoveryEvidenceError("inconsistent published discovery evidence")
    elif (publication != "no_effect" or state != "failed" or digest is not None
          or disposition is not None):
        raise DiscoveryEvidenceError("invalid discovery no-effect evidence")


def validate_discovery_step(previous: dict, event: dict, attempts: set[str]) -> None:
    """Validate append-only attempt transitions and preserve the prepared digest.

    :param previous: Prior validated event.
    :param event: Proposed validated event.
    :param attempts: Replay-local set of already allocated attempt UUIDs.
    :raises DiscoveryEvidenceError: Prohibited or inconsistent transition.
    """
    before, after, reason = previous["state"], event["state"], event["reason"]
    evidence = event["discovery_evidence"]
    if before in ("pending", "failed") and after == "running":
        if (reason != "started" or event["attempt_id"] in attempts
                or evidence["prepared_inventory_sha256"] is not None):
            raise DiscoveryEvidenceError("invalid discovery start")
        attempts.add(event["attempt_id"])
        return
    if before not in ("running", "indeterminate") or event["attempt_id"] != previous["attempt_id"]:
        raise DiscoveryEvidenceError("invalid discovery attempt transition")
    old = previous["discovery_evidence"]
    if before == "running" and after == "running":
        if (reason != "prepared" or old["prepared_inventory_sha256"] is not None
                or evidence["prepared_inventory_sha256"] is None):
            raise DiscoveryEvidenceError("invalid discovery preparation")
        return
    if evidence["prepared_inventory_sha256"] != old["prepared_inventory_sha256"]:
        raise DiscoveryEvidenceError("prepared inventory digest changed")
    if before == "running":
        allowed = {"success": ("confirmed",), "failed": ("definite_failure",),
                   "indeterminate": ("uncertain_local_publication", "abandoned_local_unknown")}
    else:
        allowed = {"success": ("reconciled_success",),
                   "failed": ("reconciled_failure", "reconciled_no_effect")}
    if reason not in allowed.get(after, ()):
        raise DiscoveryEvidenceError("invalid discovery transition")
    if (reason == "reconciled_no_effect" and evidence["publication"] != "no_effect"
            or reason == "reconciled_failure" and evidence["publication"] != "published"):
        raise DiscoveryEvidenceError("invalid discovery reconciliation reason")
