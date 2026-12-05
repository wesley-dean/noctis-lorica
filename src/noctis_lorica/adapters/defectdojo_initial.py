"""Compose a single authorized first DefectDojo import under ADR-139."""

from collections.abc import Callable

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_lookup import _native
from noctis_lorica.adapters.defectdojo_policy import map_import_policy
from noctis_lorica.adapters.defectdojo_reconciliation import ImportReconciler
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan
from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment, RemoteOperation
from noctis_lorica.scan_manifest import GenerationIdentity


class InitialImportError(ApplicationError):
    """Indicate blocked or incomplete initial import with fixed diagnostics."""


class InitialImporter:
    """Compose exact local intent, scoped transport and independent confirmation."""

    def __init__(self, bindings: TestBindings, remote: RemoteOperation) -> None:
        """Require independently configured same-storage trusted components.

        :param bindings: Existing native Test binding boundary.
        :param remote: Durable remote operation coordinator.
        """
        if (type(bindings) is not TestBindings or type(remote) is not RemoteOperation
                or bindings._products._identity != remote._store._identity
                or bindings._store._mode != remote._store._mode):
            raise InitialImportError("invalid initial import composition")
        self._bindings = bindings
        self._remote = remote
        self._observer = ImportReconciler(bindings)

    def _scope(self, plan, states):
        """Read sole active parent reservations and the exact current unbound slot."""
        b = self._bindings
        with b._products._writer.transaction() as transaction:
            selected = b._current(transaction, plan, states)
            if selected is None or selected[3] is not None:
                return None
            record, product, context, _ = selected
            if not b._new_allowed(plan, record):
                return None
            for parent in (product, context):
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
        """Submit and confirm one exact initial import, or retain uncertainty.

        Callbacks must be trusted, bounded and nonmutating. Authority must
        establish the independently selected original publication, source,
        current configuration and exact destination scope, including external
        fencing. Freshness remains independent of stream order admission.
        The submission authenticator must establish the actual request,
        response and prior empty occupancy; the supplied receipt alone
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
            running, actual acceptance and original selected artifact.
        :param retry: Explicit selection of a previously failed checkpoint.
        :param known_credentials: Already-known checkpoint disclosure values.
        :returns: Actual durable outcome, not necessarily success.
        :raises InitialImportError: Blocked or incomplete operation.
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
                raise InitialImportError("invalid initial import scope")
            _native(test_type_id)
            configuration = parse_defectdojo_settings(settings)
            if configuration["product_type"] != plan.product_type_name:
                raise InitialImportError("configured Product Type mismatch")
            policy = map_import_policy(configuration, selected, stream=plan.stream,
                                       generation=generation, observed_version=observed_version,
                                       recurring=False)
            evidence = {"run_id": generation.run_id, "generation_id": generation.generation_id,
                        "manifest_sha256": selected.manifest_sha256, "artifact_path": selected.path,
                        "artifact_sha256": selected.sha256}
            with b.project_lock(plan):
                states = b._states(plan)
                initial = self._scope(plan, states)
                if initial is None:
                    raise InitialImportError("initial import scope unavailable")
                record, product, context, _ = initial
                _native(int(product.native_id))
                _native(int(context.native_id))
                if (str(int(product.native_id)) != product.native_id
                        or str(int(context.native_id)) != context.native_id
                        or states[1]["intent"]["payload"]["name"] != configuration["engagement"]):
                    raise InitialImportError("initial native context mismatch")
                native_bindings = {"project": product.native_id, "context": context.native_id,
                                   "stream": None}
                empty_for = None
                receipt = None

                def current(running):
                    """Recheck exact local scope, original intent and independent authority."""
                    return (running.current["generation"] == evidence
                            and running.current["bindings"] == native_bindings
                            and b._store.load(key, known_credentials=known_credentials) == running
                            and b._states(plan) == states and self._scope(plan, states) == initial
                            and authorize(plan, running, selected) is True)

                def permit(running):
                    """Verify exact remote parents and empty title before admission."""
                    nonlocal empty_for
                    if not current(running) or b.resolve_locked(plan).status != "missing":
                        return False
                    if not current(running):
                        return False
                    empty_for = running.sha256
                    return True

                def fresh(running):
                    """Require independent exact generation freshness."""
                    return freshness(plan, running, selected) is True

                def invoke(running):
                    """Derive one authorized request and retain only its actual acceptance."""
                    nonlocal receipt
                    if empty_for != running.sha256 or not current(running):
                        raise InitialImportError("initial submission authority changed")
                    fields = dict(policy, engagement=int(context.native_id), test_title=plan.title,
                                  build_id=running.current["attempt_id"],
                                  deduplication_execution_mode="sync")
                    client = b._products._submission_client(
                        plan.work, configuration["import_path"], fields, selected=selected,
                        stream=plan.stream, generation=generation, running=running,
                        observed_version=observed_version, recurring=False, prior_history_ids=frozenset())
                    if client._settings != configuration or not current(running):
                        raise InitialImportError("initial submission configuration changed")
                    receipt = client.submit_sarif(selected, stream=plan.stream, generation=generation,
                                                  running=running, observed_version=observed_version,
                                                  recurring=False)
                    return receipt

                def verify(running, submission):
                    """Confirm independently, publish binding, and verify its durable readback."""
                    if submission is not receipt or empty_for != running.sha256 or not current(running):
                        return RemoteAssessment("uncertain")

                    def authenticate(p, checkpoint, actual, digest):
                        """Bind verification to the single retained receipt and original bytes."""
                        return (actual is receipt and checkpoint == running
                                and empty_for == checkpoint.sha256 and digest == selected.sha256
                                and verify_submission(p, checkpoint, actual, selected) is True)

                    def candidate(p, checkpoint, native, parser):
                        """Require current artifact authority as well as native read authority."""
                        return (current(checkpoint)
                                and authorize_candidate(p, checkpoint, native, parser) is True)

                    observation = self._observer.observe_initial_locked(
                        plan, running, submission=submission, artifact_sha256=selected.sha256,
                        observed_version=observed_version, test_type_id=test_type_id,
                        authorize=candidate, verify_submission=authenticate,
                        known_credentials=known_credentials)
                    assessment = observation.assessment
                    if assessment.outcome != "confirmed" or not current(running):
                        return RemoteAssessment("uncertain")
                    native = int(assessment.bindings[2])
                    if authorize_candidate(plan, running, native, test_type_id) is not True:
                        return RemoteAssessment("uncertain")
                    b.persist_confirmed_locked(plan, running, assessment,
                                               known_credentials=known_credentials)
                    binding = ConsumerBinding(plan.work.instance_id, "stream", str(native),
                                              plan.stream.scanner_instance_id, plan.stream.analyzer_id)
                    with b._products._writer.transaction() as transaction:
                        after = b._current(transaction, plan, states)
                        if after is None or after[1:] != (product, context, binding):
                            return RemoteAssessment("uncertain")
                        for item in (product, context, binding):
                            matches = transaction.snapshot.consumer_reservations(
                                plan.work.instance_id, item.kind, item.native_id)
                            if (len(matches) != 1 or matches[0].historical
                                    or matches[0].record != after[0] or matches[0].value != item):
                                return RemoteAssessment("uncertain")
                    if (b._states(plan) != states
                            or b._store.load(key, known_credentials=known_credentials) != running
                            or authorize(plan, running, selected) is not True):
                        return RemoteAssessment("uncertain")
                    return assessment

                return remote.execute(
                    key, expected_sha256=expected_sha256, generation=evidence,
                    bindings=native_bindings, authorize=permit, freshness=fresh,
                    invoke=invoke, verify=verify, retry=retry, known_credentials=known_credentials)
        except (ApplicationError, OSError, TypeError, ValueError, KeyError, AttributeError):
            raise InitialImportError("initial import blocked or incomplete; inspect durable state") from None
