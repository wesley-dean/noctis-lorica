"""Compose a single authorized recurring DefectDojo reimport under ADR-140."""

from collections.abc import Callable

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_lookup import _name, _native
from noctis_lorica.adapters.defectdojo_policy import map_import_policy
from noctis_lorica.adapters.defectdojo_reconciliation import ImportReconciler, _history
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan, _TYPES
from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.remote_operation import RemoteAssessment, RemoteOperation
from noctis_lorica.scan_manifest import GenerationIdentity


class RecurringImportError(ApplicationError):
    """Indicate blocked or incomplete recurring import with fixed diagnostics."""


class RecurringImporter:
    """Compose exact local intent, scoped transport and independent confirmation."""

    def __init__(self, bindings: TestBindings, remote: RemoteOperation) -> None:
        """Require independently configured same-storage trusted components.

        :param bindings: Existing native Test binding boundary.
        :param remote: Durable remote operation coordinator.
        """
        if (type(bindings) is not TestBindings or type(remote) is not RemoteOperation
                or bindings._products._identity != remote._store._identity
                or bindings._store._mode != remote._store._mode):
            raise RecurringImportError("invalid recurring import composition")
        self._bindings = bindings
        self._remote = remote
        self._observer = ImportReconciler(bindings)

    def _scope(self, plan, states):
        """Read sole active parent reservations and the exact current bound slot."""
        b = self._bindings
        with b._products._writer.transaction() as transaction:
            selected = b._current(transaction, plan, states)
            if selected is None or selected[3] is None:
                return None
            record, product, context, binding = selected
            for parent in (product, context, binding):
                matches = transaction.snapshot.consumer_reservations(
                    plan.work.instance_id, parent.kind, parent.native_id)
                if (len(matches) != 1 or matches[0].historical
                        or matches[0].record != record or matches[0].value != parent):
                    return None
            return selected

    def execute(
        self, plan: TestPlan, key: CheckpointKey, *, expected_sha256: str,
        settings: object, selected: SelectedSarif, generation: GenerationIdentity,
        observed_version: str, test_type_id: int, authorize: Callable, freshness: Callable,
        authorize_candidate: Callable, verify_submission: Callable, retry: bool = False,
        known_credentials: tuple[str, ...] = (),
    ) -> Checkpoint:
        """Submit and confirm one exact recurring import, or retain uncertainty.

        Callbacks must be trusted, bounded and nonmutating. Authority must
        establish the independently selected original publication, source,
        current configuration and exact destination scope, including external
        fencing. Freshness remains independent of stream order admission.
        The submission authenticator must establish the actual request,
        response and complete prior history; the supplied receipt alone
        is not proof. No caller-selected mutation or assessment is accepted.

        :param plan: Exact stream plan and trusted complete title inventory.
        :param key: Existing exact consume_sarif checkpoint key.
        :param expected_sha256: Independently observed checkpoint digest.
        :param settings: Current independently selected vendor settings.
        :param selected: Trusted original individual SARIF selector output.
        :param generation: Independently selected original generation.
        :param observed_version: Independently observed installed version.
        :param test_type_id: Independently selected instance-specific parser Type.
        :param authorize: Current authority receiving plan, running, selected.
        :param freshness: Independent freshness receiving plan, running, selected.
        :param authorize_candidate: Current authority receiving plan, running,
            candidate Test ID and parser Type ID.
        :param verify_submission: Independent authenticator receiving plan,
            running, actual acceptance, original selected artifact and prior history IDs.
        :param retry: Explicit selection of a previously failed checkpoint.
        :param known_credentials: Already-known checkpoint disclosure values.
        :returns: Actual durable outcome, not necessarily success.
        :raises RecurringImportError: Blocked or incomplete operation.
        """
        b, remote = self._bindings, self._remote
        try:
            if (type(plan) is not TestPlan or type(key) is not CheckpointKey
                    or type(generation) is not GenerationIdentity
                    or (key.phase, key.operation) != ("consume", "consume_sarif")
                    or key.deployment_id != plan.work.deployment_id
                    or generation.deployment_id != key.deployment_id
                    or (key.instance_id, key.project_id, key.scanner_instance_id, key.analyzer_id)
                    != (plan.stream.consumer_instance_id, plan.stream.project_id,
                        plan.stream.scanner_instance_id, plan.stream.analyzer_id)
                    or type(retry) is not bool
                    or not all(callable(fn) for fn in (authorize, freshness, authorize_candidate,
                                                       verify_submission))):
                raise RecurringImportError("invalid recurring import scope")
            _native(test_type_id)
            configuration = parse_defectdojo_settings(settings)
            if configuration["product_type"] != plan.product_type_name:
                raise RecurringImportError("configured Product Type mismatch")
            policy = map_import_policy(configuration, selected, stream=plan.stream,
                                       generation=generation, observed_version=observed_version,
                                       recurring=True)
            evidence = {"run_id": generation.run_id, "generation_id": generation.generation_id,
                        "manifest_sha256": selected.manifest_sha256, "artifact_path": selected.path,
                        "artifact_sha256": selected.sha256}
            with b.project_lock(plan):
                states = b._states(plan)
                bound = self._scope(plan, states)
                if bound is None:
                    raise RecurringImportError("recurring import scope unavailable")
                record, product, context, binding = bound
                native = _native(int(binding.native_id))
                if str(native) != binding.native_id:
                    raise RecurringImportError("invalid native Test identity")
                _native(int(product.native_id))
                _native(int(context.native_id))
                if (str(int(product.native_id)) != product.native_id
                        or str(int(context.native_id)) != context.native_id
                        or states[1]["intent"]["payload"]["name"] != configuration["engagement"]):
                    raise RecurringImportError("recurring native context mismatch")
                native_bindings = {"project": product.native_id, "context": context.native_id,
                                   "stream": binding.native_id}
                prior = None
                receipt = None
                existing = remote._store.load(key, known_credentials=known_credentials)
                if existing.sha256 != expected_sha256:
                    raise RecurringImportError("checkpoint changed")
                if existing.state == "success":
                    if (existing.current["generation"] == evidence
                            and existing.current["bindings"] == native_bindings
                            and authorize(plan, existing, selected) is True):
                        return existing
                    raise RecurringImportError("completed checkpoint scope mismatch")

                def current(running):
                    """Recheck exact local scope, original intent and independent authority."""
                    return (running.current["generation"] == evidence
                            and running.current["bindings"] == native_bindings
                            and b._store.load(key, known_credentials=known_credentials) == running
                            and b._states(plan) == states and self._scope(plan, states) == bound
                            and authorize(plan, running, selected) is True)

                def baseline(running):
                    """Read exact native parents, bound Test and complete prior history."""
                    if not current(running) or authorize_candidate(plan, running, native, test_type_id) is not True:
                        return None
                    b._verify_parents(plan, bound)
                    path = f"tests/{native}/"
                    row = b._products._client(plan.work, "GET", path).get(path)
                    _name(row.get("title"))
                    if (_native(row.get("id")) != native
                            or _native(row.get("engagement")) != int(context.native_id)
                            or _native(row.get("test_type")) != test_type_id
                            or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                            or row.get("scan_type") != "SARIF"):
                        return None
                    filters = {"test": str(native)}
                    client = b._products._client(plan.work, "GET", "test_imports/", filters)
                    ids, match = _history(client.pages("test_imports/", query=filters),
                                          test_id=native, attempt=running.current["attempt_id"],
                                          operation="reimport")
                    if not ids or match is not None or not current(running):
                        return None
                    return ids

                def permit(running):
                    """Retain complete scoped prior history before stream admission."""
                    nonlocal prior
                    prior = baseline(running)
                    return prior is not None

                def fresh(running):
                    """Require independent exact generation freshness."""
                    return freshness(plan, running, selected) is True

                def invoke(running):
                    """Submit once to the unchanged exact bound Test."""
                    nonlocal receipt
                    if prior is None or baseline(running) != prior or not current(running):
                        raise RecurringImportError("recurring submission authority changed")
                    fields = dict(policy, test=native, build_id=running.current["attempt_id"],
                                  deduplication_execution_mode="async_wait")
                    client = b._products._submission_client(
                        plan.work, configuration["reimport_path"], fields, selected=selected,
                        stream=plan.stream, generation=generation, running=running,
                        observed_version=observed_version, recurring=True, prior_history_ids=prior)
                    if (client._settings != configuration or not current(running)
                            or freshness(plan, running, selected) is not True):
                        raise RecurringImportError("recurring submission configuration changed")
                    receipt = client.submit_sarif(selected, stream=plan.stream, generation=generation,
                                                  running=running, observed_version=observed_version,
                                                  recurring=True)
                    return receipt

                def verify(running, submission):
                    """Confirm exact new history and unchanged native binding without writes."""
                    if submission is not receipt or prior is None or not current(running):
                        return RemoteAssessment("uncertain")

                    def authenticate(p, checkpoint, actual, digest):
                        """Bind verification to the actual receipt, original bytes and prior history."""
                        return (actual is receipt and checkpoint == running and digest == selected.sha256
                                and verify_submission(p, checkpoint, actual, selected, prior) is True)

                    def candidate(p, checkpoint, test, parser):
                        """Require unchanged exact bound identity and current independent authority."""
                        return (test == native and current(checkpoint)
                                and authorize_candidate(p, checkpoint, test, parser) is True)

                    observation = self._observer.observe_recurring_locked(
                        plan, running, submission=submission, artifact_sha256=selected.sha256,
                        observed_version=observed_version, test_type_id=test_type_id,
                        prior_history_ids=prior, authorize=candidate, verify_submission=authenticate,
                        known_credentials=known_credentials)
                    assessment = observation.assessment
                    if (assessment.outcome != "confirmed" or not current(running)
                            or assessment.bindings != (product.native_id, context.native_id, binding.native_id)):
                        return RemoteAssessment("uncertain")
                    return assessment

                return remote.execute(
                    key, expected_sha256=expected_sha256, generation=evidence,
                    bindings=native_bindings, authorize=permit, freshness=fresh,
                    invoke=invoke, verify=verify, retry=retry, known_credentials=known_credentials)
        except (ApplicationError, OSError, TypeError, ValueError, KeyError, AttributeError):
            raise RecurringImportError("recurring import blocked or incomplete; inspect durable state") from None
