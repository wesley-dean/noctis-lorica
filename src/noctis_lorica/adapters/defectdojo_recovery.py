"""Resolve exact indeterminate SARIF attempts under project and stream locks.

ADR-134 composes read-only evidence, native registry publication and the
existing checkpoint/order boundaries. No remote mutation or retry is
available. External evidence authenticity and quiescence remain independent.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace

from noctis_lorica.adapters.defectdojo_lookup import _name, _native
from noctis_lorica.adapters.defectdojo_reconciliation import (
    ImportCompletion, ImportReconciler, _history,
)
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan, _TYPES
from noctis_lorica.checkpoint import Checkpoint, CheckpointKey, advance_checkpoint
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteOperation


class ImportRecoveryError(ApplicationError):
    """Indicate unavailable or uncertain local recovery publication."""


@dataclass(frozen=True, slots=True, repr=False)
class ImportRecoveryResult:
    """Return the exact observed or published checkpoint and fixed reason."""

    checkpoint: Checkpoint
    reason: str


class ImportRecovery:
    """Compose exact original evidence with durable consumer recovery.

    Use the existing RemoteOperation store, stream lock and ordering
    boundary. The project lock is acquired first. No registry or run
    allocation lock spans remote I/O. Callbacks must be trusted, bounded,
    local and nonmutating, including under registry coordination.
    """

    def __init__(self, bindings: TestBindings, remote: RemoteOperation) -> None:
        """Require same-storage trusted components.

        :param bindings: Existing native Test binding boundary.
        :param remote: Existing durable remote operation coordinator.
        :raises ImportRecoveryError: Invalid composition.
        """
        if (type(bindings) is not TestBindings or type(remote) is not RemoteOperation
                or bindings._products._identity != remote._store._identity
                or bindings._store._mode != remote._store._mode):
            raise ImportRecoveryError("invalid recovery composition")
        self._bindings = bindings
        self._remote = remote
        self._observer = ImportReconciler(bindings)

    def _pointer(self, checkpoint, known_credentials):
        """Read exact unresolved ordering pointer without admitting new work.

        A missing pointer is not evidence of no submission. Preserve the
        existing high-water mark and original scan reservation. No recovery
        bypass for stale or equal completed delivery is offered.
        """
        ordering = self._remote._ordering
        _, value = ordering._record(checkpoint.key)
        if value is None:
            return None
        sequence = ordering._sequence(checkpoint, known_credentials=known_credentials)
        if (value["intent"] != {"key": asdict(checkpoint.key),
                                "attempt_id": checkpoint.current["attempt_id"],
                                "sequence": sequence}
                or sequence <= value["confirmed"]):
            return None
        return value

    def _current(self, plan, checkpoint, pointer, authorize, quiescent,
                 test_id, test_type_id, known_credentials):
        """Recheck exact durable attempt, ordering, authority and quiescence."""
        return (self._remote._store.load(checkpoint.key, known_credentials=known_credentials) == checkpoint
                and self._bindings._store.load(checkpoint.key, known_credentials=known_credentials) == checkpoint
                and self._pointer(checkpoint, known_credentials) == pointer
                and authorize(plan, checkpoint, test_id, test_type_id) is True
                and quiescent(plan, checkpoint) is True)

    def _no_effect_scope(self, plan, checkpoint, test_id, test_type_id):
        """Corroborate original native scope without claiming absence proves no effect.

        Initial no-effect requires no published stream binding or occupied
        candidate title. Recurring no-effect requires the exact bound
        Test and complete history without the original attempt. Independent
        conclusive evidence is required in addition to these observations.
        """
        b = self._bindings
        event = checkpoint.current
        states = b._states(plan)
        selected = b._snapshot(plan, states)
        if selected is None:
            return None
        record, product, context, existing = selected
        original = event["bindings"]
        if (original["project"] != product.native_id or original["context"] != context.native_id
                or event["remote_operation_id"] is not None):
            return None
        with b._products._writer.transaction() as transaction:
            if b._current(transaction, plan, states) != selected:
                return None
            for parent in (product, context):
                matches = transaction.snapshot.consumer_reservations(
                    plan.work.instance_id, parent.kind, parent.native_id)
                if (len(matches) != 1 or matches[0].historical
                        or matches[0].record != record or matches[0].value != parent):
                    return None
        if original["stream"] is None:
            if (test_id is not None or test_type_id is not None or existing is not None
                    or not b._new_allowed(plan, record)
                    or b.resolve_locked(plan).status != "missing"):
                return None
        else:
            native, parser = _native(test_id), _native(test_type_id)
            if (original["stream"] != str(native)
                    or self._observer._selected(plan, checkpoint, states, native) != selected):
                return None
            b._verify_parents(plan, selected)
            p, work = b._products, plan.work
            path = f"tests/{native}/"
            row = p._client(work, "GET", path).get(path)
            _name(row.get("title"))
            if (_native(row.get("id")) != native
                    or _native(row.get("engagement")) != int(context.native_id)
                    or _native(row.get("test_type")) != parser
                    or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                    or row.get("scan_type") != "SARIF"):
                return None
            filters = {"test": str(native)}
            client = p._client(work, "GET", "test_imports/", filters)
            _, match = _history(client.pages("test_imports/", query=filters),
                                test_id=native, attempt=event["attempt_id"], operation="reimport")
            if match is not None:
                return None
        if b._states(plan) != states or b._snapshot(plan, states) != selected:
            return None
        return states, selected

    def _publish_binding(self, plan, checkpoint, states, selected, assessment,
                         authorize, quiescent, test_id, test_type_id):
        """Append only a missing initial binding under fresh registry authority.

        The observer already verified actual completion and exact native
        identity. Recheck the exact record and all reservations locally.
        A failed or uncertain publication must never be repeated here.
        """
        b = self._bindings
        work = plan.work
        record, product, context, existing = selected
        candidate = ConsumerBinding(work.instance_id, "stream", str(test_id),
                                    plan.stream.scanner_instance_id, plan.stream.analyzer_id)
        if assessment.bindings != (product.native_id, context.native_id, candidate.native_id):
            return None
        with b._products._writer.transaction() as transaction:
            if (b._current(transaction, plan, states) != selected
                    or authorize(plan, checkpoint, test_id, test_type_id) is not True
                    or quiescent(plan, checkpoint) is not True):
                return None
            for parent in (product, context):
                matches = transaction.snapshot.consumer_reservations(
                    work.instance_id, parent.kind, parent.native_id)
                if (len(matches) != 1 or matches[0].historical
                        or matches[0].record != record or matches[0].value != parent):
                    return None
            matches = transaction.snapshot.consumer_reservations(
                work.instance_id, "stream", candidate.native_id)
            if existing is None:
                if (checkpoint.current["bindings"]["stream"] is not None or matches
                        or not b._new_allowed(plan, record)):
                    return None
                expected = replace(record, consumer_bindings=record.consumer_bindings + (candidate,))
                transaction.update(record, expected)
            else:
                if (existing != candidate or len(matches) != 1 or matches[0].historical
                        or matches[0].record != record or matches[0].value != candidate):
                    return None
                expected = record
        return expected, product, context, candidate

    def reconcile(
        self, plan: TestPlan, key: CheckpointKey, *, expected_sha256: str,
        authorize: Callable, quiescent: Callable, test_id: int | None,
        test_type_id: int | None, verify_completion: Callable,
        completion: ImportCompletion | None = None, verify_no_effect: Callable | None = None,
        known_credentials: tuple[str, ...] = (),
    ) -> ImportRecoveryResult:
        """Resolve only an explicitly selected indeterminate import attempt.

        Supply either retained completion evidence for read-only observation,
        or a separate conclusive no-effect verifier; never both. No-effect
        requires independent proof of absence of every relevant original
        effect, including no later completion. A missing list row, rejected
        HTTP response, clock or lock observation alone is insufficient.
        Initial no-effect selects neither Test nor Type; recurring no-effect
        selects the original Test and independently established Type.
        In both paths retain the original attempt, generation and ordering
        pointer. The next normal admission resolves that pointer from the
        terminal checkpoint; no new admission or retry is performed here.

        :param plan: Current exact stream and trusted complete inventory.
        :param key: Exact original consumer checkpoint key.
        :param expected_sha256: Independently observed unresolved digest.
        :param authorize: Current exact artifact/destination authority receiving
            plan, checkpoint, selected Test ID and Type ID (possibly None).
        :param quiescent: Independent former-owner verifier receiving plan and checkpoint.
        :param test_id: Independently selected native Test, or None for initial no-effect.
        :param test_type_id: Independent native parser Type, or None for initial no-effect.
        :param verify_completion: Independent authenticator for retained completion.
        :param completion: Optional retained explicit completion projection.
        :param verify_no_effect: Independent conclusive evidence verifier receiving
            plan, checkpoint, Test ID and Type ID; not a history-absence check.
        :param known_credentials: Already-known checkpoint disclosure values.
        :returns: Actual checkpoint and fixed result reason.
        :raises ImportRecoveryError: Invalid selection or uncertain local state.
        """
        b, remote = self._bindings, self._remote
        try:
            if (type(plan) is not TestPlan or type(key) is not CheckpointKey
                    or key.operation != "consume_sarif" or key.phase != "consume"
                    or key.deployment_id != plan.work.deployment_id
                    or key.project_id != plan.stream.project_id
                    or key.instance_id != plan.stream.consumer_instance_id
                    or key.scanner_instance_id != plan.stream.scanner_instance_id
                    or key.analyzer_id != plan.stream.analyzer_id
                    or (verify_no_effect is not None and completion is not None)):
                raise ImportRecoveryError("invalid recovery selection")
            with b.project_lock(plan):
                with remote._coordinator.acquire(remote._lock(key), timeout_seconds=remote._timeout):
                    current = remote._store.load(key, known_credentials=known_credentials)
                    if (current.state != "indeterminate" or current.sha256 != expected_sha256
                            or current.current["generation"]["artifact_path"] != f"sarif/{key.analyzer_id}.sarif"):
                        raise ImportRecoveryError("exact indeterminate attempt required")
                    pointer = self._pointer(current, known_credentials)
                    if pointer is None:
                        return ImportRecoveryResult(current, "ordering_unverified")
                    def permitted():
                        """Recheck all independent exact-attempt guards under both locks."""
                        return self._current(plan, current, pointer, authorize, quiescent,
                                             test_id, test_type_id, known_credentials)
                    try:
                        if not permitted():
                            return ImportRecoveryResult(current, "recovery_authority_unverified")
                        if verify_no_effect is not None:
                            if verify_no_effect(plan, current, test_id, test_type_id) is not True:
                                return ImportRecoveryResult(current, "no_effect_unverified")
                            scope = self._no_effect_scope(plan, current, test_id, test_type_id)
                            if scope is None or not permitted():
                                return ImportRecoveryResult(current, "no_effect_unverified")
                            states, selected = scope
                            if (verify_no_effect(plan, current, test_id, test_type_id) is not True
                                    or b._states(plan) != states or b._snapshot(plan, states) != selected):
                                return ImportRecoveryResult(current, "no_effect_unverified")
                            event = dict(current.current, state="failed", reason="reconciled_no_effect",
                                         timestamp=remote._clock())
                            assessment = None
                        else:
                            observed = self._observer.observe_locked(
                                plan, current, test_id=test_id, test_type_id=test_type_id,
                                authorize=authorize, verify_completion=verify_completion,
                                completion=completion, known_credentials=known_credentials)
                            assessment = observed.assessment
                            if assessment.outcome != "confirmed":
                                return ImportRecoveryResult(current, observed.reason)
                            states = b._states(plan)
                            selected = self._observer._selected(plan, current, states, test_id)
                            if selected is None or not permitted():
                                return ImportRecoveryResult(current, "scope_or_evidence_changed")
                            event = dict(current.current, state="success", reason="reconciled_success",
                                         timestamp=remote._clock(), remote_operation_id=assessment.remote_operation_id,
                                         bindings=dict(zip(("project", "context", "stream"), assessment.bindings,
                                                           strict=True)))
                        advance_checkpoint(current, event, known_credentials=known_credentials)
                    except Exception:
                        return ImportRecoveryResult(current, "recovery_evidence_unverified")

                    # Local publication is a separate failure boundary. Never
                    # automatically repeat a possibly completed registry or checkpoint write.
                    if assessment is not None:
                        if not permitted() or verify_completion(plan, current, completion) is not True:
                            return ImportRecoveryResult(current, "scope_or_evidence_changed")
                        expected = self._publish_binding(plan, current, states, selected, assessment,
                                                         authorize, quiescent, test_id, test_type_id)
                        if (expected is None or b._states(plan) != states
                                or self._observer._selected(plan, current, states, test_id) != expected
                                or not permitted() or verify_completion(plan, current, completion) is not True):
                            return ImportRecoveryResult(current, "scope_or_evidence_changed")
                    elif (not permitted() or b._states(plan) != states
                          or b._snapshot(plan, states) != selected
                          or verify_no_effect(plan, current, test_id, test_type_id) is not True):
                        return ImportRecoveryResult(current, "no_effect_unverified")
                    result = remote._store.update(key, expected_sha256=current.sha256, event=event,
                                                  known_credentials=known_credentials)
                    if remote._store.load(key, known_credentials=known_credentials) != result:
                        raise ImportRecoveryError("recovery readback differs")
            return ImportRecoveryResult(result, result.current["reason"])
        except Exception:
            raise ImportRecoveryError("import recovery blocked or incomplete; inspect durable state") from None
