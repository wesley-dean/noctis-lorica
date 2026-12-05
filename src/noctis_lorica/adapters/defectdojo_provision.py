"""Provision or explicitly adopt a native Product under ADR-109 and ADR-110.

Shared project intent is independent of scanner and analyzer streams.
The trusted caller supplies current local guards and an exact-target
client factory. No remote request runs under the registry lock.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from uuid import uuid4

from noctis_lorica.adapters.defectdojo_client import AcceptedSubmission, DefectDojoClient
from noctis_lorica.adapters.defectdojo_lookup import (
    DefectDojoLookup, _VERSION, _binding_id, _name, _native,
)
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.generation_order import _read_record, _write_record
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, _check
from noctis_lorica.project_registry import ConsumerBinding, ProjectRecord, SourceBinding, _identifier, _uuid
from noctis_lorica.registry_mutation import JsonRegistryWriter, NameReconciliationCommand
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.storage_preflight import StorageIdentity


_DESCRIPTION = "Noctis Lorica managed project"


class ProductProvisioningError(ApplicationError):
    """Indicate blocked or incomplete provisioning with fixed diagnostics."""


@dataclass(frozen=True, slots=True, repr=False)
class ProductResult:
    """Return a verified existing/new binding or a fixed incomplete outcome."""

    status: str
    binding: ConsumerBinding | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ProductAdoption:
    """Describe an exact operator-requested association, not an authorization.

    Both destination names are explicit observed expectations, not lookup
    keys. The remote Product may have a different name from the reserved
    application name. The trusted authorizer establishes the operator's
    identity, ownership relationship and current authority independently.
    """

    work: ProjectWork
    product_id: int
    product_name: str
    product_type_id: int
    product_type_name: str
    actor: str
    reason: str

    def __post_init__(self) -> None:
        """Reject invalid command scope, identity and audit metadata."""
        if type(self.work) is not ProjectWork or self.work.operation != "provision":
            raise ProductProvisioningError("invalid adoption work")
        _native(self.product_id)
        _native(self.product_type_id)
        for value in (self.product_name, self.product_type_name, self.actor, self.reason):
            _name(value)


class ProductProvisioner:
    """Coordinate first creation or explicit adoption for one destination/project.

    The new project-scoped lock precedes brief registry transactions.
    Existing stream locks do not serialize shared context creation. All
    participants, including future adoption and context provisioning,
    must honor this lock and unresolved intent before changing bindings.
    The caller owns external authority, verified storage, independent
    provider visibility, naming compatibility, and whole-attempt deadlines.
    """

    def __init__(self, identity: StorageIdentity, *, registry_id: str,
                 observed_version: str, client_for: Callable,
                 current_configuration: Callable, current_observation: Callable,
                 authorize: Callable, authorize_create: Callable,
                 submission_client_for: Callable | None = None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Retain explicit trusted composition; do not resolve credentials here.

        :param identity: Independently verified storage identity.
        :param registry_id: Independently expected initialized registry UUID.
        :param observed_version: Independently verified installed API version.
        :param client_for: Current exact-target client factory, receiving work,
            method, path and authorized fixed filters/body (or None).
        :param current_configuration: Current local ADR-074 settings loader.
        :param current_observation: Current independently obtained source evidence.
        :param authorize: ADR-074 exact current operation authorizer.
        :param submission_client_for: Optional independently authorized exact artifact/intent
            factory for native multipart delivery; legacy trusted compositions retain client_for.
        :param authorize_create: Local current authorization/visibility/name
            compatibility check receiving record, work, Product Type ID and Type name.
        :param timeout_seconds: Lock contention budget, not remote deadline.
        :param mode: Protected record and registry publication mode.
        :raises ProductProvisioningError: Unsupported version or invalid storage.
        """
        if (type(identity) is not StorageIdentity or type(observed_version) is not str
                or observed_version != _VERSION):
            raise ProductProvisioningError("unsupported provisioning context")
        self._identity = identity
        self._writer = JsonRegistryWriter(identity, registry_id=registry_id,
                                          timeout_seconds=timeout_seconds, mode=mode)
        self._coordinator = FilesystemCoordinator(identity)
        self._client_for = client_for
        self._submission_client_for = submission_client_for
        self._guards = dict(current_configuration=current_configuration,
                            current_observation=current_observation, authorize=authorize)
        self._authorize_create = authorize_create
        self._timeout = timeout_seconds
        self._mode = mode

    def _scope(self, work: ProjectWork) -> tuple[LockKey, list, str]:
        """Derive a fixed project lock and persistent intent filename."""
        if (type(work) is not ProjectWork or work.operation != "provision"
                or work.deployment_id != self._identity.deployment_id):
            raise ProductProvisioningError("invalid provisioning work")
        lock = LockKey("destination-project", (work.instance_id, work.project_id))
        scope = [work.deployment_id, self._identity.storage_id,
                 work.instance_id, work.project_id]
        return lock, scope, "product-provision-" + _hash(_canonical([1, *scope])) + ".json"

    def _load(self, name: str, scope: list) -> dict:
        """Read the exact existing intent; missing state is not a fresh scope."""
        row = _read_record(self._identity, name)
        if (type(row) is not dict
                or set(row) != {"schema_version", "scope", "state", "intent", "native_id"}
                or type(row["schema_version"]) is not int or row["schema_version"] != 1
                or row["scope"] != scope
                or row["state"] not in ("ready", "running", "indeterminate", "no_effect", "confirmed",
                                         "adopting", "adopted")):
            raise ProductProvisioningError("product intent missing or invalid")
        intent = row["intent"]
        if row["state"] == "ready":
            if intent is not None or row["native_id"] is not None:
                raise ProductProvisioningError("invalid initial product intent")
        elif row["state"] in ("adopting", "adopted"):
            if (type(intent) is not dict or set(intent) != {
                    "attempt_id", "request_id", "source", "name", "product_id",
                    "product_name", "product_type_id", "product_type_name", "actor", "reason"}):
                raise ProductProvisioningError("invalid adoption intent")
            _uuid(intent["attempt_id"])
            _identifier(intent["request_id"])
            if type(intent["source"]) is not dict:
                raise ProductProvisioningError("invalid adoption source")
            source = SourceBinding(**intent["source"])
            if asdict(source) != intent["source"]:
                raise ProductProvisioningError("invalid adoption source")
            for field in ("name", "product_name", "product_type_name", "actor", "reason"):
                _name(intent[field])
            _native(intent["product_id"])
            _native(intent["product_type_id"])
            if row["state"] == "adopted":
                if _native(row["native_id"]) != intent["product_id"]:
                    raise ProductProvisioningError("inconsistent adopted identity")
            elif row["native_id"] is not None:
                raise ProductProvisioningError("unexpected adoption outcome")
        else:
            if (type(intent) is not dict or set(intent) != {
                    "attempt_id", "request_id", "source", "name", "description",
                    "product_type_id", "product_type_name"}):
                raise ProductProvisioningError("invalid product intent")
            _uuid(intent["attempt_id"])
            _identifier(intent["request_id"])
            if type(intent["source"]) is not dict:
                raise ProductProvisioningError("invalid product source")
            source = SourceBinding(**intent["source"])
            if asdict(source) != intent["source"]:
                raise ProductProvisioningError("invalid product source")
            _name(intent["name"])
            if intent["description"] != _DESCRIPTION:
                raise ProductProvisioningError("invalid product description")
            _native(intent["product_type_id"])
            _name(intent["product_type_name"])
            if row["state"] == "confirmed":
                _native(row["native_id"])
            elif row["native_id"] is not None:
                raise ProductProvisioningError("unexpected product identity")
        return row

    @staticmethod
    def _binding(record, work: ProjectWork) -> ConsumerBinding | None:
        """Select only the current Product binding in the exact instance."""
        return next((item for item in record.consumer_bindings
                     if item.consumer_instance_id == work.instance_id
                     and item.kind == "project"), None)

    def _eligible(self, transaction, work: ProjectWork):
        """Recheck current lifecycle, authority and unique reserved name locally."""
        record = transaction.snapshot.by_id(work.project_id)
        decision = _check(record, work, **self._guards)
        if decision.status is not EligibilityStatus.ALLOWED:
            return None
        reservations = transaction.snapshot.name_reservations(record.allocated_name)
        if (len(reservations) != 1 or reservations[0].historical
                or reservations[0].record != record):
            return None
        return record

    def _current(self, work: ProjectWork):
        """Return a fresh authorized record only after normal registry release."""
        with self._writer.transaction() as transaction:
            return self._eligible(transaction, work)

    def initialize(self, work: ProjectWork, *, authorize_empty: Callable) -> None:
        """Initialize an independently established new provisioning scope.

        Require current eligibility and no existing/current or retired Product
        binding in that instance. Independent operator evidence must establish
        no earlier relevant operation or lost intent. Never repair missing
        history or reset an existing record through this method.

        :param work: Exact current provisioning work.
        :param authorize_empty: Trusted new-scope authority receiving record and scope.
        :raises ProductProvisioningError: Rejected or uncertain initialization.
        """
        try:
            lock, scope, name = self._scope(work)
            with self._coordinator.acquire(lock, timeout_seconds=self._timeout):
                if _read_record(self._identity, name) is not None:
                    raise ProductProvisioningError("product intent already exists")
                record = self._current(work)
                if (record is None or self._binding(record, work) is not None
                        or any(item.consumer_instance_id == work.instance_id and item.kind == "project"
                               for item in record.historical_consumers)
                        or authorize_empty(record, tuple(scope)) is not True):
                    raise ProductProvisioningError("product initialization denied")
                _write_record(self._identity, name, {"schema_version": 1, "scope": scope,
                              "state": "ready", "intent": None, "native_id": None},
                              create=True, mode=self._mode)
        except Exception:
            raise ProductProvisioningError("product intent initialization rejected or uncertain") from None

    def _client(self, work, method, path, fields=None) -> DefectDojoClient:
        """Obtain a fresh independently authorized exact-target client.

        The factory must bind current instance, credential, version, method,
        path and fields; for list GET it authorizes bounded pagination too.
        A returned provider ID does not itself authorize a detail request.
        """
        client = self._client_for(work, method, path, None if fields is None else dict(fields))
        if type(client) is not DefectDojoClient:
            raise ProductProvisioningError("invalid provisioning client")
        return client

    def _submission_client(self, work, path, fields, **submission) -> DefectDojoClient:
        """Obtain a client bound to actual artifact, running intent and prior history.

        The optional ADR-149 operational factory receives the original
        selected bytes and the native importer's immediately observed
        baseline before any credential resolution. Existing direct trusted
        adapter compositions retain their independently scoped factory.

        :param work: Exact native project work.
        :param path: Exact configured import or reimport endpoint.
        :param fields: Internally derived scalar multipart fields.
        :param submission: Exact original artifact, running intent and baseline.
        :returns: Scoped native client.
        :raises ProductProvisioningError: Invalid client composition.
        """
        if self._submission_client_for is None:
            return self._client(work, "POST", path, fields)
        client = self._submission_client_for(work, "POST", path, dict(fields), **submission)
        if type(client) is not DefectDojoClient:
            raise ProductProvisioningError("invalid submission client")
        return client

    def _lookup(self, work, path, fields=None) -> DefectDojoLookup:
        """Compose the existing GET-only semantic lookup for one target."""
        return DefectDojoLookup(self._client(work, "GET", path, fields),
                                consumer_instance_id=work.instance_id, observed_version=_VERSION)

    def _type(self, work, identity: int, expected_name: str) -> bool:
        """Verify the independently selected native Product Type and name."""
        path = f"product_types/{identity}/"
        row = self._client(work, "GET", path).get(path)
        return _native(row.get("id")) == identity and _name(row.get("name")) == expected_name

    def _permit_create(self, record, work, type_id, type_name) -> bool:
        """Require independently current visibility, name compatibility and authority."""
        return self._authorize_create(record, work, type_id, type_name) is True

    def _publish_binding(self, expected, work, binding, type_id, type_name) -> None:
        """Append only after fresh eligibility and complete reservation checks."""
        with self._writer.transaction() as transaction:
            record = self._eligible(transaction, work)
            if (record != expected or self._binding(record, work) is not None
                    or transaction.snapshot.consumer_reservations(
                        work.instance_id, "project", binding.native_id)
                    or not self._permit_create(record, work, type_id, type_name)):
                raise ProductProvisioningError("product binding publication blocked")
            transaction.update(record, replace(record, consumer_bindings=record.consumer_bindings + (binding,)))

    def verify_name_reconciliation(
        self, work: ProjectWork, expected: ProjectRecord, command: NameReconciliationCommand, *,
        product_type_id: int, product_type_name: str,
    ) -> bool:
        """Verify an already bound Product at the exact requested remote name.

        The caller holds the ADR-125 allocation and selected destination-project
        locks through subsequent publication. This read-only collaborator does
        not acquire them itself. It requires resolved shared Product intent and
        current eligibility, validates separately authorized detail and exhausted
        exact-name list observations, and never treats a name as ownership.
        Independent complete visibility, collation, syntax, related intent
        reconciliation and administrative authority remain caller preconditions.

        :param work: Current exact provision-scope read authorization context.
        :param expected: Complete expected current registry owner.
        :param command: Exact operator-requested local name change.
        :param product_type_id: Independently selected native Product Type ID.
        :param product_type_name: Independently selected current Type name.
        :returns: True only on consistent native and exact-name observations.
        """
        try:
            type_id, type_name = _native(product_type_id), _name(product_type_name)
            _, scope, name = self._scope(work)
            if (type(expected) is not ProjectRecord or type(command) is not NameReconciliationCommand
                    or command.project_id != work.project_id or command.deployment_id != work.deployment_id
                    or command.previous != expected.allocated_name or self._current(work) != expected):
                return False
            binding = self._binding(expected, work)
            if binding is None or binding not in command.bindings:
                return False
            native = _binding_id(binding, work.instance_id, "project")
            state = self._load(name, scope)
            if (state["state"] not in ("confirmed", "adopted") or state["native_id"] != native
                    or state["intent"]["product_type_id"] != type_id
                    or state["intent"]["name"] not in (expected.allocated_name, *expected.historical_names)
                    or SourceBinding(**state["intent"]["source"]) not in
                    (expected.source, *expected.historical_sources)):
                return False
            target = _name(command.target)
            if not self._type(work, type_id, type_name):
                return False
            path = f"products/{native}/"
            detail = self._client(work, "GET", path).get(path)
            if (_native(detail.get("id")) != native or _native(detail.get("prod_type")) != type_id
                    or _name(detail.get("name")) != target):
                return False
            query = {"name_exact": target}
            matches = 0
            for page in self._client(work, "GET", "products/", query).pages("products/", query=query):
                for row in page:
                    if (_native(row.get("id")) != native or _native(row.get("prod_type")) != type_id
                            or _name(row.get("name")) != target):
                        return False
                    matches += 1
                    if matches > 1:
                        return False
            return matches == 1 and self._current(work) == expected
        except Exception:
            return False

    def _submit(self, work, record, type_id, type_name) -> ConsumerBinding:
        """Submit once and independently confirm returned Product identity.

        Only the observed 201 shape with exact name, parent and ID is
        eligible. GET detail has separately selected exact scope. This
        operation does not create a Product Type or infer adoption by name.
        """
        payload = {"name": record.allocated_name, "description": _DESCRIPTION,
                   "prod_type": type_id}
        accepted = self._client(work, "POST", "products/", payload).post("products/", payload)
        if (type(accepted) is not AcceptedSubmission or accepted.status != 201
                or type(accepted.payload) is not dict):
            raise ProductProvisioningError("unconfirmed product creation")
        row = accepted.payload
        native = _native(row.get("id"))
        if _name(row.get("name")) != record.allocated_name or _native(row.get("prod_type")) != type_id:
            raise ProductProvisioningError("inconsistent product creation")
        path = f"products/{native}/"
        observed = self._client(work, "GET", path).get(path)
        if (_native(observed.get("id")) != native or _name(observed.get("name")) != record.allocated_name
                or _native(observed.get("prod_type")) != type_id):
            raise ProductProvisioningError("unconfirmed product detail")
        binding = ConsumerBinding(work.instance_id, "project", str(native), None, None)
        self._publish_binding(record, work, binding, type_id, type_name)
        return binding

    def provision(self, work: ProjectWork, *, product_type_id: int,
                  product_type_name: str) -> ProductResult:
        """Verify an existing binding or attempt a new first create once.

        Readiness is explicit. Hold the project lock across preflight,
        durable intent, one POST, detail verification, registry publication
        and intent outcome. No registry lock spans remote work. Every
        ordinary failure after possible submission is indeterminate, even
        a rejected response; interrupted execution leaves running intent.
        No automatic retry, adoption, compensation or recreation occurs.

        :param work: Exact current project and configured consumer attempt.
        :param product_type_id: Independently selected native Product Type ID.
        :param product_type_name: Independently selected configured Type name.
        :returns: Bound, confirmed, blocked or indeterminate observation.
        :raises ProductProvisioningError: Unavailable or uncertain local state.
        """
        try:
            type_id, type_name = _native(product_type_id), _name(product_type_name)
            lock, scope, name = self._scope(work)
            with self._coordinator.acquire(lock, timeout_seconds=self._timeout):
                state = self._load(name, scope)
                if state["state"] in ("running", "indeterminate", "adopting"):
                    return ProductResult("indeterminate", reason="prior_intent_unresolved")
                if state["state"] == "no_effect":
                    return ProductResult("blocked", reason="prior_no_effect")
                record = self._current(work)
                if record is None:
                    return ProductResult("blocked", reason="eligibility_denied")
                existing = self._binding(record, work)
                if state["state"] in ("confirmed", "adopted") and (
                        existing is None or existing.native_id != str(state["native_id"])
                        or state["intent"]["product_type_id"] != type_id):
                    return ProductResult("indeterminate", reason="binding_mismatch")
                if not self._type(work, type_id, type_name):
                    return ProductResult("blocked", reason="product_type_unverified")
                if existing is not None:
                    native = _binding_id(existing, work.instance_id, "project")
                    result = self._lookup(work, f"products/{native}/").bound_product(
                        existing, product_type_id=type_id)
                    if result.status != "bound":
                        return ProductResult("indeterminate", reason="bound_product_unverified")
                    return ProductResult("bound", existing)
                if (any(item.consumer_instance_id == work.instance_id and item.kind == "project"
                        for item in record.historical_consumers)
                        or any(item.consumer_instance_id == work.instance_id
                               for item in record.consumer_bindings)
                        or not self._permit_create(record, work, type_id, type_name)):
                    return ProductResult("blocked", reason="creation_not_authorized")
                occupancy = self._lookup(work, "products/", {"name_exact": record.allocated_name})
                if occupancy.product_occupancy(record.allocated_name).status != "missing":
                    return ProductResult("blocked", reason="occupancy_not_clear")
                # Recheck the exact record before recording intent, then again
                # after its durable publication, immediately before submission.
                if self._current(work) != record or not self._permit_create(record, work, type_id, type_name):
                    return ProductResult("blocked", reason="eligibility_changed")
                intent = {"attempt_id": str(uuid4()), "request_id": work.request_id,
                          "source": asdict(work.source), "name": record.allocated_name,
                          "description": _DESCRIPTION, "product_type_id": type_id, "product_type_name": type_name}
                running = dict(state, state="running", intent=intent)
                _write_record(self._identity, name, running, create=False, mode=self._mode)
                try:
                    permitted = (self._current(work) == record
                                 and self._permit_create(record, work, type_id, type_name))
                except Exception:
                    permitted = False
                if not permitted:
                    _write_record(self._identity, name, dict(running, state="no_effect"),
                                  create=False, mode=self._mode)
                    return ProductResult("blocked", reason="eligibility_changed")
                try:
                    binding = self._submit(work, record, type_id, type_name)
                except Exception:
                    _write_record(self._identity, name, dict(running, state="indeterminate"),
                                  create=False, mode=self._mode)
                    return ProductResult("indeterminate", reason="uncertain_remote_effect")
                _write_record(self._identity, name, dict(running, state="confirmed",
                                                        native_id=int(binding.native_id)),
                              create=False, mode=self._mode)
                return ProductResult("confirmed", binding)
        except Exception:
            raise ProductProvisioningError("product provisioning blocked or incomplete; inspect durable state") from None


    def _adoption_record(self, transaction, command: ProductAdoption, authorize_adoption: Callable):
        """Validate a new association under registry coordination.

        All callbacks are trusted, bounded and local under the registry
        lock. A matching name is not evidence of ownership. Historical
        reservations and partial associations cannot be overwritten.

        :param transaction: Current coordinated registry scope.
        :param command: Exact independently selected adoption request.
        :param authorize_adoption: Independent current operator and relationship check.
        :returns: Eligible record, or None when any precondition is denied.
        """
        work = command.work
        record = self._eligible(transaction, work)
        if (record is None
                or any(item.consumer_instance_id == work.instance_id
                       for item in record.consumer_bindings)
                or any(item.consumer_instance_id == work.instance_id and item.kind == "project"
                       for item in record.historical_consumers)
                or transaction.snapshot.consumer_reservations(
                    work.instance_id, "project", str(command.product_id))
                or authorize_adoption(record, command) is not True):
            return None
        return record

    def adopt(self, command: ProductAdoption, *, authorize_adoption: Callable) -> ProductResult:
        """Bind an explicitly authorized existing Product without remote mutation.

        Require an independently initialized ready intent. Verify the selected
        Product Type and Product through separately authorized native GETs.
        Recheck exact current registry record, reservations and operator
        approval before publishing the audited adoption intent and again
        under the registry lock before appending the binding. A crash or
        failure after intent publication leaves adopting state that blocks
        creation and adoption until separately reconciled. Never change
        allocated names, existing associations, history or remote objects.

        :param command: Explicit operator request for one exact native association.
        :param authorize_adoption: Trusted local current relationship and authority check.
        :returns: Adopted binding or blocked/indeterminate observation.
        :raises ProductProvisioningError: Invalid or incomplete local operation.
        """
        try:
            if type(command) is not ProductAdoption:
                raise ProductProvisioningError("explicit adoption command required")
            work = command.work
            lock, scope, name = self._scope(work)
            with self._coordinator.acquire(lock, timeout_seconds=self._timeout):
                state = self._load(name, scope)
                if state["state"] != "ready":
                    status = ("indeterminate" if state["state"] in
                              ("running", "indeterminate", "adopting") else "blocked")
                    return ProductResult(status, reason="prior_product_intent")
                with self._writer.transaction() as transaction:
                    record = self._adoption_record(transaction, command, authorize_adoption)
                if record is None:
                    return ProductResult("blocked", reason="adoption_not_authorized")
                try:
                    if not self._type(work, command.product_type_id, command.product_type_name):
                        return ProductResult("blocked", reason="product_type_unverified")
                    path = f"products/{command.product_id}/"
                    observed = self._client(work, "GET", path).get(path)
                    if (_native(observed.get("id")) != command.product_id
                            or _name(observed.get("name")) != command.product_name
                            or _native(observed.get("prod_type")) != command.product_type_id):
                        return ProductResult("blocked", reason="adoption_identity_mismatch")
                except Exception:
                    return ProductResult("blocked", reason="adoption_identity_unverified")
                with self._writer.transaction() as transaction:
                    fresh = self._adoption_record(transaction, command, authorize_adoption)
                if fresh != record:
                    return ProductResult("blocked", reason="adoption_changed")
                intent = {"attempt_id": str(uuid4()), "request_id": work.request_id,
                          "source": asdict(work.source), "name": record.allocated_name,
                          "product_id": command.product_id, "product_name": command.product_name,
                          "product_type_id": command.product_type_id,
                          "product_type_name": command.product_type_name,
                          "actor": command.actor, "reason": command.reason}
                adopting = dict(state, state="adopting", intent=intent)
                _write_record(self._identity, name, adopting, create=False, mode=self._mode)
                binding = ConsumerBinding(work.instance_id, "project", str(command.product_id), None, None)
                with self._writer.transaction() as transaction:
                    fresh = self._adoption_record(transaction, command, authorize_adoption)
                    if fresh != record:
                        raise ProductProvisioningError("adoption publication blocked")
                    transaction.update(record, replace(
                        record, consumer_bindings=record.consumer_bindings + (binding,)))
                _write_record(self._identity, name, dict(adopting, state="adopted",
                                                        native_id=command.product_id),
                              create=False, mode=self._mode)
                return ProductResult("adopted", binding)
        except Exception:
            raise ProductProvisioningError("product adoption blocked or incomplete; inspect durable state") from None

    def _recovery_record(self, transaction, work: ProjectWork, state: dict,
                         binding: ConsumerBinding, authorize_recovery: Callable):
        """Validate exact current scope and native reservations for recovery.

        The callback is a bounded local independent authority, not an
        assertion that the remote effect occurred. No remote I/O runs
        under the registry lock. A partial or historical association
        cannot be repaired by substituting a new Product.
        """
        record = self._eligible(transaction, work)
        intent = state["intent"]
        if (record is None or intent["source"] != asdict(work.source)
                or intent["name"] != record.allocated_name
                or any(item.consumer_instance_id == work.instance_id and item.kind == "project"
                       for item in record.historical_consumers)):
            return None
        existing = self._binding(record, work)
        current = tuple(item for item in record.consumer_bindings
                        if item.consumer_instance_id == work.instance_id)
        reservations = transaction.snapshot.consumer_reservations(
            work.instance_id, "project", binding.native_id)
        if existing is None:
            if current or reservations:
                return None
        elif (existing != binding or current != (binding,)
              or len(reservations) != 1 or reservations[0].historical
              or reservations[0].record != record or reservations[0].value != binding):
            return None
        if authorize_recovery(record, work, _canonical(state), int(binding.native_id)) is not True:
            return None
        return record

    def reconcile(self, work: ProjectWork, *, expected_sha256: str, product_id: int,
                  quiescent: Callable, correlate: Callable,
                  authorize_recovery: Callable) -> ProductResult:
        """Resolve interrupted Product intent using independently correlated evidence.

        Hold the project lock from exact intent read through local publication
        and normal release. Require independent former-owner quiescence and
        operation-specific evidence that the selected native Product belongs
        to this original create or explicit adoption. A retained, correlated
        create response with its exact native ID may support that evidence;
        a name match, HTTP status, absent object or durable binding alone may
        not. The caller independently establishes evidence authenticity,
        destination identity, current recovery authority and the whole-attempt
        deadline. Callbacks receive immutable original canonical intent bytes;
        they must be bounded, local, read-only and return literal True.
        No POST, name search, retry, reset or remote compensation is offered.
        Only the original source and reserved name are supported during
        unresolved recovery. Later renames of resolved bindings remain valid.

        :param work: Exact current provision-scope recovery request.
        :param expected_sha256: Independently observed canonical intent digest.
        :param product_id: Independently correlated positive native Product ID.
        :param quiescent: Former-owner verifier receiving work and intent bytes.
        :param correlate: Independent original-effect/association evidence verifier
            receiving work, intent bytes and exact candidate native ID.
        :param authorize_recovery: Current local relationship and recovery
            authority receiving record, work, intent bytes and native ID.
        :returns: Confirmed or adopted binding, or indeterminate with fixed reason.
        :raises ProductProvisioningError: Uncertain local publication or coordination.
        """
        try:
            native = _native(product_id)
            lock, scope, name = self._scope(work)
            with self._coordinator.acquire(lock, timeout_seconds=self._timeout):
                state = self._load(name, scope)
                original = _canonical(state)
                if (_hash(original) != expected_sha256
                        or state["state"] not in ("running", "indeterminate", "adopting")):
                    return ProductResult("indeterminate", reason="recovery_intent_mismatch")
                intent = state["intent"]
                adopting = state["state"] == "adopting"
                if adopting and intent["product_id"] != native:
                    return ProductResult("indeterminate", reason="recovery_identity_mismatch")
                binding = ConsumerBinding(work.instance_id, "project", str(native), None, None)
                try:
                    with self._writer.transaction() as transaction:
                        record = self._recovery_record(
                            transaction, work, state, binding, authorize_recovery)
                    if (record is None or quiescent(work, original) is not True
                            or correlate(work, original, native) is not True):
                        return ProductResult("indeterminate", reason="recovery_evidence_unverified")
                    type_id, type_name = intent["product_type_id"], intent["product_type_name"]
                    if not self._type(work, type_id, type_name):
                        return ProductResult("indeterminate", reason="product_type_unverified")
                    path = f"products/{native}/"
                    row = self._client(work, "GET", path).get(path)
                    expected_name = intent["product_name"] if adopting else intent["name"]
                    if (_native(row.get("id")) != native or _native(row.get("prod_type")) != type_id
                            or _name(row.get("name")) != expected_name):
                        return ProductResult("indeterminate", reason="recovery_identity_mismatch")
                    if (self._load(name, scope) != state or quiescent(work, original) is not True
                            or correlate(work, original, native) is not True):
                        return ProductResult("indeterminate", reason="recovery_evidence_changed")
                except Exception:
                    return ProductResult("indeterminate", reason="recovery_evidence_unverified")

                # Publication is a separate failure boundary. A failed write or
                # release may have taken effect; never retry inside this call.
                with self._writer.transaction() as transaction:
                    fresh = self._recovery_record(
                        transaction, work, state, binding, authorize_recovery)
                    if fresh != record:
                        return ProductResult("indeterminate", reason="recovery_scope_changed")
                    expected = record
                    if self._binding(record, work) is None:
                        expected = replace(record, consumer_bindings=record.consumer_bindings + (binding,))
                        transaction.update(record, expected)
                with self._writer.transaction() as transaction:
                    if self._recovery_record(
                            transaction, work, state, binding, authorize_recovery) != expected:
                        return ProductResult("indeterminate", reason="recovery_scope_changed")
                if (self._load(name, scope) != state or quiescent(work, original) is not True
                        or correlate(work, original, native) is not True):
                    return ProductResult("indeterminate", reason="recovery_evidence_changed")
                terminal = "adopted" if adopting else "confirmed"
                outcome = dict(state, state=terminal, native_id=native)
                _write_record(self._identity, name, outcome, create=False, mode=self._mode)
                if self._load(name, scope) != outcome:
                    raise ProductProvisioningError("product reconciliation readback differs")
                return ProductResult(terminal, binding)
        except Exception:
            raise ProductProvisioningError(
                "product reconciliation blocked or incomplete; inspect durable state") from None

