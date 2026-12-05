"""Compose the existing shared native parent provisioning boundaries.

ADR-145 requires independently authorized new-scope initialization,
never inferred from a missing record. No stream locks or imports occur.
"""

from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan, EngagementProvisioner
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _read_record
from noctis_lorica.project_registry import ConsumerBinding


class ReadinessError(ApplicationError):
    """Indicate invalid shared parent readiness composition."""


@dataclass(frozen=True, slots=True, repr=False)
class ParentReadiness:
    """Report independently observed outcomes, not a grant to import.

    A verified Product can survive an incomplete Engagement observation.
    An indeterminate result requires inspection, never automatic retry.
    """

    status: str
    product_status: str
    engagement_status: str
    product: ConsumerBinding | None = None
    engagement: ConsumerBinding | None = None
    reason: str | None = None


class SharedReadiness:
    """Prepare exact native parents using existing coordinated provisioners.

    Callers own current authorization, shared integrity and operation
    ownership across lock gaps. Each underlying provisioner owns its
    existing exact credential and remote request authorization. Guards
    invoked under coordination must be bounded local checks and must
    never acquire additional locks.
    """

    def __init__(self, engagements: EngagementProvisioner) -> None:
        """Reuse the existing same-storage parent composition.

        :param engagements: Independently configured Engagement provisioner.
        :raises ReadinessError: Invalid composition.
        """
        if type(engagements) is not EngagementProvisioner:
            raise ReadinessError("invalid shared readiness composition")
        self._engagements = engagements
        self._products = engagements._products

    def _observe(self, plan: EngagementPlan, guard: Callable[[], bool]) -> tuple:
        """Read both exact permanent intents and current registry under project lock.

        Absence is an observation only. Existing adapters validate the
        closed record schema; malformed records never become missing.
        """
        p, e = self._products, self._engagements
        lock, scope, product_name, engagement_name = e._scope(plan)
        with p._coordinator.acquire(lock, timeout_seconds=p._timeout):
            if guard() is not True:
                raise ReadinessError("shared parent authority unavailable")
            product = (_read_record(p._identity, product_name))
            context = (_read_record(p._identity, engagement_name))
            if product is not None:
                product = p._load(product_name, scope)
            if context is not None:
                context = e._load(engagement_name, scope)
            with p._writer.transaction() as transaction:
                record = p._eligible(transaction, plan.work)
                if record is None or guard() is not True:
                    raise ReadinessError("current project authority unavailable")
                bound = p._binding(record, plan.work)
                engagement = e._context(record, plan.work)
                if ((product is None or product["state"] == "ready")
                        and (bound is not None or context is not None
                             or any(item.consumer_instance_id == plan.work.instance_id
                                    for item in (*record.consumer_bindings, *record.historical_consumers)))):
                    raise ReadinessError("missing or conflicting Product intent")
                if ((context is None or context["state"] == "ready")
                        and (engagement is not None or e._has_prior_context(record, plan.work))):
                    raise ReadinessError("missing or conflicting Engagement intent")
                if product is not None and product["state"] in ("confirmed", "adopted"):
                    if (bound is None or bound.native_id != str(product["native_id"])
                            or product["intent"]["product_type_id"] != plan.product_type_id):
                        raise ReadinessError("Product association inconsistent")
                    owners = transaction.snapshot.consumer_reservations(
                        plan.work.instance_id, "project", bound.native_id)
                    if len(owners) != 1 or owners[0].historical or owners[0].record != record:
                        raise ReadinessError("Product ownership inconsistent")
                if context is not None:
                    if (product is None or product["state"] not in ("confirmed", "adopted")
                            or context["product_id"] != product["native_id"]):
                        raise ReadinessError("Engagement parent inconsistent")
                    if context["state"] == "confirmed":
                        if engagement is None or engagement.native_id != str(context["native_id"]):
                            raise ReadinessError("Engagement association inconsistent")
                        owners = transaction.snapshot.consumer_reservations(
                            plan.work.instance_id, "context", engagement.native_id)
                        if len(owners) != 1 or owners[0].historical or owners[0].record != record:
                            raise ReadinessError("Engagement ownership inconsistent")
                if guard() is not True:
                    raise ReadinessError("shared parent authority changed")
        return product, context, bound, engagement

    def prepare(
        self, plan: EngagementPlan, *, authorize: Callable[[EngagementPlan], bool],
        integrity_verified: Callable[[], bool], initialize_product: bool = False,
        initialize_engagement: bool = False, authorize_empty_product: Callable | None = None,
        authorize_empty_engagement: Callable | None = None,
    ) -> ParentReadiness:
        """Verify or prepare the exact shared parents once, preserving partial results.

        Explicit initialization is permitted only for an observed absent
        intent and separately authorized genuinely new scope. An existing
        intent with an initialization request is a stale selection; do not
        reinterpret it as permission to continue. Recheck current guards
        across the existing coordination boundaries; never retry an error.

        :param plan: Exact current native parent and provisioning work plan.
        :param authorize: Independent current authority for this exact plan.
        :param integrity_verified: Independent shared integrity and ownership.
        :param initialize_product: Explicit new Product scope selection.
        :param initialize_engagement: Explicit new Engagement scope selection.
        :param authorize_empty_product: Independent no-prior-Product-intent proof.
        :param authorize_empty_engagement: Independent no-prior-context-intent proof.
        :returns: Structured readiness and independently observed parent bindings.
        :raises ReadinessError: Invalid explicit initialization declaration.
        """
        if (type(plan) is not EngagementPlan or type(initialize_product) is not bool
                or type(initialize_engagement) is not bool
                or initialize_product != callable(authorize_empty_product)
                or initialize_engagement != callable(authorize_empty_engagement)
                or (authorize_empty_product is not None and not callable(authorize_empty_product))
                or (authorize_empty_engagement is not None and not callable(authorize_empty_engagement))
                or not callable(authorize) or not callable(integrity_verified)):
            raise ReadinessError("invalid explicit parent readiness selection")

        def guard() -> bool:
            """Check independent bounded local authority and integrity."""
            try:
                return integrity_verified() is True and authorize(plan) is True
            except Exception:
                return False

        product_status, engagement_status = "not_attempted", "not_attempted"
        product_binding = None
        p, e = self._products, self._engagements

        def result(status, reason):
            """Preserve only a previously independently verified Product observation."""
            return ParentReadiness(status, product_status, engagement_status,
                                   product=product_binding, reason=reason)

        if not guard():
            return result("blocked", "authority_unavailable")
        try:
            product, context, _, _ = self._observe(plan, guard)
            if ((initialize_product and product is not None)
                    or (initialize_engagement and context is not None)):
                return result("blocked", "initialization_selection_stale")
            if product is None:
                if not initialize_product:
                    return result("blocked", "product_intent_missing")
                p.initialize(plan.work, authorize_empty=lambda *args:
                             guard() and authorize_empty_product(*args) is True)
                product, context, _, _ = self._observe(plan, guard)
                if product is None or product["state"] != "ready":
                    return result("indeterminate", "product_initialization_unverified")
            if product["state"] not in ("ready", "confirmed", "adopted"):
                product_status = "blocked" if product["state"] == "no_effect" else "indeterminate"
                return result(product_status, "product_intent_unresolved")
            if not guard():
                return result("blocked", "authority_unavailable")
            product_status = "indeterminate"
            outcome = p.provision(plan.work, product_type_id=plan.product_type_id,
                                  product_type_name=plan.product_type_name)
            product_status = outcome.status
            if outcome.status not in ("bound", "confirmed"):
                return result("blocked" if outcome.status == "blocked" else "indeterminate",
                              "product_not_ready")
            product, context, bound, _ = self._observe(plan, guard)
            if (product is None or product["state"] not in ("confirmed", "adopted")
                    or type(outcome.binding) is not ConsumerBinding or outcome.binding != bound):
                product_status = "indeterminate"
                return result("indeterminate", "product_confirmation_unverified")
            product_binding = bound
            if context is None:
                if not initialize_engagement:
                    return result("blocked", "engagement_intent_missing")
                e.initialize(plan, authorize_empty=lambda *args:
                             guard() and authorize_empty_engagement(*args) is True)
                product, context, bound, _ = self._observe(plan, guard)
                if context is None or context["state"] != "ready" or bound != product_binding:
                    return result("indeterminate", "engagement_initialization_unverified")
            if context["state"] not in ("ready", "confirmed"):
                engagement_status = "blocked" if context["state"] == "no_effect" else "indeterminate"
                return result(engagement_status, "engagement_intent_unresolved")
            if not guard():
                return result("blocked", "authority_unavailable")
            engagement_status = "indeterminate"
            outcome = e.provision(plan)
            engagement_status = outcome.status
            if outcome.status not in ("bound", "confirmed"):
                return result("blocked" if outcome.status == "blocked" else "indeterminate",
                              "engagement_not_ready")
            product, context, bound, engagement = self._observe(plan, guard)
            if (product is None or product["state"] not in ("confirmed", "adopted")
                    or context is None or context["state"] != "confirmed" or bound != product_binding
                    or type(outcome.binding) is not ConsumerBinding or outcome.binding != engagement
                    or not guard()):
                engagement_status = "indeterminate"
                return result("indeterminate", "parent_confirmation_unverified")
            return ParentReadiness("ready", product_status, engagement_status, bound, engagement)
        except Exception:
            # Prior successful Product verification remains historical evidence,
            # not a current authorization or proof of Engagement readiness.
            return result("indeterminate", "parent_readiness_unavailable")
