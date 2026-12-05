"""Observe exact DefectDojo import effects without writing remote or local state.

ADR-133 requires independent original completion evidence in addition to
read-only native Test, history and finding observations. History alone
does not attest deduplication or prove absence of an effect.
"""

from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.adapters.defectdojo_client import AcceptedSubmission
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.adapters.defectdojo_lookup import _name, _native
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan, _TYPES
from noctis_lorica.checkpoint import Checkpoint
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment


class ImportEvidenceError(ApplicationError):
    """Indicate contradictory or unsupported import evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class ImportCompletion:
    """Carry a selected projection of independently retained completion evidence.

    This is not a provider response or proof of authenticity. A trusted
    verifier must establish the actual retained response, original request
    and artifact, complete pre-submission history and native relationships.
    The original checkpoint digest here selects the exact current unresolved
    record; the verifier must correlate its original attempt, not infer that
    a response was captured after the checkpoint became indeterminate.
    """

    checkpoint_sha256: str
    artifact_sha256: str
    build_id: str
    deduplication_complete: bool
    deduplication_execution_mode: str
    product_type_id: int
    product_id: int
    engagement_id: int
    test: int
    test_id: int
    scan_type: str
    history_id: int
    prior_history_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True, repr=False)
class ImportObservation:
    """Return an assessment and fixed reason without raw remote evidence.

    Uncertain never includes new native bindings or remote operation ID.
    Only a separately authorized caller may publish a confirmed assessment.
    """

    assessment: RemoteAssessment
    reason: str


def _uncertain(reason: str) -> ImportObservation:
    """Return a fixed non-reflecting unresolved result."""
    return ImportObservation(RemoteAssessment("uncertain"), reason)


def _history(pages, *, test_id: int, attempt: str, operation: str):
    """Exhaust bounded history pages and identify one exact attempt.

    Preserve all native history IDs for comparison with independently
    retained pre-submission evidence. A matching row is activity only.
    Reject duplicate IDs, multiple matching builds, wrong Test, malformed
    fields or a contradictory matching operation. No-match is not no-effect.

    :param pages: Scoped transport's complete bounded history iterator.
    :param test_id: Independently selected native Test.
    :param attempt: Exact original build_id.
    :param operation: Expected import or reimport.
    :returns: All native IDs and optional matching history/affected IDs.
    """
    ids, match = set(), None
    for page in pages:
        for row in page:
            identity = _native(row.get("id"))
            if identity in ids or _native(row.get("test")) != test_id:
                raise ImportEvidenceError("inconsistent history identity")
            ids.add(identity)
            build = _name(row.get("build_id"))
            kind = row.get("type")
            if kind not in ("import", "reimport"):
                raise ImportEvidenceError("unsupported history operation")
            affected = row.get("findings_affected")
            if type(affected) is not list:
                raise ImportEvidenceError("invalid affected finding evidence")
            values = tuple(_native(item) for item in affected)
            if len(set(values)) != len(values):
                raise ImportEvidenceError("duplicate affected finding")
            if build == attempt:
                if match is not None or kind != operation:
                    raise ImportEvidenceError("ambiguous attempt history")
                match = identity, frozenset(values)
    return frozenset(ids), match


def _findings(pages, *, test_id: int) -> frozenset[int]:
    """Exhaust scoped finding observations, preserving identity not disposition.

    Check the observed disposition vocabulary for shape only. Do not infer
    remediation, require unchanged analyst disposition, or write any flags.
    The selected history's affected IDs must be observed in this Test;
    unsupported cross-Test or missing relationships fail closed.
    """
    ids = set()
    for page in pages:
        for row in page:
            identity = _native(row.get("id"))
            if (identity in ids or _native(row.get("test")) != test_id
                    or any(type(row.get(field)) is not bool for field in (
                        "active", "duplicate", "false_p", "is_mitigated",
                        "out_of_scope", "risk_accepted", "verified"))):
                raise ImportEvidenceError("inconsistent finding evidence")
            ids.add(identity)
    return frozenset(ids)


class ImportReconciler:
    """Compose exact read-only reconciliation with existing Test bindings.

    Caller holds project then stream locks throughout the observation and
    any later separately governed publication. This boundary cannot attest
    lock ownership, external fencing, current artifact integrity or actual
    response authenticity. No callback may mutate state; all must be
    independently trusted, bounded and local.
    """

    def __init__(self, bindings: TestBindings) -> None:
        """Retain the configured same-storage Test binding boundary.

        :param bindings: Trusted existing TestBindings composition.
        :raises ImportEvidenceError: Invalid composition.
        """
        if type(bindings) is not TestBindings:
            raise ImportEvidenceError("invalid reconciliation composition")
        self._bindings = bindings

    def _selected(self, plan, checkpoint, states, native):
        """Validate current parent, exact stream slot and native reservations."""
        b = self._bindings
        work, event = plan.work, checkpoint.current
        with b._products._writer.transaction() as transaction:
            selected = b._current(transaction, plan, states)
            if selected is None:
                return None
            record, product, context, existing = selected
            for parent in (product, context):
                reservations = transaction.snapshot.consumer_reservations(
                    work.instance_id, parent.kind, parent.native_id)
                if (len(reservations) != 1 or reservations[0].historical
                        or reservations[0].record != record or reservations[0].value != parent):
                    return None
            original = event["bindings"]
            candidate = ConsumerBinding(work.instance_id, "stream", str(native),
                                        plan.stream.scanner_instance_id, plan.stream.analyzer_id)
            if (original["project"] != product.native_id or original["context"] != context.native_id
                    or original["stream"] not in (None, str(native))):
                return None
            reservations = transaction.snapshot.consumer_reservations(
                work.instance_id, "stream", str(native))
            if existing is None:
                if original["stream"] is not None or reservations:
                    return None
            elif (existing != candidate or len(reservations) != 1 or reservations[0].historical
                  or reservations[0].record != record or reservations[0].value != existing):
                return None
            if original["stream"] is None and not b._new_allowed(plan, record):
                return None
            return selected

    @staticmethod
    def _completion(evidence, checkpoint, plan, selected, native, ids, history_id):
        """Require exact explicit completion projection and new history identity.

        No proof is inferred from the history record itself. Require a
        complete independently retained history baseline with exactly one
        new ID; additional unexplained or missing history fails closed.
        """
        if type(evidence) is not ImportCompletion:
            return False
        event = checkpoint.current
        _, product, context, _ = selected
        prior = evidence.prior_history_ids
        if type(prior) is not tuple:
            return False
        prior_set = frozenset(_native(item) for item in prior)
        return (len(prior_set) == len(prior) and history_id not in prior_set
                and ids == prior_set | {history_id}
                and (event["bindings"]["stream"] is not None or not prior_set)
                and evidence.checkpoint_sha256 == checkpoint.sha256
                and evidence.artifact_sha256 == event["generation"]["artifact_sha256"]
                and evidence.build_id == event["attempt_id"]
                and evidence.deduplication_complete is True
                and evidence.deduplication_execution_mode in ("sync", "async_wait")
                and _native(evidence.product_type_id) == plan.product_type_id
                and _native(evidence.product_id) == int(product.native_id)
                and _native(evidence.engagement_id) == int(context.native_id)
                and _native(evidence.test) == native and _native(evidence.test_id) == native
                and evidence.scan_type == "SARIF" and _native(evidence.history_id) == history_id)

    def observe_locked(
        self, plan: TestPlan, checkpoint: Checkpoint, *, test_id: int, test_type_id: int,
        authorize: Callable, verify_completion: Callable, completion: ImportCompletion | None = None,
        known_credentials: tuple[str, ...] = (),
    ) -> ImportObservation:
        """Observe an exact indeterminate SARIF attempt without any writes.

        Require original durable checkpoint, exact generation and individual
        analyzer artifact, resolved native parents, independent current scope
        and native Test identity, separately authorized GETs and bounded
        complete history/finding observations. Initial imports require the
        original title/build identity and no conflicting stream reservation;
        recurring imports use the original native Test regardless of title
        or its current build_id. Even consistent history/findings cannot
        establish completion without a verified retained explicit indicator.
        No-effect is never returned by this boundary.

        :param plan: Current exact stream plan with complete trusted inventory.
        :param checkpoint: Original observed indeterminate consumer checkpoint.
        :param test_id: Independently selected native Test ID, not title.
        :param test_type_id: Independently selected instance-specific parser Type ID.
        :param authorize: Independent current exact authority receiving plan,
            checkpoint, Test ID and Type ID; establishes original artifact
            integrity, candidate native identity, visibility and read scope.
        :param verify_completion: Independent evidence authenticator receiving
            plan, checkpoint and retained completion projection; establishes
            exact original request/artifact, response, and history baseline.
        :param completion: Optional independently retained completion projection.
        :param known_credentials: Already-known checkpoint disclosure guard values.
        :returns: Confirmed assessment or unresolved fixed reason.
        """
        b = self._bindings
        try:
            if type(plan) is not TestPlan or type(checkpoint) is not Checkpoint:
                return _uncertain("checkpoint_unverified")
            native, type_id = _native(test_id), _native(test_type_id)
            key, event = checkpoint.key, checkpoint.current
            if (checkpoint.state != "indeterminate" or key.operation != "consume_sarif"
                    or key.phase != "consume" or key.deployment_id != plan.work.deployment_id
                    or key.project_id != plan.stream.project_id
                    or key.instance_id != plan.stream.consumer_instance_id
                    or key.scanner_instance_id != plan.stream.scanner_instance_id
                    or key.analyzer_id != plan.stream.analyzer_id
                    or event["generation"]["artifact_path"] != f"sarif/{key.analyzer_id}.sarif"
                    or b._store.load(key, known_credentials=known_credentials) != checkpoint
                    or authorize(plan, checkpoint, native, type_id) is not True):
                return _uncertain("checkpoint_unverified")
            states = b._states(plan)
            selected = self._selected(plan, checkpoint, states, native)
            if selected is None:
                return _uncertain("scope_unverified")
            b._verify_parents(plan, selected)
            p, work = b._products, plan.work
            path = f"tests/{native}/"
            row = p._client(work, "GET", path).get(path)
            initial = event["bindings"]["stream"] is None
            title = _name(row.get("title"))
            if (_native(row.get("id")) != native or _native(row.get("engagement")) != int(selected[2].native_id)
                    or _native(row.get("test_type")) != type_id
                    or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                    or row.get("scan_type") != "SARIF"
                    or (initial and (title != plan.title or row.get("build_id") != event["attempt_id"]))):
                return _uncertain("test_identity_unverified")
            filters = {"test": str(native)}
            history = p._client(work, "GET", "test_imports/", filters)
            ids, match = _history(history.pages("test_imports/", query=filters),
                                  test_id=native, attempt=event["attempt_id"],
                                  operation="import" if initial else "reimport")
            findings = p._client(work, "GET", "findings/", filters)
            observed = _findings(findings.pages("findings/", query=filters), test_id=native)
            if match is None:
                return _uncertain("matching_history_absent")
            history_id, affected = match
            if (not affected <= observed
                    or event["remote_operation_id"] not in (None, str(history_id))):
                return _uncertain("inconsistent_import_evidence")
            if (not self._completion(completion, checkpoint, plan, selected, native, ids, history_id)
                    or verify_completion(plan, checkpoint, completion) is not True):
                return _uncertain("history_seen_completion_unverified")
            if (b._states(plan) != states or self._selected(plan, checkpoint, states, native) != selected
                    or b._store.load(key, known_credentials=known_credentials) != checkpoint
                    or authorize(plan, checkpoint, native, type_id) is not True
                    or verify_completion(plan, checkpoint, completion) is not True):
                return _uncertain("scope_or_evidence_changed")
            return ImportObservation(RemoteAssessment(
                "confirmed", (selected[1].native_id, selected[2].native_id, str(native)),
                str(history_id)), "completion_verified")
        except Exception:
            return _uncertain("remote_evidence_unverified")

    def observe_initial_locked(
        self, plan: TestPlan, running: Checkpoint, *, submission: AcceptedSubmission,
        artifact_sha256: str, observed_version: str, test_type_id: int,
        authorize: Callable, verify_submission: Callable,
        known_credentials: tuple[str, ...] = (),
    ) -> ImportObservation:
        """Confirm an exact live initial import without writing state.

        The caller holds project then stream coordination. The trusted
        authenticator must establish that submission is the actual retained
        response to the single authorized request of the exact selected
        artifact, with verified pre-submission empty occupancy and no
        competing external writer. This method cannot establish those facts
        from a constructed acceptance object or matching digest alone.

        :param plan: Exact authorized stream plan and trusted inventory.
        :param running: Exact durable running initial consumer checkpoint.
        :param submission: Actual retained scoped transport acceptance.
        :param artifact_sha256: Independently selected original artifact digest.
        :param observed_version: Independently observed installed version.
        :param test_type_id: Independently selected native parser Type ID.
        :param authorize: Current exact authority receiving plan, checkpoint,
            candidate Test ID and Type ID.
        :param verify_submission: Independent authenticator receiving plan,
            checkpoint, submission and artifact digest; establishes original
            request, response, source and prior empty occupancy.
        :param known_credentials: Already-known disclosure guard values.
        :returns: Confirmed assessment or uncertainty; never no-effect.
        """
        b = self._bindings
        try:
            if (type(plan) is not TestPlan or type(running) is not Checkpoint
                    or type(submission) is not AcceptedSubmission
                    or type(submission.status) is not int or submission.status != 201
                    or type(submission.payload) is not dict
                    or type(observed_version) is not str or observed_version != "3.5.400"):
                return _uncertain("initial_acceptance_unverified")
            key, event = running.key, running.current
            original = event["bindings"]
            if (running.state != "running" or key.operation != "consume_sarif"
                    or key.phase != "consume" or key.deployment_id != plan.work.deployment_id
                    or key.project_id != plan.stream.project_id
                    or key.instance_id != plan.stream.consumer_instance_id
                    or key.scanner_instance_id != plan.stream.scanner_instance_id
                    or key.analyzer_id != plan.stream.analyzer_id
                    or original["stream"] is not None
                    or event["remote_operation_id"] is not None
                    or event["generation"]["artifact_path"] != f"sarif/{key.analyzer_id}.sarif"
                    or type(artifact_sha256) is not str
                    or artifact_sha256 != event["generation"]["artifact_sha256"]
                    or b._store.load(key, known_credentials=known_credentials) != running):
                return _uncertain("checkpoint_unverified")
            type_id = _native(test_type_id)
            payload = submission.payload
            guard_nonsecret_json(payload, known_credentials=known_credentials)
            # Snapshot only the fields needed for semantic confirmation.
            names = ("build_id", "deduplication_complete", "deduplication_execution_mode",
                     "product_type_id", "product_id", "engagement_id", "test", "test_id",
                     "scan_type")
            projection = {name: payload[name] for name in names}
            native = _native(projection["test_id"])
            if (projection["build_id"] != event["attempt_id"]
                    or projection["deduplication_complete"] is not True
                    or projection["deduplication_execution_mode"] != "sync"
                    or projection["scan_type"] != "SARIF"
                    or _native(projection["test"]) != native
                    or _native(projection["product_type_id"]) != plan.product_type_id
                    or str(_native(projection["product_id"])) != original["project"]
                    or str(_native(projection["engagement_id"])) != original["context"]
                    or authorize(plan, running, native, type_id) is not True
                    or verify_submission(plan, running, submission, artifact_sha256) is not True):
                return _uncertain("initial_acceptance_unverified")
            states = b._states(plan)
            selected = self._selected(plan, running, states, native)
            if selected is None or selected[3] is not None:
                return _uncertain("scope_unverified")
            b._verify_parents(plan, selected)
            p, work = b._products, plan.work
            path = f"tests/{native}/"
            row = p._client(work, "GET", path).get(path)
            if (_native(row.get("id")) != native
                    or _native(row.get("engagement")) != int(selected[2].native_id)
                    or _native(row.get("test_type")) != type_id
                    or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                    or row.get("scan_type") != "SARIF"
                    or _name(row.get("title")) != plan.title
                    or row.get("build_id") != event["attempt_id"]):
                return _uncertain("test_identity_unverified")
            filters = {"test": str(native)}
            history = p._client(work, "GET", "test_imports/", filters)
            ids, match = _history(history.pages("test_imports/", query=filters),
                                  test_id=native, attempt=event["attempt_id"], operation="import")
            if match is None or ids != {match[0]}:
                return _uncertain("initial_history_unverified")
            findings = p._client(work, "GET", "findings/", filters)
            observed = _findings(findings.pages("findings/", query=filters), test_id=native)
            history_id, affected = match
            if not affected <= observed:
                return _uncertain("inconsistent_import_evidence")
            if (authorize(plan, running, native, type_id) is not True
                    or verify_submission(plan, running, submission, artifact_sha256) is not True
                    or submission.payload is not payload
                    or any(type(payload.get(name)) is not type(value) or payload[name] != value
                           for name, value in projection.items())
                    or b._states(plan) != states
                    or self._selected(plan, running, states, native) != selected
                    or b._store.load(key, known_credentials=known_credentials) != running):
                return _uncertain("scope_or_evidence_changed")
            return ImportObservation(RemoteAssessment(
                "confirmed", (selected[1].native_id, selected[2].native_id, str(native)),
                str(history_id)), "completion_verified")
        except Exception:
            return _uncertain("remote_evidence_unverified")

    def observe_recurring_locked(
        self, plan: TestPlan, running: Checkpoint, *, submission: AcceptedSubmission,
        artifact_sha256: str, observed_version: str, test_type_id: int,
        prior_history_ids: frozenset[int],
        authorize: Callable, verify_submission: Callable,
        known_credentials: tuple[str, ...] = (),
    ) -> ImportObservation:
        """Confirm an exact live recurring reimport without writing state.

        The caller holds project then stream coordination. The trusted
        authenticator must establish that submission is the actual retained
        response to the single authorized request of the exact selected
        artifact, with verified complete pre-submission history and no
        competing external writer. This method cannot establish those facts
        from a constructed acceptance object or matching digest alone.

        :param plan: Exact authorized stream plan and trusted inventory.
        :param running: Exact durable running recurring consumer checkpoint.
        :param submission: Actual retained scoped transport acceptance.
        :param artifact_sha256: Independently selected original artifact digest.
        :param observed_version: Independently observed installed version.
        :param test_type_id: Independently selected native parser Type ID.
        :param prior_history_ids: Complete independently retained prior Test history IDs.
        :param authorize: Current exact authority receiving plan, checkpoint,
            candidate Test ID and Type ID.
        :param verify_submission: Independent authenticator receiving plan,
            checkpoint, submission and artifact digest; establishes original
            request, response, source and prior complete history.
        :param known_credentials: Already-known disclosure guard values.
        :returns: Confirmed assessment or uncertainty; never no-effect.
        """
        b = self._bindings
        try:
            if (type(plan) is not TestPlan or type(running) is not Checkpoint
                    or type(submission) is not AcceptedSubmission
                    or type(submission.status) is not int or submission.status != 201
                    or type(submission.payload) is not dict
                    or type(observed_version) is not str or observed_version != "3.5.400"):
                return _uncertain("recurring_acceptance_unverified")
            key, event = running.key, running.current
            original = event["bindings"]
            if (running.state != "running" or key.operation != "consume_sarif"
                    or key.phase != "consume" or key.deployment_id != plan.work.deployment_id
                    or key.project_id != plan.stream.project_id
                    or key.instance_id != plan.stream.consumer_instance_id
                    or key.scanner_instance_id != plan.stream.scanner_instance_id
                    or key.analyzer_id != plan.stream.analyzer_id
                    or original["stream"] is None
                    or event["remote_operation_id"] is not None
                    or event["generation"]["artifact_path"] != f"sarif/{key.analyzer_id}.sarif"
                    or type(artifact_sha256) is not str
                    or artifact_sha256 != event["generation"]["artifact_sha256"]
                    or b._store.load(key, known_credentials=known_credentials) != running):
                return _uncertain("checkpoint_unverified")
            type_id = _native(test_type_id)
            payload = submission.payload
            guard_nonsecret_json(payload, known_credentials=known_credentials)
            # Snapshot only the fields needed for semantic confirmation.
            names = ("build_id", "deduplication_complete", "deduplication_execution_mode",
                     "product_type_id", "product_id", "engagement_id", "test", "test_id",
                     "scan_type")
            projection = {name: payload[name] for name in names}
            native = _native(projection["test_id"])
            if (projection["build_id"] != event["attempt_id"]
                    or projection["deduplication_complete"] is not True
                    or projection["deduplication_execution_mode"] != "async_wait"
                    or str(native) != original["stream"]
                    or type(prior_history_ids) is not frozenset or not prior_history_ids
                    or any(_native(item) != item for item in prior_history_ids)
                    or projection["scan_type"] != "SARIF"
                    or _native(projection["test"]) != native
                    or _native(projection["product_type_id"]) != plan.product_type_id
                    or str(_native(projection["product_id"])) != original["project"]
                    or str(_native(projection["engagement_id"])) != original["context"]
                    or authorize(plan, running, native, type_id) is not True
                    or verify_submission(plan, running, submission, artifact_sha256) is not True):
                return _uncertain("initial_acceptance_unverified")
            states = b._states(plan)
            selected = self._selected(plan, running, states, native)
            if selected is None or selected[3] is None:
                return _uncertain("scope_unverified")
            b._verify_parents(plan, selected)
            p, work = b._products, plan.work
            path = f"tests/{native}/"
            row = p._client(work, "GET", path).get(path)
            _name(row.get("title"))
            if (_native(row.get("id")) != native
                    or _native(row.get("engagement")) != int(selected[2].native_id)
                    or _native(row.get("test_type")) != type_id
                    or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                    or row.get("scan_type") != "SARIF"):
                return _uncertain("test_identity_unverified")
            filters = {"test": str(native)}
            history = p._client(work, "GET", "test_imports/", filters)
            ids, match = _history(history.pages("test_imports/", query=filters),
                                  test_id=native, attempt=event["attempt_id"], operation="reimport")
            if (match is None or match[0] in prior_history_ids
                    or ids != prior_history_ids | {match[0]}):
                return _uncertain("recurring_history_unverified")
            findings = p._client(work, "GET", "findings/", filters)
            observed = _findings(findings.pages("findings/", query=filters), test_id=native)
            history_id, affected = match
            if not affected <= observed:
                return _uncertain("inconsistent_import_evidence")
            if (authorize(plan, running, native, type_id) is not True
                    or verify_submission(plan, running, submission, artifact_sha256) is not True
                    or submission.payload is not payload
                    or any(type(payload.get(name)) is not type(value) or payload[name] != value
                           for name, value in projection.items())
                    or b._states(plan) != states
                    or self._selected(plan, running, states, native) != selected
                    or b._store.load(key, known_credentials=known_credentials) != running):
                return _uncertain("scope_or_evidence_changed")
            return ImportObservation(RemoteAssessment(
                "confirmed", (selected[1].native_id, selected[2].native_id, str(native)),
                str(history_id)), "completion_verified")
        except Exception:
            return _uncertain("remote_evidence_unverified")
