"""Build bounded, nonsecret historical run summaries without authorizing work.

ADR-156 composes ADR-142 original evidence and ADR-101 aggregation. The
independently selected expected work is distinct from observed checkpoints.
Neither an inspection result nor a retry hint is an execution grant.
"""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.checkpoint_store import _scope
from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.outcome_aggregation import (
    ExpectedWork, UnresolvedOutcome, WorkHistory, WorkKey, aggregate_outcomes,
)
from noctis_lorica.resume_evidence import MAX_REFERENCES, ResumeEvidence, verify_resume_evidence
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.storage_preflight import StorageIdentity

MAX_SUMMARY_BYTES = 32 * 1024 * 1024
_STATES = ("missing", "pending", "running", "success", "failed", "skipped", "indeterminate")
_EXCLUSIONS = frozenset(("policy_excluded", "not_applicable"))


class RunSummaryError(ApplicationError):
    """Indicate rejected, unavailable or inconsistent historical summary evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class SummaryExpectation:
    """Identify exact independently expected work and optional exclusion reason.

    An exclusion is an independently established historical policy decision,
    never an inference from an absent file or a skipped checkpoint.
    """

    key: CheckpointKey
    required: bool
    exclusion: str | None = None

    def __post_init__(self):
        """Reject ambiguous obligation declarations."""
        if (type(self.key) is not CheckpointKey or type(self.required) is not bool
                or (self.required and self.exclusion is not None)
                or (not self.required and self.exclusion not in _EXCLUSIONS)):
            raise RunSummaryError("invalid summary expectation")


@dataclass(frozen=True, slots=True, repr=False)
class RunSummary:
    """Retain a bounded canonical diagnostic projection, not original raw evidence."""

    record: bytes

    def document(self) -> dict:
        """Return a detached versioned summary projection."""
        return json.loads(self.record)


def _counts(rows, field, values=None):
    """Count explicit observed categories, preserving zero only for known categories."""
    observed = Counter(row[field] for row in rows)
    return {value: observed[value] for value in (sorted(observed) if values is None else values)}


def _inventory_view(inventory):
    """Project actual original discovery coverage without source or credential references.

    New registration provenance is not persisted in the version-one
    inventory. Availability is not a registration event count.
    """
    if inventory is None:
        return None
    document = inventory.document()
    coverage = []
    ordinals = Counter()
    grouped = {}
    for row in document["coverage"]:
        key = (row["instance_id"], row["account_id"])
        ordinals[key] += 1
        page = row["page_evidence"]
        coverage.append({"instance_id": key[0], "account_id": key[1],
                         "namespace_ordinal": ordinals[key], "status": row["status"],
                         "reason": row["reason"], "admitted_observations": row["admitted"],
                         "exclusions": row["exclusions"], "error_codes": row["error_codes"],
                         "authentication": None if page is None else page["authentication"],
                         "enumeration": None if page is None else page["enumeration"],
                         "page_count": None if page is None else len(page["pages"])})
        grouped.setdefault(key, []).append(coverage[-1])
    accounts = []
    for key in ordinals:
        rows = grouped[key]
        counts = _counts(rows, "status", ("complete", "complete_empty", "excluded", "partial", "failed", "missing"))
        accounts.append({"instance_id": key[0], "account_id": key[1], "namespace_count": len(rows),
                         "coverage_counts": counts,
                         "complete": not any(counts[name] for name in ("partial", "failed", "missing"))})
    availability = [{"project_id": row["project_id"], "availability": row["status"],
                     "eligible": False} for row in document["availability"]]
    eligible = {row["project_id"] for row in document["eligible"]}
    for row in availability:
        row["eligible"] = row["project_id"] in eligible
    return {"run_id": inventory.run_id, "attempt_id": inventory.attempt_id,
            "inventory_sha256": inventory.sha256, "disposition": document["disposition"],
            "consolidation_complete": document["consolidation_complete"],
            "accounts": accounts, "coverage": coverage,
            "admitted_observations": sum(row["admitted_observations"] for row in coverage),
            "eligible_projects": len(eligible),
            "availability_counts": _counts(availability, "availability", ("observed", "unknown")),
            "new_registrations": None, "projects": availability,
            "exclusions": document["exclusions"], "failures": document["failures"]}


def _scan_view(evidence):
    """Project expected analyzer coverage without findings or artifact contents."""
    if evidence is None:
        return None
    observed = {row["analyzer_id"]: row for row in evidence["analyzers"]}
    analyzers = []
    for analyzer in evidence["expected_analyzers"]:
        row = observed.get(analyzer)
        analyzers.append({"analyzer_id": analyzer, "status": "unknown" if row is None else row["status"],
                          "reason": "missing_evidence" if row is None else row["reason"],
                          "sarif_supported": None if row is None else row["sarif_supported"],
                          "individual_artifact_recorded": None if row is None else row["artifact"] is not None})
    return {"publication": evidence["publication"], "execution": evidence["execution"],
            "outcome": evidence["outcome"], "prepared_manifest_sha256": evidence["prepared_manifest_sha256"],
            "analyzers": analyzers, "coverage_counts": _counts(analyzers, "status")}


def _event_view(event, key):
    """Retain exact attempt identity and fixed transition history, omitting native IDs."""
    generation = event["generation"]
    result = {"state": event["state"], "reason": event["reason"], "timestamp": event["timestamp"],
              "attempt_id": event["attempt_id"],
              "generation": None if generation is None else {
                  name: generation[name] for name in ("run_id", "generation_id", "manifest_sha256")}}
    if key.scan:
        result["scan"] = _scan_view(event.get("scan_evidence"))
    if key.phase == "discovery" and key.operation == "phase":
        evidence = event.get("discovery_evidence")
        result["discovery"] = None if evidence is None else {
            name: evidence[name] for name in ("publication", "prepared_inventory_sha256",
                                             "inventory_sha256", "disposition")}
    if key.remote:
        bindings = event["bindings"]
        result["delivery"] = {"artifact_sha256": None if generation is None else generation["artifact_sha256"],
            "product_binding_recorded": None if bindings is None else bindings["project"] is not None,
            "engagement_binding_recorded": None if bindings is None else bindings["context"] is not None,
            "stream_binding_recorded": None if bindings is None else bindings["stream"] is not None,
            "remote_operation_recorded": event["remote_operation_id"] is not None,
            "provisioning_outcome": None}
    return result


def _retry_context(checkpoint, expectation, verified):
    """Describe conservative inspection guidance, never permission to retry."""
    if not verified:
        return "verify_expected_scope"
    if checkpoint is None:
        return "expected_exclusion" if not expectation.required else "verify_missing_state"
    state = checkpoint.state
    if state == "success":
        return "confirmed_no_repeat"
    if state in ("running", "indeterminate"):
        return "reconciliation_required"
    if state == "skipped":
        return "expected_exclusion" if not expectation.required else "review_unexpected_skip"
    if state == "pending":
        return "explicit_admission_required" if expectation.required else "expected_exclusion"
    current = checkpoint.current
    evidence = current.get("scan_evidence") or current.get("discovery_evidence")
    if ((evidence is not None and evidence["publication"] == "no_effect")
            or current["reason"] == "reconciled_no_effect"):
        return "explicit_known_no_effect_review"
    return "review_failure_evidence"


def _outcome(event, *, excluded):
    """Map recorded states to conservative aggregation without inferring containment."""
    state = event["state"]
    if state == "success":
        return ProcessingOutcome.COMPLETE
    if state == "skipped":
        return ProcessingOutcome.EXPECTED_EXCLUSION if excluded else ProcessingOutcome.AUTHORIZATION_DENIED
    if state in ("pending", "running", "indeterminate"):
        return UnresolvedOutcome(state)
    # A failed historical checkpoint establishes incompleteness, not
    # independence or containment for any subsequent operation.
    return ProcessingOutcome.UNKNOWN_INTEGRITY


def _work_key(key):
    """Derive a stable opaque exact obligation identity without displaying raw data."""
    return WorkKey(key.deployment_id, key.run_id, key.phase, _hash(_canonical(asdict(key))))


def _work_scope(key):
    """Map exact checkpoint identity to the existing aggregation scope category."""
    if key.remote:
        return WorkScope.IMPORT
    if key.scan:
        return WorkScope.PROJECT
    if key.phase == "discovery":
        return WorkScope.ACCOUNT
    return WorkScope.DEPLOYMENT


def _projection(evidence, expected, *, verified):
    """Produce a closed summary from already verified immutable observations."""
    if type(evidence) is not ResumeEvidence or type(verified) is not bool:
        raise RunSummaryError("invalid summary evidence")
    header = evidence.header
    original = header.document()
    planned = {}
    for item in expected:
        if type(item) is not SummaryExpectation or item.key in planned:
            raise RunSummaryError("duplicate or invalid expected summary work")
        _scope(item.key, header, original)
        planned[item.key] = item
    observed = {}
    for checkpoint in evidence.checkpoints:
        if type(checkpoint) is not Checkpoint or checkpoint.key in observed:
            raise RunSummaryError("duplicate or invalid observed checkpoint")
        _scope(checkpoint.key, header, original)
        if checkpoint.header_sha256 != header.sha256:
            raise RunSummaryError("observed summary header differs")
        observed[checkpoint.key] = checkpoint
    # Preserve unexpected observed records rather than dropping them or
    # allowing them to prove expected coverage. Exclusion cannot erase an
    # earlier admitted attempt, even one whose current result is success.
    if set(observed) - set(planned):
        verified = False
    if "discovery" in original["phases"]:
        discovery = CheckpointKey(header.deployment_id, header.run_id, "discovery", "phase")
        if discovery not in planned or not planned[discovery].required:
            verified = False
    for key, item in planned.items():
        checkpoint = observed.get(key)
        if not item.required and checkpoint is not None and checkpoint.state not in ("pending", "skipped"):
            verified = False
    expected_keys = frozenset(planned)
    for key in observed:
        if key not in planned:
            planned[key] = SummaryExpectation(key, True)
    if len(planned) > MAX_REFERENCES:
        raise RunSummaryError("summary work limit exceeded")

    works, histories, rows = [], [], []
    for key, item in planned.items():
        checkpoint = observed.get(key)
        excluded = verified and not item.required
        work = ExpectedWork(_work_key(key), _work_scope(key), not excluded)
        works.append(work)
        events = [] if checkpoint is None else checkpoint.document()["history"]
        if excluded and (checkpoint is None or checkpoint.state in ("pending", "skipped")):
            histories.append(WorkHistory(work.key, (ProcessingOutcome.EXPECTED_EXCLUSION,)))
        elif events:
            histories.append(WorkHistory(work.key, tuple(_outcome(event, excluded=excluded)
                                                         for event in events)))
        rows.append({"key": asdict(key), "expected": key in expected_keys,
                     "required": item.required, "exclusion": item.exclusion,
                     "state": "missing" if checkpoint is None else checkpoint.state,
                     "checkpoint_sha256": None if checkpoint is None else checkpoint.sha256,
                     "retry_context": _retry_context(checkpoint, item, verified),
                     "attempt_count": len({event["attempt_id"] for event in events if event["attempt_id"] is not None}),
                     "history": [_event_view(event, key) for event in events]})
    aggregate = aggregate_outcomes(deployment_id=header.deployment_id, run_id=header.run_id,
                                   expected=tuple(works), histories=tuple(histories), plan_verified=verified)
    for row, unit in zip(rows, aggregate.units):
        row["failed"] = unit.failed
    inventory = _inventory_view(evidence.inventory)
    # A selected incomplete discovery remains visible in the combined
    # operational result, even for a separately selected downstream run.
    discovery_complete = inventory is not None and inventory["disposition"] == "complete"
    status = str(aggregate.status) if discovery_complete else "failure"
    scan_rows = [row for row in rows if row["key"]["phase"] == "scan" and row["key"]["operation"] != "phase"]
    delivery_rows = [row for row in rows if row["key"]["phase"] == "consume" and row["key"]["operation"] != "phase"]
    return {"schema_version": 1, "run_id": header.run_id, "header_sha256": header.sha256,
            "phases": original["phases"], "status": status, "checkpoint_status": str(aggregate.status),
            "plan_verified": verified, "discovery_complete": discovery_complete, "discovery": inventory,
            "historical_inventories": [{"run_id": item.run_id, "attempt_id": item.attempt_id,
                                       "inventory_sha256": item.sha256,
                                       "disposition": item.document()["disposition"]}
                                      for item in evidence.inventories],
            "checkpoint_counts": _counts(rows, "state", _STATES),
            "scan_checkpoint_counts": _counts(scan_rows, "state", _STATES),
            "delivery_checkpoint_counts": _counts(delivery_rows, "state", _STATES),
            "operations": rows}


def inspect_run_summary(
    identity: StorageIdentity, run_id: str, *, header_sha256: str,
    expected: tuple[SummaryExpectation, ...], verify_plan: Callable[[ResumeEvidence, tuple], bool],
    historical_headers: dict[str, str], inventory_attempt_id: str | None,
    authorize_run, authorize_inventory, authorize_generation, integrity_verified, quiescent,
    validate_plugin_settings=None, known_credentials: tuple[str, ...] = (),
) -> RunSummary:
    """Observe original evidence and produce a safe structured execution summary.

    Observed checkpoint inventory is not expected work. Supply independently
    retained exact expectations; a false plan verifier permits observation
    with failed/unknown coverage, never success. Missing selected required
    records remain explicit. ADR-142 still requires its managed discovery
    checkpoint and original evidence; corrupt or unsafe records fail closed.

    :param identity: Independently observed protected storage.
    :param run_id: Explicit original run UUID.
    :param header_sha256: Independently retained original header digest.
    :param expected: Complete independently selected exact work declarations.
    :param verify_plan: Independent current coverage corroboration against original evidence.
    :param historical_headers: Exact independently selected other run digests.
    :param inventory_attempt_id: Explicit original inventory attempt for downstream-only run.
    :param authorize_run: Independent whole-run read authority.
    :param authorize_inventory: Independent exact inventory read authority.
    :param authorize_generation: Independent exact generation read authority.
    :param integrity_verified: Current independent shared integrity check.
    :param quiescent: Current independent writer and retention protection.
    :param validate_plugin_settings: Trusted original settings schema validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Immutable safe version-one summary, no execution or recovery authority.
    :raises RunSummaryError: Unavailable or inconsistent selected evidence.
    """
    try:
        if (type(expected) is not tuple or len(expected) > MAX_REFERENCES or not callable(verify_plan)
                or any(type(item) is not SummaryExpectation for item in expected)
                or len({item.key for item in expected}) != len(expected)):
            raise RunSummaryError("invalid expected summary plan")
        evidence = verify_resume_evidence(
            identity, run_id, header_sha256=header_sha256, expected_keys=(),
            historical_headers=historical_headers, inventory_attempt_id=inventory_attempt_id,
            authorize_run=authorize_run, authorize_inventory=authorize_inventory,
            authorize_generation=authorize_generation, integrity_verified=integrity_verified,
            quiescent=quiescent, validate_plugin_settings=validate_plugin_settings,
            known_credentials=known_credentials)
        verified = verify_plan(evidence, expected) is True
        document = _projection(evidence, expected, verified=verified)
        guard_nonsecret_json(document, known_credentials=known_credentials)
        record = _canonical(document)
        if len(record) > MAX_SUMMARY_BYTES:
            raise RunSummaryError("summary size limit exceeded")
        if (authorize_run(evidence.header) is not True or integrity_verified() is not True
                or quiescent() is not True or (verify_plan(evidence, expected) is True) != verified):
            raise RunSummaryError("summary read authority changed")
        return RunSummary(record)
    except Exception:
        raise RunSummaryError("original run summary unavailable or inconsistent") from None
