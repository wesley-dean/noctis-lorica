"""Execute explicitly selected original consumer work without scanning.

ADR-146 composes verified source selection, parent preparation, existing
native import boundaries and exact checkpoint-based selection. All
independent authority/protection collaborators are trusted and current.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from copy import deepcopy

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan
from noctis_lorica.adapters.defectdojo_initial import InitialImporter
from noctis_lorica.adapters.defectdojo_readiness import SharedReadiness
from noctis_lorica.adapters.defectdojo_recurring import RecurringImporter
from noctis_lorica.adapters.defectdojo_sarif import select_individual_sarif
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan
from noctis_lorica.checkpoint import Checkpoint, CheckpointKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.intelligence_provenance import verify_manifest_intelligence
from noctis_lorica.generation_order import lookup_scan_reservation
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.remote_operation import RemoteOperation
from noctis_lorica.retry_plan import (
    MAX_UNITS, RetryDisposition, RetryUnit, SourceEvidence, plan_retry,
)
from noctis_lorica.run_store import RunStore


class ConsumerPhaseError(ApplicationError):
    """Indicate invalid phase selection or unavailable shared evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerWork:
    """Pin one expected stream, exact prior digest and native delivery plan.

    A missing checkpoint digest represents explicit absence, not creation
    authority. A blocked or terminal unit need not carry a native plan.
    """

    unit: RetryUnit
    checkpoint_sha256: str | None
    plan: TestPlan | None = None
    test_type_id: int | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ParentWork:
    """Select exact shared parents and separately authorized new scopes."""

    plan: EngagementPlan
    initialize_product: bool = False
    initialize_engagement: bool = False
    authorize_empty_product: Callable | None = None
    authorize_empty_engagement: Callable | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerResult:
    """Retain exact observed durable state and fixed operational disposition."""

    key: CheckpointKey
    checkpoint: Checkpoint | None
    status: str
    reason: str


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerPhaseResult:
    """Return ordered expected outcomes, without raw reports or credentials."""

    status: str
    streams: tuple[ConsumerResult, ...]
    stopped: bool


class ConsumerPhase:
    """Compose a named DefectDojo consumer through existing native boundaries.

    The supplied bindings and remote wrapper own their exact credential,
    lifecycle, native identity, transport and semantic confirmation checks.
    The composer requires independently verified complete expected work,
    original publication provenance, current configured adapter identity,
    current operation authority, and shared protection across lock gaps.
    No scanner, source checkout, discovery, automatic recovery or retry of
    an uncertain effect is performed.
    """

    def __init__(self, bindings: TestBindings, remote: RemoteOperation, *,
                 validate_plugin_settings: Callable | None = None) -> None:
        """Retain existing trusted same-storage components.

        :param bindings: Existing configured native binding boundary.
        :param remote: Existing same-storage durable operation wrapper.
        :param validate_plugin_settings: Trusted integration settings validator.
        """
        self._initial = InitialImporter(bindings, remote)
        self._recurring = RecurringImporter(bindings, remote)
        self._bindings = bindings
        self._products = bindings._products
        self._readiness = SharedReadiness(bindings._engagements)
        self._store = remote._store
        self._ordering = remote._ordering
        self._identity = self._store._identity
        self._runs = RunStore(self._identity, validate_plugin_settings=validate_plugin_settings)
        self._publisher = GenerationPublisher(self._identity, timeout_seconds=remote._timeout)
        self._validator = validate_plugin_settings

    def _configuration(self, header, instance_id, current_deployment, verify_adapter):
        """Require the exact original and currently approved consumer declaration."""
        original = header.document()["configuration"]["snapshot"]["deployment"]
        current = deepcopy(current_deployment())
        for value in (original, current):
            configuration = ForgeConfiguration(value, validate_plugin_settings=self._validator)
            if (configuration.deployment_id != self._identity.deployment_id
                    or not configuration.permits_instance(instance_id, kind="consumer")):
                raise ConsumerPhaseError("consumer configuration not currently permitted")
        old = next(row for row in original["instances"] if row["id"] == instance_id)
        new = next(row for row in current["instances"] if row["id"] == instance_id)
        if (old != new or "consume_sarif" not in old["required_capabilities"]
                or verify_adapter(header, deepcopy(old), deepcopy(new)) is not True):
            raise ConsumerPhaseError("original consumer identity or qualification unavailable")
        return parse_defectdojo_settings(old["configuration"])

    def _source(self, work, source, *, authorize_source, protected, known_credentials):
        """Verify original header, exact reservation, scan and individual bytes.

        Read run-allocation evidence before acquiring report-run coordination.
        Retention and former-writer protection must remain established
        throughout the separate acquisitions and later delivery.
        """
        ref = work.unit.artifact
        scan, manifest = source.checkpoint, source.manifest
        header = self._runs.load(ref.generation.run_id, expected_sha256=ref.source_header_sha256,
                                 known_credentials=known_credentials)

        def permitted():
            return protected() and authorize_source(header, work, source) is True

        if not permitted() or self._store.load(scan.key, known_credentials=known_credentials) != scan:
            raise ConsumerPhaseError("original scan unavailable")
        sequence, reservation = lookup_scan_reservation(self._identity, ref.generation)
        if (reservation["key"] != asdict(scan.key)
                or reservation["attempt_id"] != scan.current["attempt_id"]):
            raise ConsumerPhaseError("original scan reservation mismatch")
        fingerprint = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                           if row["instance_id"] == scan.key.instance_id)
        verify_manifest_intelligence(header, manifest)
        plugin = manifest.document()["plugin"]
        if any(fingerprint[field] != value for field, value in plugin.items()):
            raise ConsumerPhaseError("original scanner fingerprint mismatch")
        with self._publisher.lock(ref.generation):
            # The selector verifies supplied manifest bytes and the report
            # tree, not the presence of the original sibling manifest.
            published, digest, canonical = inspect_generation(
                self._identity, ref.generation.project_id, ref.generation.run_id,
                ref.generation.generation_id, expected_sha256=ref.manifest_sha256,
                quiescent=permitted)
            if (published != manifest or digest != ref.manifest_sha256 or not canonical):
                raise ConsumerPhaseError("original published manifest mismatch")
            selected = select_individual_sarif(
                self._identity, ref.generation, document=published.record,
                expected_sha256=ref.manifest_sha256, analyzer_id=work.unit.key.analyzer_id,
                observed_version="3.5.400", authorized_published=permitted, quiescent=protected,
                known_credentials=known_credentials)
        if ((selected.generation, selected.manifest_sha256, selected.analyzer_id,
             selected.path, selected.sha256) != (ref.generation, ref.manifest_sha256,
             work.unit.key.analyzer_id, ref.artifact_path, ref.artifact_sha256)
                or self._store.load(scan.key, known_credentials=known_credentials) != scan
                or lookup_scan_reservation(self._identity, ref.generation)[1] != reservation
                or not permitted()):
            raise ConsumerPhaseError("original source evidence changed")
        return selected, header, sequence

    def execute(
        self, *, run_id: str, header_sha256: str, consumer_instance_id: str,
        expected: tuple[ConsumerWork, ...], sources: tuple[SourceEvidence, ...],
        parents: tuple[ParentWork, ...], current_deployment: Callable,
        verify_adapter: Callable, verify_plan: Callable, authorize_run: Callable,
        authorize_source: Callable, authorize_work: Callable, authorize_parent: Callable,
        freshness: Callable, authorize_candidate: Callable, verify_submission: Callable,
        integrity_verified: Callable[[], bool], quiescent: Callable[[], bool],
        contained: Callable, independent: Callable, known_credentials: tuple[str, ...] = (),
    ) -> ConsumerPhaseResult:
        """Process one explicit finite named-consumer plan in original order.

        All read/authority callbacks under coordination must be local,
        bounded and nonmutating. verify_adapter independently establishes
        installed selected consumer identity, supported DefectDojo version
        3.5.400, and adapter compatibility; no inference from a plugin name.
        verify_plan independently establishes full original coverage.
        authorize_work receives header, work and exact observed checkpoint;
        freshness receives the native plan, durable running checkpoint and
        selected original artifact. The native importers independently
        authenticate submission and exact semantic completion. The caller
        establishes current source observations without source network I/O.

        Existing stream ordering and per-run checkpoints must already be
        explicitly initialized; missing state blocks, never initializes on
        absence. Parents can explicitly initialize through ADR-145. Failed
        candidate effects are not retried within this invocation. Independent
        continuation requires separately established containment and pairwise
        independence. Loss of shared integrity stops further work.

        :param run_id: Explicit original consumer run.
        :param header_sha256: Independently selected original header digest.
        :param consumer_instance_id: Exact configured named consumer.
        :param expected: Complete ordered stream work and exact prior digests.
        :param sources: Independently selected original source evidence.
        :param parents: Explicit per-project shared parent plans.
        :param current_deployment: Fresh validated resolved nonsecret deployment settings.
        :param verify_adapter: Independent selected adapter identity/version guard.
        :param verify_plan: Independent expected coverage guard.
        :param authorize_run: Current whole-run read authority.
        :param authorize_source: Exact original source publication/read authority.
        :param authorize_work: Current exact stream authority and freshness selection guard.
        :param authorize_parent: Independent current exact shared parent authority.
        :param freshness: Native last-mile exact stream freshness guard.
        :param authorize_candidate: Native candidate ID/Type authority.
        :param verify_submission: Native independent receipt authenticator.
        :param integrity_verified: Current shared integrity and ownership verifier.
        :param quiescent: Independent original report protection verifier.
        :param contained: Independent containment check receiving fixed stream result.
        :param independent: Independent relation receiving stopped and candidate work.
        :param known_credentials: Already-known metadata disclosure guard values.
        :returns: Ordered structured outcomes, not security posture or raw report data.
        :raises ConsumerPhaseError: Invalid or unverified phase selection.
        """
        def protected():
            try:
                return integrity_verified() is True and quiescent() is True
            except Exception:
                return False

        try:
            _digest(header_sha256)
            if (type(expected) is not tuple or type(sources) is not tuple or type(parents) is not tuple
                    or max(len(expected), len(sources), len(parents)) > MAX_UNITS
                    or not protected()):
                raise ConsumerPhaseError("invalid or unprotected phase plan")
            header = self._runs.load(run_id, expected_sha256=header_sha256,
                                     known_credentials=known_credentials)
            if "consume" not in header.document()["phases"] or authorize_run(header) is not True:
                raise ConsumerPhaseError("consumer phase not authorized")
            document = header.document()
            mode = document.get("derived", {}).get("mode")
            if document["schema_version"] != 1 and mode != "replay":
                raise ConsumerPhaseError("unsupported derived consumer mode")
            operation = "replay" if mode == "replay" else "import"
            settings = self._configuration(header, consumer_instance_id, current_deployment, verify_adapter)
            units = {}
            for work in expected:
                if (type(work) is not ConsumerWork or type(work.unit) is not RetryUnit
                        or type(work.unit.key) is not CheckpointKey):
                    raise ConsumerPhaseError("invalid expected stream")
                key = work.unit.key
                if ((key.phase, key.operation, key.instance_id) != ("consume", "consume_sarif", consumer_instance_id)
                        or key in units):
                    raise ConsumerPhaseError("invalid named stream selection")
                if work.checkpoint_sha256 is not None:
                    _digest(work.checkpoint_sha256)
                units[key] = work
            parent_plans = {}
            for item in parents:
                if (type(item) is not ParentWork or type(item.plan) is not EngagementPlan
                        or item.plan.work.instance_id != consumer_instance_id
                        or item.plan.work.deployment_id != header.deployment_id
                        or item.plan.work.project_id in parent_plans
                        or item.plan.product_type_name != settings["product_type"]
                        or item.plan.engagement_name != settings["engagement"]):
                    raise ConsumerPhaseError("invalid shared parent plan")
                parent_plans[item.plan.work.project_id] = item
            source_map = {item.manifest.identity: item for item in sources}
            records = self._store.inventory(
                run_id, header_sha256=header_sha256, expected_keys=(),
                authorize=authorize_run, integrity_verified=integrity_verified, quiescent=quiescent,
                known_credentials=known_credentials)
            records = tuple(record for record in records if record.key.remote
                            and record.key.instance_id == consumer_instance_id)
            observed = {record.key: record for record in records}
            for key, work in units.items():
                record = observed.get(key)
                if (None if record is None else record.sha256) != work.checkpoint_sha256:
                    raise ConsumerPhaseError("selected checkpoint changed")
            if verify_plan(header, expected, sources) is not True:
                raise ConsumerPhaseError("expected consumer coverage unverified")
            plan = plan_retry(deployment_id=header.deployment_id, run_id=run_id, phase="consume",
                              header_sha256=header_sha256, expected=tuple(units[k].unit for k in units),
                              checkpoints=records, sources=sources, plan_verified=True,
                              integrity_verified=protected(), known_credentials=known_credentials)
        except Exception:
            raise ConsumerPhaseError("consumer phase selection rejected or incomplete") from None

        results, failures, ready = [], [], {}
        stopped = False
        for decision in plan.decisions:
            unit, prior = decision.unit, decision.checkpoint
            work, key = units[unit.key], unit.key

            def result(status, reason, checkpoint=prior):
                return ConsumerResult(key, checkpoint, status, reason)

            def current(checkpoint):
                try:
                    return (protected() and authorize_run(header) is True
                            and self._configuration(header, consumer_instance_id,
                                                    current_deployment, verify_adapter) == settings
                            and authorize_work(header, work, checkpoint) is True)
                except Exception:
                    return False

            if decision.disposition is RetryDisposition.COMPLETE:
                outcome = result("complete", "confirmed_success")
            elif decision.disposition is RetryDisposition.EXCLUDED:
                outcome = result("excluded", "expected_exclusion")
            elif stopped or not protected():
                stopped = True
                outcome = result("blocked", "shared_integrity_or_containment")
            elif decision.disposition is RetryDisposition.BLOCKED:
                outcome = result("blocked", decision.reason)
            else:
                try:
                    if any(independent(previous, work) is not True for previous in failures):
                        raise ConsumerPhaseError("work independence unverified")
                    native = work.plan
                    parent = parent_plans[key.project_id]
                    source = source_map[unit.artifact.generation]
                    origin = source.manifest.document()["source"]
                    binding = SourceBinding(origin["forge_instance_id"], origin["native_id"])
                    if (type(native) is not TestPlan or native.work.operation != operation
                            or type(work.test_type_id) is not int or work.test_type_id < 1
                            or (native.work.deployment_id, native.work.project_id, native.work.instance_id,
                                native.stream.scanner_instance_id, native.stream.analyzer_id)
                            != (key.deployment_id, key.project_id, key.instance_id,
                                key.scanner_instance_id, key.analyzer_id)
                            or native.work.source != binding or parent.plan.work.source != binding
                            or native.work.required != unit.required
                            or (unit.required and not parent.plan.work.required)
                            or native.product_type_id != parent.plan.product_type_id
                            or native.product_type_name != parent.plan.product_type_name
                            or not current(prior)
                            or self._products._current(native.work) is None
                            or self._store.load(key, known_credentials=known_credentials) != prior):
                        raise ConsumerPhaseError("current exact stream scope unavailable")
                    selected, source_header, sequence = self._source(
                        work, source, authorize_source=authorize_source, protected=protected,
                        known_credentials=known_credentials)
                    # Inspect prior stream state without publishing admission.
                    # Resolve only a detached observation; actual admission
                    # remains in the native importer under its own lock.
                    with self._bindings.project_lock(native):
                        with self._products._coordinator.acquire(
                                native.stream.lock_key, timeout_seconds=self._products._timeout):
                            _, order = self._ordering._record(key)
                            if order is None:
                                raise ConsumerPhaseError("stream ordering not initialized")
                            self._ordering._resolve(order, known_credentials=known_credentials)
                            if sequence <= order["confirmed"] or not current(prior):
                                raise ConsumerPhaseError("stream ordering or authority unavailable")
                    if key.project_id not in ready:
                        ready[key.project_id] = self._readiness.prepare(
                            parent.plan, authorize=lambda p: current(prior)
                            and authorize_source(source_header, work, source) is True
                            and authorize_parent(header, p, work) is True,
                            integrity_verified=protected,
                            initialize_product=parent.initialize_product,
                            initialize_engagement=parent.initialize_engagement,
                            authorize_empty_product=parent.authorize_empty_product,
                            authorize_empty_engagement=parent.authorize_empty_engagement)
                    if ready[key.project_id].status != "ready" or not current(prior):
                        raise ConsumerPhaseError("shared parents not ready")
                    with self._bindings.project_lock(native):
                        with self._products._coordinator.acquire(
                                native.stream.lock_key, timeout_seconds=self._products._timeout):
                            if not current(prior):
                                raise ConsumerPhaseError("current stream scope changed")
                            resolution = self._bindings.resolve_locked(native)
                    if resolution.status not in ("missing", "bound"):
                        raise ConsumerPhaseError("native Test resolution unavailable")
                    importer = self._initial if resolution.status == "missing" else self._recurring

                    def authorized(p, checkpoint, artifact):
                        return (p == native and artifact is selected and checkpoint.key == key
                                and current(checkpoint)
                                and authorize_source(source_header, work, source) is True
                                and self._store.load(source.checkpoint.key,
                                                     known_credentials=known_credentials) == source.checkpoint)

                    if not current(prior):
                        raise ConsumerPhaseError("current stream scope changed")
                    delivered = importer.execute(
                        native, key, expected_sha256=prior.sha256, settings=settings,
                        selected=selected, generation=unit.artifact.generation, observed_version="3.5.400",
                        test_type_id=work.test_type_id, authorize=authorized,
                        freshness=lambda p, c, a: authorized(p, c, a) and freshness(p, c, a) is True,
                        authorize_candidate=authorize_candidate, verify_submission=verify_submission,
                        retry=decision.disposition is RetryDisposition.RETRY, known_credentials=known_credentials)
                    actual = self._store.load(key, known_credentials=known_credentials)
                    if (actual != delivered or actual.key != key or actual.header_sha256 != header_sha256
                            or actual.document()["history"][:len(prior.document()["history"])]
                            != prior.document()["history"] or actual.current["generation"] != unit.artifact.event()):
                        raise ConsumerPhaseError("delivery observation inconsistent")
                    outcome = result("complete" if actual.state == "success" else actual.state,
                                     "durable_delivery_outcome", actual)
                except Exception:
                    # Reobserve without reentry. Unknown publication or remote
                    # effect is never automatically resolved by this use case.
                    try:
                        actual = self._store.load(key, known_credentials=known_credentials)
                        status = ("indeterminate" if actual.state in ("running", "indeterminate", "success")
                                  and actual != prior else "blocked")
                    except Exception:
                        actual, status = None, "indeterminate"
                        stopped = True
                    outcome = result(status, "stream_incomplete", actual)
            results.append(outcome)
            if outcome.status not in ("complete", "excluded"):
                failures.append(work)
                try:
                    if not protected() or contained(outcome) is not True:
                        stopped = True
                except Exception:
                    stopped = True
        return ConsumerPhaseResult(
            "success" if plan.verified and not stopped and protected()
            and all(row.status in ("complete", "excluded") for row in results) else "failure",
            tuple(results), stopped)
