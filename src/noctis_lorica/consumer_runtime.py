"""Compose an independently authorized named-consumer runtime (ADR-150).

Use the protected operator plan/evidence and existing native boundaries.
No source network access, implicit recovery, alternative destination,
or automatic retry. Operator supervision remains an external requirement.
"""

import re
from collections.abc import Mapping
from dataclasses import replace
from datetime import timezone
from pathlib import Path
from uuid import uuid4

from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan, EngagementProvisioner
from noctis_lorica.adapters.defectdojo_provision import ProductProvisioner, _DESCRIPTION
from noctis_lorica.adapters.defectdojo_stream import StreamKey
from noctis_lorica.adapters.defectdojo_test import TestBindings, TestPlan
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.consumer_authority import ConsumerAuthorityPlan
from noctis_lorica.consumer_evidence import ConsumerEvidence, _now
from noctis_lorica.consumer_phase import ConsumerPhase, ConsumerWork, ParentWork
from noctis_lorica.consumer_transport import ConsumerTransport, TransportRequest
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.credentials import OperationContext
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.generation_order import _read_record
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, _check
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.registry_reader import JsonRegistryReader, _root
from noctis_lorica.remote_operation import RemoteOperation
from noctis_lorica.retry_plan import ArtifactReference, RetryUnit, SourceEvidence
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.storage_preflight import StorageIdentity
from noctis_lorica.stream_order import StreamOrdering


class ConsumerRuntimeError(ApplicationError):
    """Indicate rejected or incomplete runtime selection without reflecting data."""


class ConsumerRuntime:
    """One independently selected, sequential invocation, with no ambient grants.

    Initial selection corroborates all protected evidence before any local
    initialization or native call. Current guard checks remain distinct
    from live native confirmation and external supervision.
    """

    def __init__(self, plan: ConsumerAuthorityPlan, *, expected_scope, expected_sha256,
                 identity: StorageIdentity, authority_path: Path, authority_sha256: str,
                 evidence_directory: Path, current_deployment, environment: Mapping[str, str],
                 validate_plugin_settings, clock=_now, timeout_seconds=30,
                 known_credentials=()):
        """Retain explicit operator selections and validate original protected evidence.

        :param plan: Explicit protected operator plan.
        :param expected_scope: Independently selected invocation identity.
        :param expected_sha256: Independent raw plan digest.
        :param identity: Independently observed storage identity.
        :param authority_path: Independent protected authority file.
        :param authority_sha256: Independent raw authority digest.
        :param evidence_directory: Independently protected issuer records.
        :param current_deployment: Trusted fresh fully resolved deployment loader.
        :param environment: Explicit live credential environment mapping.
        :param validate_plugin_settings: Trusted integration settings validator.
        :param clock: Trusted aware UTC time supplier.
        :param timeout_seconds: Existing local contention budget, not external deadline.
        :param known_credentials: Already-known disclosure sentinels, no lookup.
        :raises ConsumerRuntimeError: Invalid or unavailable startup evidence.
        """
        try:
            if (type(identity) is not StorageIdentity or not isinstance(environment, Mapping)
                    or not callable(validate_plugin_settings)):
                raise ConsumerRuntimeError("invalid runtime composition")
            self._identity, self._scope, self._plan = identity, expected_scope, plan
            self._current_deployment, self._validator = current_deployment, validate_plugin_settings
            self._clock, self._timeout, self._known = clock, timeout_seconds, known_credentials
            self._runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings,
                                  timeout_seconds=timeout_seconds)
            self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings,
                                           timeout_seconds=timeout_seconds)
            self._ordering = StreamOrdering(identity, validate_plugin_settings=validate_plugin_settings,
                                             timeout_seconds=timeout_seconds)
            self._reader = JsonRegistryReader(identity, registry_id=expected_scope.registry_id)
            self._coordinator = FilesystemCoordinator(identity)
            self._evidence = ConsumerEvidence(plan, authority_path=authority_path,
                authority_sha256=authority_sha256, evidence_directory=evidence_directory,
                identity=identity, current_deployment=current_deployment, clock=clock,
                known_credentials=known_credentials)
            self._header = self._runs.load(expected_scope.run_id,
                expected_sha256=expected_scope.header_sha256, known_credentials=known_credentials)
            plan.select(expected_scope=expected_scope, expected_sha256=expected_sha256,
                        header=self._header, current_deployment=current_deployment(),
                        verify_evidence=self._evidence.verify,
                        validate_plugin_settings=validate_plugin_settings, known_credentials=known_credentials)
            self._value = plan.document()
            self._refs = {ref.path: ref for ref in plan.references}
            self._select_header()
            self._settings = self._value["consumer"]["settings"]
            self._projects, self._works, self._native, self._parents = {}, {}, {}, {}
            self._source_map, self._prior = {}, {}
            self._used = False
            self._build()
            self._transport = ConsumerTransport(plan, identity=identity,
                stream_work=tuple((work.plan.work, work.plan.stream) for work in self._works.values()
                                  if work.plan is not None),
                current_deployment=current_deployment, current_evidence=self._evidence.current,
                authorize=self._request, environment=environment,
                validate_plugin_settings=validate_plugin_settings)
            products = ProductProvisioner(identity, registry_id=expected_scope.registry_id,
                observed_version=self._value["consumer"]["observed_version"],
                client_for=self._transport.client_for, submission_client_for=self._transport.submission_client,
                current_configuration=self._configuration, current_observation=self._observation,
                authorize=self._authorize_record, authorize_create=self._authorize_product,
                timeout_seconds=timeout_seconds)
            engagements = EngagementProvisioner(products, authorize_engagement=self._authorize_engagement)
            bindings = TestBindings(engagements, authorize_stream=self._authorize_stream,
                                    validate_plugin_settings=validate_plugin_settings)
            remote = RemoteOperation(identity, clock=self._timestamp,
                validate_plugin_settings=validate_plugin_settings, timeout_seconds=timeout_seconds)
            self._phase = ConsumerPhase(bindings, remote, validate_plugin_settings=validate_plugin_settings)
        except Exception:
            raise ConsumerRuntimeError("named consumer runtime selection rejected") from None

    def _select_header(self):
        """Require an ordinary original run; replay has a separate explicit entry."""
        if self._header.document()["schema_version"] != 1:
            raise ConsumerRuntimeError("derived run requires explicit replay execution")

    def _delivery_operation(self):
        """Return the original named-consumer work operation."""
        return "import"

    def _timestamp(self):
        """Return current canonical UTC seconds with microseconds for checkpoint history."""
        now = self._clock()
        if now.tzinfo is None:
            raise ConsumerRuntimeError("untrusted runtime clock")
        return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def _claim(self, *path):
        """Recheck one independently selected current evidence claim."""
        ref = self._refs.get(tuple(path))
        return ref is not None and self._evidence.current(self._plan, ref)

    def _shared(self):
        """Reobserve exact local storage and current external supervisor authority."""
        try:
            with _root(self._identity):
                return all(self._claim("evidence", name) for name in
                           ("operation_authority", "expected_coverage", "installation",
                            "provider_qualification", "protection", "containment_policy"))
        except Exception:
            return False

    def _run_authority(self, header):
        """Check selected original header without reacquiring run-allocation."""
        return header == self._header and self._shared()

    def _adapter(self, header, old, new):
        """Reobserve selected installed content and independently qualified current instance."""
        ref = self._refs[("evidence", "installation")]
        return (self._run_authority(header) and old == new
                and new["id"] == self._scope.consumer_instance_id
                and self._evidence.verify(self._plan, ref)
                and self._claim("evidence", "provider_qualification"))

    def _configuration(self, _record):
        """Validate fresh resolved deployment and exact pinned configuration."""
        value = self._current_deployment()
        if _hash(_canonical(value)) != self._value["current_deployment_sha256"]:
            raise ConsumerRuntimeError("current configuration differs")
        return ForgeConfiguration(value, validate_plugin_settings=self._validator)

    def _observation(self, record):
        """Supply exact independently obtained current local source observation."""
        index, row, context, observed = self._projects[record.project_id]
        if not self._claim("projects", str(index), "evidence", "current_source"):
            raise ConsumerRuntimeError("current source evidence withdrawn")
        return context, observed

    def _project_authority(self, record, work):
        """Require exact selected project/work, independent current scope and inventory."""
        try:
            index, row, context, observed = self._projects[work.project_id]
            if (record.project_id != work.project_id or record.source != observed.source
                    or record.metadata != observed.metadata
                    or work.deployment_id != self._scope.deployment_id
                    or work.instance_id != self._scope.consumer_instance_id
                    or not self._shared()
                    or not all(self._claim("projects", str(index), "evidence", name)
                               for name in ("current_source", "native_parent_scope", "stream_inventory"))):
                return False
            retained = {(binding.scanner_instance_id, binding.analyzer_id)
                        for binding in (*record.consumer_bindings, *record.historical_consumers)
                        if binding.consumer_instance_id == work.instance_id and binding.kind == "stream"}
            if not retained <= {(i["scanner_instance_id"], i["analyzer_id"]) for i in row["inventory"]}:
                return False
            if work.operation == "provision":
                return self._parents[work.project_id].plan.work == work
            key, pos, selected = self._native[work]
            return (work == self._works[key].plan.work
                    and self._claim("streams", str(pos), "evidence", "stream_authority")
                    and self._claim("streams", str(pos), "evidence", "freshness"))
        except Exception:
            return False

    def _authorize_record(self, record, work, context, observed):
        """Authorize only selected work from the actual current record and observation."""
        return (self._project_authority(record, work)
                and self._projects[record.project_id][2:] == (context, observed))

    def _eligible(self, record, work):
        """Apply existing governed current lifecycle and source policy."""
        return _check(record, work, current_configuration=self._configuration,
                      current_observation=self._observation, authorize=self._authorize_record).status

    def _intent(self, project_id, kind):
        """Observe one permanent parent intent without a new lock acquisition."""
        scope = [self._scope.deployment_id, self._scope.storage_id,
                 self._scope.consumer_instance_id, project_id]
        return _read_record(self._identity, kind + "-provision-" + _hash(_canonical([1, *scope])) + ".json")

    def _parent_native(self, record, kind):
        """Observe exact current parent binding, including a verified new local binding."""
        row = self._projects[record.project_id][1]
        field = "product_id" if kind == "project" else "engagement_id"
        label = "product" if kind == "project" else "engagement"
        binding = next((b for b in record.consumer_bindings
                        if b.slot == (self._scope.consumer_instance_id, kind, None, None)), None)
        if binding is None:
            if row[field] is not None:
                raise ConsumerRuntimeError("selected parent binding absent")
            return None
        native = int(binding.native_id)
        if str(native) != binding.native_id or not 1 <= native < 2**63:
            raise ConsumerRuntimeError("invalid native parent")
        if row[field] is not None:
            if native != row[field]:
                raise ConsumerRuntimeError("selected parent binding changed")
        else:
            state = self._intent(record.project_id, label)
            # Native publication can precede terminal parent intent. Only
            # the actual retained receipt can authorize this short interval.
            work = self._parents[record.project_id].plan.work
            if (state is None or state["intent"]["request_id"] != work.request_id
                    or not ((state["state"] == "confirmed" and state["native_id"] == native)
                            or (state["state"] == "running"
                                and self._transport.candidate_receipt(work, kind, native)))):
                raise ConsumerRuntimeError("unselected parent binding")
        return native

    def _reservation(self, snapshot, record, kind, native, slot):
        """Require an exact current reservation or no reservation for a new candidate."""
        matches = snapshot.consumer_reservations(self._scope.consumer_instance_id, kind, str(native))
        active = next((b for b in record.consumer_bindings if b.slot == slot), None)
        if active is None:
            return not matches
        return (active.native_id == str(native) and len(matches) == 1 and not matches[0].historical
                and matches[0].record == record and matches[0].value == active)

    def _candidate(self, snapshot, record, work, kind, native):
        """Require planned binding or actual receipt candidate, with exclusive ownership."""
        if type(native) is not int or not 1 <= native < 2**63:
            return False
        if kind == "stream":
            key, pos, row = self._native[work]
            slot = (work.instance_id, kind, key.scanner_instance_id, key.analyzer_id)
            if row["native_test_id"] is not None:
                permitted = row["native_test_id"] == native and any(
                    b.slot == slot and b.native_id == str(native) for b in record.consumer_bindings)
            else:
                permitted = self._transport.candidate_receipt(work, kind, native)
        else:
            slot = (work.instance_id, kind, None, None)
            bound = self._parent_native(record, kind)
            parent_work = self._parents[record.project_id].plan.work
            permitted = bound == native if bound is not None else (
                work.operation == "provision" and self._transport.candidate_receipt(parent_work, kind, native))
        return permitted and self._reservation(snapshot, record, kind, native, slot)

    def _authorize_product(self, record, work, type_id, type_name):
        """Authorize only the exact selected new Product policy."""
        row = self._projects[record.project_id][1]
        return (self._project_authority(record, work) and row["product_id"] is None
                and type_id == row["product_type_id"] and type_name == self._settings["product_type"])

    def _authorize_engagement(self, record, plan, product):
        """Authorize exact recurring context and current verified Product."""
        try:
            return (self._parents[record.project_id].plan == plan
                    and self._project_authority(record, plan.work)
                    and self._parent_native(record, "project") == int(product.native_id))
        except Exception:
            return False

    def _authorize_stream(self, record, plan):
        """Require the independently selected native stream and actual current parent identities."""
        try:
            key, pos, row = self._native[plan.work]
            return (self._works[key].plan == plan and self._project_authority(record, plan.work)
                    and self._parent_native(record, "project") is not None
                    and self._parent_native(record, "context") is not None)
        except Exception:
            return False

    def _request(self, request):
        """Authorize exact native request from independently selected state, not arbitrary paths.

        Dynamic candidate IDs require an actual receipt from this invocation
        and no conflicting current or retired reservation; semantic native
        verification remains in the existing adapter. No remote read occurs here.
        """
        try:
            if type(request) is not TransportRequest or request.plan_sha256 != self._plan.sha256:
                return False
            work, path, fields = request.work, request.path, _decode(request.fields)
            snapshot = self._reader.read()
            record = snapshot.by_id(work.project_id)
            if self._eligible(record, work) is not EligibilityStatus.ALLOWED:
                return False
            project = self._projects[record.project_id][1]
            if request.method == "GET":
                match = re.fullmatch(r"(product_types|products|engagements|tests)/([1-9][0-9]{0,18})/", path)
                if match is not None and not fields:
                    kind, native = match[1], int(match[2])
                    if kind == "product_types":
                        return native == project["product_type_id"]
                    return self._candidate(snapshot, record, work,
                        {"products": "project", "engagements": "context", "tests": "stream"}[kind], native)
                if work.operation == "provision":
                    if path == "products/":
                        return fields == {"name_exact": record.allocated_name} and project["product_id"] is None
                    if path == "engagements/":
                        product = self._parent_native(record, "project")
                        return (product is not None and project["engagement_id"] is None
                                and fields == {"product": str(product), "name": self._settings["engagement"]})
                    return False
                key, pos, row = self._native[work]
                native_plan = self._works[key].plan
                if path == "tests/":
                    engagement = self._parent_native(record, "context")
                    return (engagement is not None and row["native_test_id"] is None
                            and fields == {"engagement": str(engagement), "title": native_plan.title})
                if path in ("test_imports/", "findings/") and set(fields) == {"test"}:
                    native = int(fields["test"])
                    return str(native) == fields["test"] and self._candidate(snapshot, record, work, "stream", native)
                return False
            if request.method != "POST":
                return False
            if work.operation == "provision":
                if path == "products/":
                    return (self._parent_native(record, "project") is None
                            and self._authorize_product(record, work, project["product_type_id"],
                                                        self._settings["product_type"])
                            and fields == {"name": record.allocated_name, "description": _DESCRIPTION,
                                           "prod_type": project["product_type_id"]})
                if path == "engagements/":
                    product = self._parent_native(record, "project")
                    return (product is not None and self._parent_native(record, "context") is None
                            and fields == EngagementProvisioner._payload(self._parents[record.project_id].plan, product))
                return False
            key, pos, row = self._native[work]
            running = request.running
            if running is None or not self._checkpoint_authority(self._works[key], running):
                return False
            bindings = running.current["bindings"]
            product = self._parent_native(record, "project")
            engagement = self._parent_native(record, "context")
            if (product is None or engagement is None or bindings["project"] != str(product)
                    or bindings["context"] != str(engagement)):
                return False
            if row["native_test_id"] is None:
                slot = (work.instance_id, "stream", key.scanner_instance_id, key.analyzer_id)
                active = next((b for b in record.consumer_bindings if b.slot == slot), None)
                return (path == self._settings["import_path"] and bindings["stream"] is None
                        and (active is None or self._candidate(snapshot, record, work, "stream", int(active.native_id))))
            return (path == self._settings["reimport_path"]
                    and bindings["stream"] == str(row["native_test_id"])
                    and self._candidate(snapshot, record, work, "stream", row["native_test_id"]))
        except Exception:
            return False

    def _build(self):
        """Derive all exact work from the selected plan; never from directory enumeration."""
        scope = self._scope
        for index, row in enumerate(self._value["projects"]):
            context = OperationContext(**row["source_context"])
            observed = row["observation"]
            source = SourceBinding(context.forge_instance_id, observed["native_id"])
            observation = SourceObservation(source, SourceMetadata(observed["namespace"], observed["name"],
                observed["archived"]), observed["clone_url"], observed["default_branch"],
                observed["fork"], observed["private"])
            self._projects[row["project_id"]] = (index, row, context, observation)
            required = any(s["required"] for s in self._value["streams"] if s["project_id"] == row["project_id"])
            work = ProjectWork(scope.deployment_id, row["project_id"], source, "provision",
                               scope.consumer_instance_id, str(uuid4()), required)
            parent = EngagementPlan(work, row["product_type_id"], self._settings["product_type"],
                self._settings["engagement"], row["target_start"], row["target_end"])
            def empty(kind, pos=index, selected=row["project_id"]):
                return lambda record, *args: (record.project_id == selected
                    and self._claim("projects", str(pos), "initialize", kind)
                    and self._project_authority(record, self._parents[selected].plan.work))
            product, engagement = (row["initialize"][kind] is not None for kind in ("product", "engagement"))
            self._parents[row["project_id"]] = ParentWork(parent, product, engagement,
                empty("product") if product else None, empty("engagement") if engagement else None)
        for pos, row in enumerate(self._value["streams"]):
            index, project, context, observed = self._projects[row["project_id"]]
            key = CheckpointKey(scope.deployment_id, scope.run_id, "consume", "consume_sarif",
                project_id=row["project_id"], instance_id=scope.consumer_instance_id,
                scanner_instance_id=row["scanner_instance_id"], analyzer_id=row["analyzer_id"])
            native = None
            artifact = row["artifact"]
            reference = None
            if artifact is not None:
                generation = GenerationIdentity(scope.deployment_id, artifact["run_id"], key.project_id,
                                                key.scanner_instance_id, artifact["generation_id"])
                reference = ArtifactReference(generation, artifact["source_header_sha256"],
                    artifact["source_checkpoint_sha256"], artifact["manifest_sha256"],
                    artifact["artifact_path"], artifact["artifact_sha256"])
                if generation not in self._source_map:
                    original = self._runs.load(generation.run_id, expected_sha256=reference.source_header_sha256,
                                               known_credentials=self._known)
                    scan_key = CheckpointKey(scope.deployment_id, generation.run_id, "scan", "scan",
                                             project_id=key.project_id, instance_id=key.scanner_instance_id)
                    scan = self._store.load(scan_key, known_credentials=self._known)
                    publisher = GenerationPublisher(self._identity, timeout_seconds=self._timeout)
                    with publisher.lock(generation):
                        manifest, digest, canonical = inspect_generation(self._identity, key.project_id,
                            generation.run_id, generation.generation_id, expected_sha256=reference.manifest_sha256,
                            quiescent=self._shared)
                    if (scan.sha256 != reference.source_checkpoint_sha256
                            or scan.header_sha256 != original.sha256 or not canonical
                            or digest != reference.manifest_sha256 or manifest.identity != generation):
                        raise ConsumerRuntimeError("original source selection differs")
                    self._source_map[generation] = SourceEvidence(scan, manifest)
            if reference is not None and row["test_type_id"] is not None:
                work = ProjectWork(scope.deployment_id, key.project_id, observed.source, self._delivery_operation(),
                                   scope.consumer_instance_id, str(uuid4()), row["required"])
                stream = StreamKey(scope.consumer_instance_id, key.project_id,
                                   key.scanner_instance_id, key.analyzer_id)
                inventory = tuple(StreamKey(scope.consumer_instance_id, key.project_id,
                    i["scanner_instance_id"], i["analyzer_id"]) for i in project["inventory"])
                native = TestPlan(work, stream, project["product_type_id"], self._settings["product_type"], inventory)
                self._native[work] = (key, pos, row)
            # Eligibility and freshness are evaluated from actual current evidence
            # after all maps exist; no unconditional admission flag.
            unit = RetryUnit(key, row["required"], EligibilityStatus.DENIED, False, False, reference)
            self._works[key] = ConsumerWork(unit, row["checkpoint_sha256"], native, row["test_type_id"])
        snapshot = self._reader.read()
        for pos, (key, work) in enumerate(self._works.items()):
            record = snapshot.by_id(key.project_id)
            if work.plan is not None:
                eligibility = self._eligible(record, work.plan.work)
            else:
                # An optional excluded obligation still requires exact current
                # source-policy evaluation. Never infer exclusion from missing SARIF.
                parent = self._parents[key.project_id].plan.work
                eligibility = _check(record, replace(parent, required=work.unit.required),
                    current_configuration=self._configuration, current_observation=self._observation,
                    authorize=lambda rec, candidate, ctx, obs: self._authorize_record(rec, parent, ctx, obs)).status
            current = self._claim("streams", str(pos), "evidence", "stream_authority")
            fresh = self._claim("streams", str(pos), "evidence", "freshness")
            independent = current and self._claim("evidence", "containment_policy")
            self._works[key] = replace(work, unit=replace(work.unit, eligibility=eligibility,
                independent=independent, fresh=fresh and work.unit.artifact is not None))

    def _initialize(self):
        """Validate complete exact prior checkpoint selection before any explicit creation."""
        records = self._store.inventory(self._scope.run_id, header_sha256=self._scope.header_sha256,
            expected_keys=(), authorize=self._run_authority, integrity_verified=self._shared,
            quiescent=self._shared, known_credentials=self._known)
        observed = {c.key: c for c in records if c.key.remote and c.key.instance_id == self._scope.consumer_instance_id}
        if set(observed) - set(self._works):
            raise ConsumerRuntimeError("unexpected named consumer checkpoint")
        for key, work in self._works.items():
            prior = observed.get(key)
            if (None if prior is None else prior.sha256) != work.checkpoint_sha256:
                raise ConsumerRuntimeError("selected checkpoint changed")
        for pos, (key, work) in enumerate(tuple(self._works.items())):
            row = self._value["streams"][pos]
            prior = observed.get(key)
            initialize = row["initialize"]
            if any(value is not None for value in initialize.values()):
                if (work.plan is None or work.unit.eligibility is not EligibilityStatus.ALLOWED
                        or not work.unit.fresh or not work.unit.independent
                        or not self._shared()):
                    raise ConsumerRuntimeError("explicit initialization unavailable")
                # Existing project -> stream order for local initialization.
                lock = LockKey("destination-project", (key.instance_id, key.project_id))
                with self._coordinator.acquire(lock, timeout_seconds=self._timeout):
                    record = self._reader.read().by_id(key.project_id)
                    if self._eligible(record, work.plan.work) is not EligibilityStatus.ALLOWED:
                        raise ConsumerRuntimeError("initialization scope changed")
                    if initialize["ordering"] is not None:
                        if (prior is not None and prior.state != "pending"
                                or not self._claim("streams", str(pos), "initialize", "ordering")
                                or any(b.slot == work.plan.stream.slot
                                       for b in (*record.consumer_bindings, *record.historical_consumers))):
                            raise ConsumerRuntimeError("ordering initialization denied")
                        self._ordering.initialize(key, authorize_empty=lambda scope:
                            tuple(self._ordering._scope(key)) == scope
                            and self._claim("streams", str(pos), "initialize", "ordering")
                            and self._shared())
                    if initialize["checkpoint"] is not None:
                        if prior is not None or not self._claim("streams", str(pos), "initialize", "checkpoint"):
                            raise ConsumerRuntimeError("checkpoint initialization denied")
                        # Creation is atomic under the existing run-allocation lock.
                        prior = self._store.create(key, header_sha256=self._scope.header_sha256,
                            timestamp=self._timestamp(), known_credentials=self._known)
                        self._works[key] = replace(work, checkpoint_sha256=prior.sha256)
            self._prior[key] = prior

    def _checkpoint_authority(self, work, checkpoint):
        """Allow only the selected exact prior or its one current running append."""
        try:
            key = work.unit.key
            prior = self._prior[key]
            if (prior is None or checkpoint is None or checkpoint.key != key
                    or checkpoint.header_sha256 != self._scope.header_sha256
                    or self._store.load(key, known_credentials=self._known) != checkpoint):
                return False
            if checkpoint == prior:
                return True
            old, new = prior.document()["history"], checkpoint.document()["history"]
            return (checkpoint.state == "running" and len(new) == len(old) + 1 and new[:-1] == old
                    and checkpoint.current["generation"] == work.unit.artifact.event())
        except Exception:
            return False

    def _work_authority(self, header, work, checkpoint):
        """Bind current eligibility and actual selected checkpoint to exact stream work."""
        try:
            return (self._run_authority(header) and self._works[work.unit.key] == work
                    and work.plan is not None and self._checkpoint_authority(work, checkpoint)
                    and self._eligible(self._reader.read().by_id(work.unit.key.project_id),
                                       work.plan.work) is EligibilityStatus.ALLOWED)
        except Exception:
            return False

    def _source_authority(self, header, work, source):
        """Check exact selected original publication without nested storage locks."""
        try:
            key, pos, row = self._native[work.plan.work]
            ref = work.unit.artifact
            return (self._shared() and self._works[key] == work
                    and self._claim("streams", str(pos), "evidence", "freshness")
                    and header.sha256 == ref.source_header_sha256
                    and source == self._source_map[ref.generation]
                    and source.checkpoint.sha256 == ref.source_checkpoint_sha256
                    and source.manifest.sha256 == ref.manifest_sha256)
        except Exception:
            return False

    def _freshness(self, plan, running, selected):
        """Recheck exact selected artifact and current work; ordering is independently enforced."""
        try:
            key, pos, row = self._native[plan.work]
            work = self._works[key]
            ref = work.unit.artifact
            return (self._work_authority(self._header, work, running)
                    and self._claim("streams", str(pos), "evidence", "freshness")
                    and (selected.generation, selected.manifest_sha256, selected.path, selected.sha256)
                    == (ref.generation, ref.manifest_sha256, ref.artifact_path, ref.artifact_sha256))
        except Exception:
            return False

    def _authorize_candidate(self, plan, running, native, parser):
        """Independently authorize exact selected or actual new native candidate and Type."""
        try:
            key, pos, row = self._native[plan.work]
            work = self._works[key]
            snapshot = self._reader.read()
            record = snapshot.by_id(key.project_id)
            return (type(parser) is int and parser == row["test_type_id"]
                    and self._work_authority(self._header, work, running)
                    and self._candidate(snapshot, record, plan.work, "stream", native))
        except Exception:
            return False

    def _contained(self, outcome):
        """Continue only after demonstrably local blocked or known no-effect work.

        Unknown remote effect, unknown parent state or lost shared protection
        stops all admission. Distinct projects alone are not proof of fencing.
        """
        try:
            if not self._shared() or outcome.status not in ("blocked", "failed"):
                return False
            checkpoint = outcome.checkpoint
            if checkpoint is None or (checkpoint.state not in ("pending", "failed")
                    or (checkpoint.state == "failed" and checkpoint.current["reason"] not in
                        ("definite_failure", "reconciled_no_effect", "reconciled_failure", "abandoned_local"))):
                return False
            for kind in ("product", "engagement"):
                state = self._intent(outcome.key.project_id, kind)
                if state is None or state["state"] not in ("ready", "confirmed", "adopted", "no_effect"):
                    return False
            _, order = self._ordering._record(outcome.key)
            if order is None:
                return False
            self._ordering._resolve(order, known_credentials=self._known)
            return self._claim("evidence", "containment_policy")
        except Exception:
            return False

    def execute(self):
        """Execute the independently selected named consumer once through governed adapters.

        Explicit new scope initialization is local and precedes phase
        admission. A publication failure requires independent re-selection;
        this runtime cannot be called again. No recovery or source network
        request is performed.

        :returns: Ordered structured ConsumerPhaseResult.
        :raises ConsumerRuntimeError: Rejected or incomplete runtime composition.
        """
        if self._used:
            raise ConsumerRuntimeError("consumer runtime already used")
        self._used = True
        try:
            selected = next(row for row in self._current_deployment()["instances"]
                            if row["id"] == self._scope.consumer_instance_id)
            original = next(row for row in self._header.document()["configuration"]["snapshot"]["deployment"]["instances"]
                            if row["id"] == self._scope.consumer_instance_id)
            if not self._adapter(self._header, original, selected):
                raise ConsumerRuntimeError("selected adapter authority changed")
            self._initialize()
            expected, sources, parents = (tuple(mapping.values()) for mapping in
                                          (self._works, self._source_map, self._parents))
            return self._phase.execute(run_id=self._scope.run_id, header_sha256=self._scope.header_sha256,
                consumer_instance_id=self._scope.consumer_instance_id, expected=expected,
                sources=sources, parents=parents, current_deployment=self._current_deployment,
                verify_adapter=self._adapter,
                verify_plan=lambda header, work, source: (self._run_authority(header)
                    and work == expected and source == sources and self._claim("evidence", "expected_coverage")),
                authorize_run=self._run_authority, authorize_source=self._source_authority,
                authorize_work=self._work_authority,
                authorize_parent=lambda header, parent, work: (self._run_authority(header)
                    and self._parents[parent.work.project_id].plan == parent
                    and self._works[work.unit.key] == work
                    and self._eligible(self._reader.read().by_id(parent.work.project_id),
                                       parent.work) is EligibilityStatus.ALLOWED),
                freshness=self._freshness, authorize_candidate=self._authorize_candidate,
                verify_submission=self._transport.verify_submission,
                integrity_verified=self._shared, quiescent=self._shared, contained=self._contained,
                independent=lambda previous, candidate: (previous.unit.key.project_id != candidate.unit.key.project_id
                    and self._shared() and self._claim("evidence", "containment_policy")),
                known_credentials=self._known)
        except Exception:
            raise ConsumerRuntimeError("named consumer runtime rejected or incomplete; inspect durable state") from None
