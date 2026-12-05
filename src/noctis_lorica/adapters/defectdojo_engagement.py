"""Provision stable recurring Engagements under ADR-111.

The Product and Engagement share ADR-109's destination-project lock.
The Product intent must already be resolved. A separate permanent
Engagement intent records one possible mutation across runs and streams.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date
from uuid import uuid4

from noctis_lorica.adapters.defectdojo_client import AcceptedSubmission
from noctis_lorica.adapters.defectdojo_lookup import _binding_id, _name, _native
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _read_record, _write_record
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding, _identifier, _uuid
from noctis_lorica.run_header import _canonical, _hash


class EngagementProvisioningError(ApplicationError):
    """Indicate blocked or uncertain recurring Engagement work."""


def _date(value: object) -> date:
    """Validate a canonical ISO calendar date, excluding alternate forms."""
    if type(value) is not str:
        raise EngagementProvisioningError("invalid engagement date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise EngagementProvisioningError("invalid engagement date") from None
    if parsed.isoformat() != value:
        raise EngagementProvisioningError("invalid engagement date")
    return parsed


def _context_name(value: object) -> str:
    """Require the existing configured context-name bound."""
    result = _name(value)
    if len(result) > 255:
        raise EngagementProvisioningError("invalid engagement name")
    return result


@dataclass(frozen=True, slots=True, repr=False)
class EngagementPlan:
    """Declare one current recurring context request, not a grant.

    Names and dates come from independently authorized current
    configuration and operator policy. Existing native bindings are
    not renamed, extended or otherwise updated using these values.
    """

    work: ProjectWork
    product_type_id: int
    product_type_name: str
    engagement_name: str
    target_start: str
    target_end: str

    def __post_init__(self) -> None:
        """Validate explicit identity, names and the initial date interval."""
        if type(self.work) is not ProjectWork or self.work.operation != "provision":
            raise EngagementProvisioningError("invalid engagement work")
        _native(self.product_type_id)
        _context_name(self.product_type_name)
        _context_name(self.engagement_name)
        if _date(self.target_end) < _date(self.target_start):
            raise EngagementProvisioningError("invalid engagement interval")


@dataclass(frozen=True, slots=True, repr=False)
class EngagementResult:
    """Report an existing/new binding or fixed incomplete observation."""

    status: str
    binding: ConsumerBinding | None = None
    reason: str | None = None


class EngagementProvisioner:
    """Coordinate one recurring context for a confirmed or adopted Product.

    Compose the existing trusted Product provisioning boundary rather
    than acquire a different lock or independently select a destination.
    The caller supplies current exact configuration, authority, provider
    visibility and name compatibility via independent local checks.
    All participating association workflows must honor shared intent.
    """

    def __init__(self, products: ProductProvisioner, *, authorize_engagement: Callable) -> None:
        """Reuse Product storage, registry, coordination and client factory.

        :param products: Trusted configured Product provisioning boundary.
        :param authorize_engagement: Local independent current authority
            receiving record, plan and Product binding; includes exact
            configured recurring name, dates, provider visibility and policy.
        :raises EngagementProvisioningError: Invalid composition.
        """
        if type(products) is not ProductProvisioner or not callable(authorize_engagement):
            raise EngagementProvisioningError("invalid engagement composition")
        self._products = products
        self._authorize = authorize_engagement

    def _scope(self, plan: EngagementPlan):
        """Derive the same project lock and independent permanent intent key."""
        if type(plan) is not EngagementPlan:
            raise EngagementProvisioningError("explicit engagement plan required")
        lock, scope, product_name = self._products._scope(plan.work)
        name = "engagement-provision-" + _hash(_canonical([1, *scope])) + ".json"
        return lock, scope, product_name, name

    def _load(self, name: str, scope: list) -> dict:
        """Validate existing intent and its exact parent and request evidence."""
        row = _read_record(self._products._identity, name)
        if (type(row) is not dict
                or set(row) != {"schema_version", "scope", "product_id", "state", "intent", "native_id"}
                or type(row["schema_version"]) is not int or row["schema_version"] != 1
                or row["scope"] != scope
                or row["state"] not in ("ready", "running", "indeterminate", "no_effect", "confirmed")):
            raise EngagementProvisioningError("engagement intent missing or invalid")
        _native(row["product_id"])
        intent = row["intent"]
        if row["state"] == "ready":
            if intent is not None or row["native_id"] is not None:
                raise EngagementProvisioningError("invalid ready engagement")
            return row
        if (type(intent) is not dict or set(intent) != {"attempt_id", "request_id", "source", "payload"}
                or type(intent["source"]) is not dict):
            raise EngagementProvisioningError("invalid engagement intent")
        _uuid(intent["attempt_id"])
        _identifier(intent["request_id"])
        if asdict(SourceBinding(**intent["source"])) != intent["source"]:
            raise EngagementProvisioningError("invalid engagement source")
        payload = intent["payload"]
        if (type(payload) is not dict or set(payload) != {
                "product", "name", "target_start", "target_end", "status",
                "engagement_type", "deduplication_on_engagement"}
                or _native(payload["product"]) != row["product_id"]
                or payload["status"] != "In Progress" or payload["engagement_type"] != "CI/CD"
                or payload["deduplication_on_engagement"] is not True):
            raise EngagementProvisioningError("invalid engagement payload")
        _context_name(payload["name"])
        if _date(payload["target_end"]) < _date(payload["target_start"]):
            raise EngagementProvisioningError("invalid engagement interval")
        if row["state"] == "confirmed":
            _native(row["native_id"])
        elif row["native_id"] is not None:
            raise EngagementProvisioningError("unexpected engagement outcome")
        return row

    @staticmethod
    def _context(record, work: ProjectWork) -> ConsumerBinding | None:
        """Select only the current context binding for this consumer."""
        return next((item for item in record.consumer_bindings
                     if item.consumer_instance_id == work.instance_id
                     and item.kind == "context"), None)

    @staticmethod
    def _has_prior_context(record, work: ProjectWork) -> bool:
        """Reject historical context or partial stream associations on first create."""
        return (any(item.consumer_instance_id == work.instance_id and item.kind == "context"
                    for item in record.historical_consumers)
                or any(item.consumer_instance_id == work.instance_id and item.kind == "stream"
                       for item in record.consumer_bindings))

    def _current(self, transaction, plan, product_state):
        """Check current registry and independent exact context authority locally.

        Confirmed/adopted Product intent must agree with the current
        native binding and selected Product Type. No remote work occurs
        under this registry transaction.
        """
        work = plan.work
        record = self._products._eligible(transaction, work)
        if record is None or product_state["state"] not in ("confirmed", "adopted"):
            return None
        binding = self._products._binding(record, work)
        if (binding is None or _binding_id(binding, work.instance_id, "project") != product_state["native_id"]
                or product_state["intent"]["product_type_id"] != plan.product_type_id
                or self._authorize(record, plan, binding) is not True):
            return None
        return record, binding

    def _snapshot(self, plan, product_state):
        """Return current eligible values only after registry lock release."""
        with self._products._writer.transaction() as transaction:
            return self._current(transaction, plan, product_state)

    def initialize(self, plan: EngagementPlan, *, authorize_empty: Callable) -> None:
        """Initialize a genuinely new context intent under the shared lock.

        Require resolved Product intent and a matching active binding.
        Independent operator evidence must establish that no prior context
        intent is missing. No remote requests or registry writes occur.

        :param plan: Exact independently selected recurring context.
        :param authorize_empty: Trusted new-scope check receiving record, plan and Product.
        :raises EngagementProvisioningError: Rejected or uncertain initialization.
        """
        p = self._products
        try:
            lock, scope, product_name, name = self._scope(plan)
            with p._coordinator.acquire(lock, timeout_seconds=p._timeout):
                if _read_record(p._identity, name) is not None:
                    raise EngagementProvisioningError("engagement intent already exists")
                product_state = p._load(product_name, scope)
                selected = self._snapshot(plan, product_state)
                if selected is None:
                    raise EngagementProvisioningError("engagement initialization denied")
                record, product = selected
                if (self._context(record, plan.work) is not None
                        or self._has_prior_context(record, plan.work)
                        or authorize_empty(record, plan, product) is not True):
                    raise EngagementProvisioningError("engagement initialization denied")
                _write_record(p._identity, name, {
                    "schema_version": 1, "scope": scope, "product_id": int(product.native_id),
                    "state": "ready", "intent": None, "native_id": None},
                    create=True, mode=p._mode)
        except Exception:
            raise EngagementProvisioningError("engagement initialization rejected or uncertain") from None

    def _verify_product(self, plan, product) -> bool:
        """Independently retrieve current Type and exact Product parent."""
        p, work = self._products, plan.work
        if not p._type(work, plan.product_type_id, plan.product_type_name):
            return False
        native = _binding_id(product, work.instance_id, "project")
        return p._lookup(work, f"products/{native}/").bound_product(
            product, product_type_id=plan.product_type_id).status == "bound"

    def _empty(self, plan, product_id: int) -> bool:
        """Require normal complete empty occupancy, never adopt a name match.

        Every nonempty result (even a single valid matching context) and
        every transport or pagination exception blocks creation.
        """
        filters = {"product": str(product_id), "name": plan.engagement_name}
        client = self._products._client(plan.work, "GET", "engagements/", filters)
        empty = True
        for page in client.pages("engagements/", query=filters):
            if page:
                empty = False
        return empty

    @staticmethod
    def _verify_row(row: dict, product_id: int, *, identity=None, name=None) -> int:
        """Check the observed identity, parent and conservative context policy.

        Names are exact on initial creation, but an established native
        binding can survive a rename. Do not silently change remote
        lifecycle or deduplication policy on a subsequent run.
        """
        native = _native(row.get("id"))
        observed_name = _name(row.get("name"))
        if (_native(row.get("product")) != product_id
                or (identity is not None and native != identity)
                or (name is not None and observed_name != name)
                or row.get("deduplication_on_engagement") is not True
                or row.get("status") != "In Progress"):
            raise EngagementProvisioningError("engagement identity or policy unverified")
        return native

    @staticmethod
    def _payload(plan, product_id):
        """Build only the empirically observed explicit creation fields."""
        return {"product": product_id, "name": plan.engagement_name,
                "target_start": plan.target_start, "target_end": plan.target_end,
                "status": "In Progress", "engagement_type": "CI/CD",
                "deduplication_on_engagement": True}

    def _submit(self, plan, selected, product_state, payload) -> ConsumerBinding:
        """POST once, confirm exact returned identity and append the binding.

        All remote calls precede the short coordinated registry update.
        A possibly successful remote operation is never rolled back.
        """
        p, work = self._products, plan.work
        record, product = selected
        accepted = p._client(work, "POST", "engagements/", payload).post("engagements/", payload)
        if (type(accepted) is not AcceptedSubmission or accepted.status != 201
                or type(accepted.payload) is not dict):
            raise EngagementProvisioningError("unconfirmed engagement creation")
        native = self._verify_row(accepted.payload, payload["product"], name=payload["name"])
        path = f"engagements/{native}/"
        observed = p._client(work, "GET", path).get(path)
        self._verify_row(observed, payload["product"], identity=native, name=payload["name"])
        binding = ConsumerBinding(work.instance_id, "context", str(native), None, None)
        with p._writer.transaction() as transaction:
            if (self._current(transaction, plan, product_state) != selected
                    or self._context(record, work) is not None or self._has_prior_context(record, work)
                    or transaction.snapshot.consumer_reservations(work.instance_id, "context", str(native))):
                raise EngagementProvisioningError("engagement binding publication blocked")
            transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))
        return binding

    def provision(self, plan: EngagementPlan) -> EngagementResult:
        """Verify the stable recurring binding or create it once under durable intent.

        Missing, unresolved or mismatched shared state cannot authorize
        recreation. An unbound name match is never implicitly adopted.
        A new POST requires complete empty occupancy and current authority,
        then durable intent and independent verification before registry
        publication. No automatic retry, remote update or compensation.

        :param plan: Exact currently authorized context declaration.
        :returns: Bound, confirmed, blocked or indeterminate result.
        :raises EngagementProvisioningError: Invalid or uncertain local state.
        """
        p = self._products
        try:
            lock, scope, product_name, name = self._scope(plan)
            work = plan.work
            with p._coordinator.acquire(lock, timeout_seconds=p._timeout):
                product_state = p._load(product_name, scope)
                state = self._load(name, scope)
                if state["state"] in ("running", "indeterminate"):
                    return EngagementResult("indeterminate", reason="prior_engagement_intent")
                if state["state"] == "no_effect":
                    return EngagementResult("blocked", reason="prior_no_effect")
                selected = self._snapshot(plan, product_state)
                if selected is None:
                    return EngagementResult("blocked", reason="product_or_authority_unverified")
                record, product = selected
                product_id = _binding_id(product, work.instance_id, "project")
                existing = self._context(record, work)
                if (state["product_id"] != product_id
                        or (state["state"] == "confirmed"
                            and (existing is None or existing.native_id != str(state["native_id"])))
                        or (state["state"] == "ready" and existing is not None)):
                    return EngagementResult("indeterminate", reason="binding_mismatch")
                if not self._verify_product(plan, product):
                    return EngagementResult("indeterminate", reason="bound_product_unverified")
                if existing is not None:
                    try:
                        native = _binding_id(existing, work.instance_id, "context")
                        path = f"engagements/{native}/"
                        self._verify_row(p._client(work, "GET", path).get(path), product_id, identity=native)
                    except Exception:
                        return EngagementResult("indeterminate", reason="bound_engagement_unverified")
                    return EngagementResult("bound", existing)
                if self._has_prior_context(record, work):
                    return EngagementResult("blocked", reason="prior_context_reservation")
                try:
                    if not self._empty(plan, product_id):
                        return EngagementResult("blocked", reason="occupancy_not_clear")
                except Exception:
                    return EngagementResult("blocked", reason="occupancy_unverified")
                if self._snapshot(plan, product_state) != selected:
                    return EngagementResult("blocked", reason="eligibility_changed")
                payload = self._payload(plan, product_id)
                intent = {"attempt_id": str(uuid4()), "request_id": work.request_id,
                          "source": asdict(work.source), "payload": payload}
                running = dict(state, state="running", intent=intent)
                _write_record(p._identity, name, running, create=False, mode=p._mode)
                try:
                    permitted = self._snapshot(plan, product_state) == selected
                except Exception:
                    permitted = False
                if not permitted:
                    _write_record(p._identity, name, dict(running, state="no_effect"),
                                  create=False, mode=p._mode)
                    return EngagementResult("blocked", reason="eligibility_changed")
                try:
                    binding = self._submit(plan, selected, product_state, payload)
                except Exception:
                    _write_record(p._identity, name, dict(running, state="indeterminate"),
                                  create=False, mode=p._mode)
                    return EngagementResult("indeterminate", reason="uncertain_remote_effect")
                _write_record(p._identity, name, dict(running, state="confirmed",
                              native_id=int(binding.native_id)), create=False, mode=p._mode)
                return EngagementResult("confirmed", binding)
        except Exception:
            raise EngagementProvisioningError("engagement provisioning blocked or incomplete; inspect durable state") from None

    def _recovery_record(self, transaction, plan: EngagementPlan, product_state: dict,
                         state: dict, binding: ConsumerBinding, authorize_recovery: Callable):
        """Verify current parent, original intent and complete native reservations.

        This short registry transaction uses bounded local authority checks.
        An already published association must be the same exact binding.
        Historical context reservations and partial stream associations
        cannot be replaced or bypassed.
        """
        selected = self._current(transaction, plan, product_state)
        if selected is None:
            return None
        record, product = selected
        work = plan.work
        if (state["product_id"] != _binding_id(product, work.instance_id, "project")
                or state["intent"]["source"] != asdict(work.source)
                or state["intent"]["payload"] != self._payload(plan, state["product_id"])
                or self._has_prior_context(record, work)):
            return None
        parents = transaction.snapshot.consumer_reservations(
            work.instance_id, "project", product.native_id)
        if (len(parents) != 1 or parents[0].historical or parents[0].record != record
                or parents[0].value != product):
            return None
        existing = self._context(record, work)
        reservations = transaction.snapshot.consumer_reservations(
            work.instance_id, "context", binding.native_id)
        if existing is None:
            if reservations:
                return None
        elif (existing != binding or len(reservations) != 1 or reservations[0].historical
              or reservations[0].record != record or reservations[0].value != binding):
            return None
        if authorize_recovery(record, plan, product, _canonical(state),
                              int(binding.native_id)) is not True:
            return None
        return selected

    def reconcile(self, plan: EngagementPlan, *, expected_sha256: str, engagement_id: int,
                  quiescent: Callable, correlate: Callable,
                  authorize_recovery: Callable) -> EngagementResult:
        """Resolve original recurring context intent without remote mutation.

        Require the exact unresolved context digest and original submitted
        plan fields, a resolved Product intent and its current binding,
        independent former-owner quiescence and independently established
        causal correlation to the selected native Engagement. Current
        object existence, a name match or a durable binding is insufficient.
        The caller establishes authentic retained evidence, exact destination,
        current recovery authority and a whole-attempt deadline. Callbacks
        receive immutable canonical original intent bytes and must be
        bounded, local, nonmutating and return literal True.
        Preserve the original dates and other submitted fields without
        claiming independent remote readback of unobserved fields.

        :param plan: Original submitted context fields with current provision work.
        :param expected_sha256: Independently observed canonical context intent digest.
        :param engagement_id: Independently correlated positive native context ID.
        :param quiescent: Former-owner verifier receiving plan and intent bytes.
        :param correlate: Independent original-effect verifier receiving plan,
            intent bytes and exact candidate native ID.
        :param authorize_recovery: Current independent local relationship and
            recovery authority receiving record, plan, Product binding,
            original intent bytes and candidate native ID.
        :returns: Confirmed original binding or indeterminate with fixed reason.
        :raises EngagementProvisioningError: Invalid or uncertain local state.
        """
        p = self._products
        try:
            native = _native(engagement_id)
            lock, scope, product_name, name = self._scope(plan)
            work = plan.work
            with p._coordinator.acquire(lock, timeout_seconds=p._timeout):
                state = self._load(name, scope)
                original = _canonical(state)
                if (_hash(original) != expected_sha256
                        or state["state"] not in ("running", "indeterminate")):
                    return EngagementResult("indeterminate", reason="recovery_intent_mismatch")
                product_state = p._load(product_name, scope)
                binding = ConsumerBinding(work.instance_id, "context", str(native), None, None)
                try:
                    with p._writer.transaction() as transaction:
                        selected = self._recovery_record(
                            transaction, plan, product_state, state, binding, authorize_recovery)
                    if (selected is None or quiescent(plan, original) is not True
                            or correlate(plan, original, native) is not True):
                        return EngagementResult("indeterminate", reason="recovery_evidence_unverified")
                    record, product = selected
                    if not self._verify_product(plan, product):
                        return EngagementResult("indeterminate", reason="bound_product_unverified")
                    path = f"engagements/{native}/"
                    row = p._client(work, "GET", path).get(path)
                    self._verify_row(row, state["product_id"], identity=native,
                                     name=state["intent"]["payload"]["name"])
                    if (self._load(name, scope) != state or p._load(product_name, scope) != product_state
                            or quiescent(plan, original) is not True
                            or correlate(plan, original, native) is not True):
                        return EngagementResult("indeterminate", reason="recovery_evidence_changed")
                except Exception:
                    return EngagementResult("indeterminate", reason="recovery_evidence_unverified")

                # Once local publication begins, failure may have taken effect.
                # Retain original intent and require explicit inspection.
                with p._writer.transaction() as transaction:
                    if self._recovery_record(transaction, plan, product_state, state,
                                             binding, authorize_recovery) != selected:
                        return EngagementResult("indeterminate", reason="recovery_scope_changed")
                    expected = record
                    if self._context(record, work) is None:
                        expected = replace(record, consumer_bindings=record.consumer_bindings + (binding,))
                        transaction.update(record, expected)
                with p._writer.transaction() as transaction:
                    if self._recovery_record(transaction, plan, product_state, state,
                                             binding, authorize_recovery) != (expected, product):
                        return EngagementResult("indeterminate", reason="recovery_scope_changed")
                if (self._load(name, scope) != state or p._load(product_name, scope) != product_state
                        or quiescent(plan, original) is not True
                        or correlate(plan, original, native) is not True):
                    return EngagementResult("indeterminate", reason="recovery_evidence_changed")
                outcome = dict(state, state="confirmed", native_id=native)
                _write_record(p._identity, name, outcome, create=False, mode=p._mode)
                if self._load(name, scope) != outcome:
                    raise EngagementProvisioningError("engagement reconciliation readback differs")
                return EngagementResult("confirmed", binding)
        except Exception:
            raise EngagementProvisioningError(
                "engagement reconciliation blocked or incomplete; inspect durable state") from None
