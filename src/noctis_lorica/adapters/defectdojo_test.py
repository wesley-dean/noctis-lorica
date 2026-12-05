"""Resolve and publish native DefectDojo Test bindings under ADR-113.

The caller holds destination-project then destination-stream coordination
through occupancy, initial import, verification and checkpoint outcome.
This component makes only scoped GET requests and local registry writes.
It does not execute imports or independently attest remote completion.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from noctis_lorica.adapters.defectdojo_engagement import EngagementProvisioner
from noctis_lorica.adapters.defectdojo_lookup import _name, _native
from noctis_lorica.adapters.defectdojo_stream import StreamKey, validate_megalinter_titles
from noctis_lorica.checkpoint import Checkpoint
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_registry import ConsumerBinding
from noctis_lorica.remote_operation import RemoteAssessment
from noctis_lorica.run_header import _canonical, _hash

_TYPES = {
    "REPOSITORY_SEMGREP": "Semgrep OSS (MegaLinter REPOSITORY_SEMGREP) Scan (SARIF)",
    "REPOSITORY_TRIVY": "Trivy (MegaLinter REPOSITORY_TRIVY) Scan (SARIF)",
}


class TestBindingError(ApplicationError):
    """Indicate blocked or incomplete native Test association."""


@dataclass(frozen=True, slots=True, repr=False)
class TestPlan:
    """Identify one current stream request and independently selected Type.

    Inventory must include every relevant MegaLinter stream, including
    retained and historical associations; it is not proof of completeness.
    Trusted composition independently checks implementation and compatibility.
    """

    work: ProjectWork
    stream: StreamKey
    product_type_id: int
    product_type_name: str
    inventory: tuple[StreamKey, ...]

    def __post_init__(self) -> None:
        """Validate the current stream scope and observed parser vocabulary."""
        if (type(self.work) is not ProjectWork or self.work.operation not in ("import", "replay")
                or type(self.stream) is not StreamKey
                or self.work.project_id != self.stream.project_id
                or self.work.instance_id != self.stream.consumer_instance_id
                or self.stream.analyzer_id not in _TYPES or type(self.inventory) is not tuple
                or any(type(item) is not StreamKey for item in self.inventory)
                or self.stream not in self.inventory
                or any((item.consumer_instance_id, item.project_id) !=
                       (self.stream.consumer_instance_id, self.stream.project_id)
                       for item in self.inventory)):
            raise TestBindingError("invalid test scope")
        _native(self.product_type_id)
        _name(self.product_type_name)

    @property
    def title(self) -> str:
        """Return a collision-checked candidate for first creation only."""
        return dict(validate_megalinter_titles(self.inventory))[self.stream]


@dataclass(frozen=True, slots=True, repr=False)
class TestResolution:
    """Return a bound, missing, blocked or indeterminate observation.

    Missing is only a complete filtered absence, not creation authority.
    """

    status: str
    binding: ConsumerBinding | None = None
    reason: str | None = None


class TestBindings:
    """Compose shared context identity, exact stream and registry boundaries.

    Use project_lock outside RemoteOperation.execute; the wrapper acquires
    the stream lock. For standalone reads acquire the stream lock inside
    project_lock. Methods suffixed locked require both locks already held;
    like StreamOrdering.admit_locked they cannot attest lock ownership.
    Never acquire project while holding stream. Current authorization
    callbacks under registry coordination must be local and bounded.
    """

    def __init__(self, engagements: EngagementProvisioner, *,
                 authorize_stream: Callable, validate_plugin_settings=None) -> None:
        """Retain trusted context composition and a same-storage checkpoint reader.

        :param engagements: Configured shared context provisioning boundary.
        :param authorize_stream: Local current authority receiving record and plan,
            including inventory completeness, scanner identity, exact destination,
            generation scope and provider visibility/collation.
        :param validate_plugin_settings: Trusted original-header schema validator.
        """
        if type(engagements) is not EngagementProvisioner or not callable(authorize_stream):
            raise TestBindingError("invalid test composition")
        self._engagements = engagements
        self._products = engagements._products
        self._authorize = authorize_stream
        p = self._products
        self._store = CheckpointStore(p._identity, validate_plugin_settings=validate_plugin_settings,
                                      timeout_seconds=p._timeout, mode=p._mode)

    def _scope(self, plan: TestPlan):
        """Derive shared intent keys from exact work identity, not display labels."""
        if type(plan) is not TestPlan:
            raise TestBindingError("explicit test plan required")
        # The existing Product helper requires provision work; this copy is
        # only for the identity-derived filenames, never for authorization.
        lock, scope, product_name = self._products._scope(
            replace(plan.work, operation="provision"))
        context_name = "engagement-provision-" + _hash(_canonical([1, *scope])) + ".json"
        return lock, scope, product_name, context_name

    def project_lock(self, plan: TestPlan):
        """Acquire the shared project lock before any destination-stream lock.

        :param plan: Exact planned stream.
        :returns: Coordination context; caller retains it through outcome.
        """
        return self._products._coordinator.acquire(self._scope(plan)[0],
                                                    timeout_seconds=self._products._timeout)

    def _states(self, plan):
        """Require resolved shared Product and Engagement intent."""
        _, scope, product_name, context_name = self._scope(plan)
        return (self._products._load(product_name, scope),
                self._engagements._load(context_name, scope))

    def _current(self, transaction, plan, states):
        """Verify current authorization and all exact registry association slots."""
        work = plan.work
        p, e = self._products, self._engagements
        product_state, context_state = states
        record = p._eligible(transaction, work)
        if (record is None or product_state["state"] not in ("confirmed", "adopted")
                or context_state["state"] != "confirmed"
                or product_state["intent"]["product_type_id"] != plan.product_type_id
                or context_state["product_id"] != product_state["native_id"]
                or self._authorize(record, plan) is not True):
            return None
        product, context = p._binding(record, work), e._context(record, work)
        if (product is None or context is None
                or product.native_id != str(product_state["native_id"])
                or context.native_id != str(context_state["native_id"])):
            return None
        existing = next((item for item in record.consumer_bindings if item.slot == plan.stream.slot), None)
        if existing is not None:
            matches = transaction.snapshot.consumer_reservations(
                work.instance_id, "stream", existing.native_id)
            if (len(matches) != 1 or matches[0].historical or matches[0].record != record
                    or matches[0].value != existing):
                return None
        return record, product, context, existing

    def _snapshot(self, plan, states):
        """Return the current authorized record after registry release."""
        with self._products._writer.transaction() as transaction:
            return self._current(transaction, plan, states)

    def _verify_parents(self, plan, selected):
        """Independently retrieve Type, Product and Engagement under exact GET scope."""
        p, work = self._products, plan.work
        _, product, context, _ = selected
        product_id = int(product.native_id)
        context_id = int(context.native_id)
        if not p._type(work, plan.product_type_id, plan.product_type_name):
            raise TestBindingError("product type unverified")
        if p._lookup(work, f"products/{product_id}/").bound_product(
                product, product_type_id=plan.product_type_id).status != "bound":
            raise TestBindingError("product unverified")
        path = f"engagements/{context_id}/"
        self._engagements._verify_row(p._client(work, "GET", path).get(path),
                                     product_id, identity=context_id)

    def _detail(self, plan, selected, native: int, *, initial=False, attempt=None):
        """Verify exact Test ID, context and empirically observed analyzer type.

        Allow title rename for a bound Test. Initial creation must match
        the intended title and the attempt UUID used as build_id.
        """
        path = f"tests/{native}/"
        row = self._products._client(plan.work, "GET", path).get(path)
        _native(row.get("test_type"))
        title = _name(row.get("title"))
        if (_native(row.get("id")) != native
                or _native(row.get("engagement")) != int(selected[2].native_id)
                or row.get("test_type_name") != _TYPES[plan.stream.analyzer_id]
                or row.get("scan_type") != "SARIF"
                or (initial and (title != plan.title or row.get("build_id") != attempt))):
            raise TestBindingError("test identity unverified")

    @staticmethod
    def _new_allowed(plan, record):
        """Require title consistency and complete retained slot inventory."""
        plan.title
        retained = {StreamKey(item.consumer_instance_id, record.project_id,
                              item.scanner_instance_id, item.analyzer_id)
                    for item in record.consumer_bindings + record.historical_consumers
                    if item.kind == "stream" and item.consumer_instance_id == plan.work.instance_id}
        return (retained <= set(plan.inventory)
                and not any(item.slot == plan.stream.slot for item in record.historical_consumers))

    def resolve_locked(self, plan: TestPlan) -> TestResolution:
        """Resolve existing Test by native ID or observe complete empty occupancy.

        Caller holds project and stream coordination in that order.
        No raw response or unrelated identity is returned. Any unbound
        matching title blocks; no name-only adoption or remote mutation.

        :param plan: Exact current stream and trusted inventory.
        :returns: Conservative resolution observation.
        """
        try:
            states = self._states(plan)
            selected = self._snapshot(plan, states)
            if selected is None:
                return TestResolution("blocked", reason="scope_unverified")
            self._verify_parents(plan, selected)
            record, _, context, existing = selected
            if existing is not None:
                native = _native(int(existing.native_id))
                if str(native) != existing.native_id:
                    raise TestBindingError("invalid bound test identity")
                self._detail(plan, selected, native)
                if self._snapshot(plan, states) != selected:
                    return TestResolution("indeterminate", reason="scope_changed")
                return TestResolution("bound", existing)
            if not self._new_allowed(plan, record):
                return TestResolution("blocked", reason="stream_reservation")
            filters = {"engagement": context.native_id, "title": plan.title}
            client = self._products._client(plan.work, "GET", "tests/", filters)
            empty = True
            for page in client.pages("tests/", query=filters):
                if page:
                    empty = False
            if not empty:
                return TestResolution("blocked", reason="title_occupied")
            if self._snapshot(plan, states) != selected:
                return TestResolution("indeterminate", reason="scope_changed")
            return TestResolution("missing")
        except Exception:
            return TestResolution("indeterminate", reason="test_evidence_unverified")

    def persist_confirmed_locked(self, plan: TestPlan, running: Checkpoint,
                                 assessment: RemoteAssessment, *,
                                 known_credentials: tuple[str, ...] = ()) -> RemoteAssessment:
        """Publish a new binding before returning the confirmed verifier result.

        This is the final local publication step of the trusted initial
        import verifier inside RemoteOperation.execute, under both locks.
        Its independently confirmed assessment must establish the ADR-107
        completion indicator, exact context, intended stream and unique
        import-history ID, and actual artifact/attempt correlation.
        The running attempt UUID is the exact initial build_id. The
        checkpoint is independently reread; assessment is not inferred
        from HTTP acceptance, Test existence or title. No retry is offered.

        :param plan: Exact current stream request.
        :param running: Exact durable running initial import checkpoint.
        :param assessment: Independently established confirmed completion.
        :param known_credentials: Already-known checkpoint disclosure values.
        :returns: Original confirmed assessment only after verified publication.
        :raises TestBindingError: Blocked or incomplete association; wrapper
            must preserve indeterminate outcome, not retry remote submission.
        """
        try:
            if (type(running) is not Checkpoint or running.state != "running"
                    or type(assessment) is not RemoteAssessment or assessment.outcome != "confirmed"
                    or type(assessment.bindings) is not tuple or len(assessment.bindings) != 3):
                raise TestBindingError("confirmed initial import required")
            key = running.key
            if (key.deployment_id != plan.work.deployment_id or key.operation != "consume_sarif"
                    or key.phase != "consume" or key.project_id != plan.stream.project_id
                    or key.instance_id != plan.stream.consumer_instance_id
                    or key.scanner_instance_id != plan.stream.scanner_instance_id
                    or key.analyzer_id != plan.stream.analyzer_id
                    or self._store.load(key, known_credentials=known_credentials) != running):
                raise TestBindingError("initial import checkpoint mismatch")
            event = running.current
            bindings = event["bindings"]
            history_id = _native(int(assessment.remote_operation_id))
            if str(history_id) != assessment.remote_operation_id:
                raise TestBindingError("invalid import history identity")
            states = self._states(plan)
            selected = self._snapshot(plan, states)
            if selected is None:
                raise TestBindingError("test scope unverified")
            record, product, context, existing = selected
            native = _native(int(assessment.bindings[2]))
            if (existing is not None or not self._new_allowed(plan, record)
                    or bindings != {"project": product.native_id, "context": context.native_id, "stream": None}
                    or assessment.bindings != (product.native_id, context.native_id, str(native))):
                raise TestBindingError("new test binding mismatch")
            self._verify_parents(plan, selected)
            self._detail(plan, selected, native, initial=True, attempt=event["attempt_id"])
            binding = ConsumerBinding(plan.work.instance_id, "stream", str(native),
                                      plan.stream.scanner_instance_id, plan.stream.analyzer_id)
            with self._products._writer.transaction() as transaction:
                if (self._current(transaction, plan, states) != selected
                        or transaction.snapshot.consumer_reservations(
                            plan.work.instance_id, "stream", str(native))):
                    raise TestBindingError("test binding publication blocked")
                transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))
            return assessment
        except Exception:
            raise TestBindingError("test binding blocked or incomplete; inspect durable state") from None
