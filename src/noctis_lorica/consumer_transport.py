"""Compose exact one-use named-consumer transport scopes (ADR-149).

No ambient credentials, source transport, mutation retry, or semantic
completion assertion. The separately trusted runtime authorizes each
fully bound request and current evidence; this module enforces scope
consistency and authenticates only an actual retained submission receipt.
"""

import hashlib
import re
import weakref
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from uuid import uuid4

from noctis_lorica.adapters.defectdojo_client import (
    AcceptedSubmission, DefectDojoClient, _literal_path,
)
from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_multipart import submission_fields
from noctis_lorica.adapters.defectdojo_stream import StreamKey, megalinter_test_title
from noctis_lorica.adapters.defectdojo_test import TestPlan
from noctis_lorica.checkpoint import Checkpoint, CheckpointKey, parse_checkpoint
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.consumer_authority import ConsumerAuthorityPlan
from noctis_lorica.credentials import CredentialGrant, OperationContext, build_child_environment
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.environment_credentials import EnvironmentCredentialProvider
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_order import _read_record
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.storage_preflight import StorageIdentity


class ConsumerTransportError(ApplicationError):
    """Indicate denied, changed or inconsistent scoped transport evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class TransportRequest:
    """Pin exact authorized request metadata; never carry credential or report bytes.

    The independent authorizer must inspect this complete request, including
    actual dynamic candidate IDs, request fields and durable intent. This
    record is a consistency boundary, not a grant or completion proof.
    """

    plan_sha256: str
    work: ProjectWork
    context: OperationContext
    credential_id: str
    settings: bytes
    method: str
    path: str
    fields: bytes
    intent_sha256: str | None
    running: Checkpoint | None
    prior_history_ids: frozenset[int] | None


@dataclass(frozen=True, slots=True, repr=False)
class _Witness:
    """Retain receipt identity weakly, plus exact nonsecret request correlation."""

    request: TransportRequest
    receipt: weakref.ReferenceType
    status: int
    payload_sha256: str


class _Scope:
    """One logical GET, paginated GET, JSON POST or multipart submission."""

    def __init__(self, transport, request, submission):
        """Retain the immutable request and call-local original selection."""
        self._transport, self._request = transport, request
        self._submission = submission
        self._used = False

    def begin(self, method, path, fields, *, submission=None):
        """Check exact actual request and latch before resolving any credential."""
        if self._used:
            raise ConsumerTransportError("transport scope already used")
        self._used = True
        if ((method, path, _canonical(fields)) != (self._request.method, self._request.path,
                                                    self._request.fields)
                or (submission is None) != (self._submission is None)
                or (submission is not None and
                    (submission[0] is not self._submission[0] or submission != self._submission))):
            raise ConsumerTransportError("actual transport request differs")
        self.check()
        if submission is not None:
            self._transport._witness = None
        elif method == "POST":
            self._transport._parent_witness = None

    def check(self):
        """Recheck current authority and exact durable intent before transport."""
        self._transport._check(self._request)

    def environment(self):
        """Resolve one current credential only after the exact invocation is checked."""
        self.check()
        request = self._request
        grant = CredentialGrant(request.context, request.credential_id)
        provider = EnvironmentCredentialProvider(
            grant=grant, bindings={request.credential_id: self._transport._environment_name},
            environment=self._transport._environment)
        result = build_child_environment(request.context, nonsecret={},
                                         credential_id=request.credential_id, grant=grant,
                                         provider=provider)
        self.check()
        return result

    def end(self):
        """Release the original artifact reference after the logical call."""
        self._submission = None

    def capture(self, receipt):
        """Bind actual HTTP acceptance to this single original multipart request."""
        if type(receipt) is not AcceptedSubmission or self._request.method != "POST":
            raise ConsumerTransportError("unexpected submission receipt")
        witness = _Witness(self._request, weakref.ref(receipt), receipt.status,
                           _hash(_canonical(receipt.payload)))
        if self._submission is None:
            self._transport._parent_witness = witness
        else:
            self._transport._witness = witness


class ConsumerTransport:
    """Construct clients for exact work in one independently selected consumer plan.

    Trusted runtime provides complete explicit stream-to-work bindings,
    current resolved settings, independent current evidence and a
    substantive exact request authorizer. Candidate IDs, native relationships,
    external supervision and prior-effect absence remain independently
    authorized by that runtime, not inferred from a response or path.
    """

    def __init__(self, plan: ConsumerAuthorityPlan, *, identity: StorageIdentity,
                 stream_work: tuple[tuple[ProjectWork, StreamKey], ...],
                 current_deployment: Callable, current_evidence: Callable,
                 authorize: Callable[[TransportRequest], bool],
                 environment: Mapping[str, str], validate_plugin_settings=None):
        """Retain explicit trusted composition without looking up credentials.

        :param plan: Independently selected and verified ADR-147 plan.
        :param identity: Independently observed protected storage.
        :param stream_work: Exact one-to-one stream and native work selections.
        :param current_deployment: Fresh resolved deployment loader.
        :param current_evidence: Independent current ADR-148 claim checker.
        :param authorize: Independent substantive full-request authorizer.
        :param environment: Explicit live environment mapping, not enumerated.
        :param validate_plugin_settings: Trusted integration schema validator.
        :raises ConsumerTransportError: Invalid composition or scope.
        """
        try:
            if (type(plan) is not ConsumerAuthorityPlan or type(identity) is not StorageIdentity
                    or (identity.deployment_id, identity.storage_id) !=
                    (plan.scope.deployment_id, plan.scope.storage_id)
                    or plan != ConsumerAuthorityPlan.parse(plan.record, expected_sha256=plan.sha256,
                                                            expected_scope=plan.scope)
                    or type(stream_work) is not tuple or len(stream_work) > 1000
                    or not all(callable(fn) for fn in (current_deployment, current_evidence, authorize))
                    or not isinstance(environment, Mapping)):
                raise ConsumerTransportError("invalid consumer transport composition")
            self._plan, self._value, self._identity = plan, plan.document(), identity
            self._current_deployment, self._current_evidence = current_deployment, current_evidence
            self._authorize, self._environment = authorize, environment
            self._validator = validate_plugin_settings
            self._consumer = self._value["consumer"]
            self._settings = parse_defectdojo_settings(self._consumer["settings"])
            self._environment_name = self._consumer["environment_name"]
            self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._streams = {}
            self._witness = None
            self._parent_witness = None
            for work, stream in stream_work:
                if (type(work) is not ProjectWork or type(stream) is not StreamKey
                        or work.operation not in ("import", "replay") or work in self._streams
                        or stream in self._streams.values()):
                    raise ConsumerTransportError("ambiguous native stream work")
                self._streams[work] = stream
                self._selection(work)
        except Exception:
            raise ConsumerTransportError("consumer transport composition rejected") from None

    def _selection(self, work):
        """Require exact project/source and one independently selected stream for import."""
        scope = self._plan.scope
        if (type(work) is not ProjectWork or work.operation not in ("provision", "import", "replay")
                or (work.deployment_id, work.instance_id) != (scope.deployment_id, scope.consumer_instance_id)):
            raise ConsumerTransportError("unexpected native work")
        index, project = next((i, p) for i, p in enumerate(self._value["projects"])
                              if p["project_id"] == work.project_id)
        if work.source != SourceBinding(project["source_context"]["forge_instance_id"],
                                         project["observation"]["native_id"]):
            raise ConsumerTransportError("unexpected native source")
        if work.operation == "provision":
            return index, project, None, None
        stream = self._streams[work]
        if (stream.consumer_instance_id, stream.project_id) != (work.instance_id, work.project_id):
            raise ConsumerTransportError("native stream work mismatch")
        position, row = next((i, s) for i, s in enumerate(self._value["streams"])
                             if (s["project_id"], s["scanner_instance_id"], s["analyzer_id"])
                             == (stream.project_id, stream.scanner_instance_id, stream.analyzer_id))
        if row["artifact"] is None or row["test_type_id"] is None or row["required"] != work.required:
            raise ConsumerTransportError("ineligible native stream scope")
        return index, project, position, row

    def _settings_current(self):
        """Require exact selected resolved deployment, current policy and credential reference."""
        value = self._current_deployment()
        guard_nonsecret_json(value)
        if _hash(_canonical(value)) != self._value["current_deployment_sha256"]:
            raise ConsumerTransportError("consumer deployment authority changed")
        scope = self._plan.scope
        current = ForgeConfiguration(value, validate_plugin_settings=self._validator)
        row = next(item for item in value["instances"] if item["id"] == scope.consumer_instance_id)
        if (current.deployment_id != scope.deployment_id
                or not current.permits_instance(scope.consumer_instance_id, kind="consumer")
                or row["plugin"] != self._consumer["plugin_id"]
                or row["credential_id"] != self._consumer["credential_id"]
                or "consume_sarif" not in row["required_capabilities"]
                or parse_defectdojo_settings(row["configuration"]) != self._settings):
            raise ConsumerTransportError("selected consumer credential or settings changed")

    def _parent_intent(self, work, path, fields, project):
        """Observe exact shared durable running intent, without a fabricated stream."""
        scope = self._plan.scope
        name = "product" if path == "products/" else "engagement"
        shared = [scope.deployment_id, scope.storage_id, work.instance_id, work.project_id]
        record = _read_record(self._identity, name + "-provision-" + _hash(_canonical([1, *shared])) + ".json")
        if (type(record) is not dict or record.get("scope") != shared or record.get("state") != "running"
                or project[name + "_id"] is not None or record.get("native_id") is not None):
            raise ConsumerTransportError("shared running intent unavailable")
        intent = record["intent"]
        if intent["request_id"] != work.request_id or intent["source"] != asdict(work.source):
            raise ConsumerTransportError("shared intent work differs")
        if name == "product":
            payload = {"name": intent["name"], "description": intent["description"],
                       "prod_type": intent["product_type_id"]}
            if (intent["product_type_id"] != project["product_type_id"]
                    or intent["product_type_name"] != self._settings["product_type"]):
                raise ConsumerTransportError("shared Product Type differs")
        else:
            payload = intent["payload"]
            if (payload["name"] != self._settings["engagement"]
                    or payload["target_start"] != project["target_start"]
                    or payload["target_end"] != project["target_end"]
                    or (project["product_id"] is not None and payload["product"] != project["product_id"])):
                raise ConsumerTransportError("shared Engagement selection differs")
        if _canonical(payload) != _canonical(fields):
            raise ConsumerTransportError("shared mutation fields differ")
        return intent["attempt_id"], _hash(_canonical(record))

    @staticmethod
    def _get_scope(work, project, row, path, fields):
        """Restrict reference adapter reads to exact native paths and filter vocabulary."""
        lists = {"products/": {"name_exact"}, "engagements/": {"product", "name"}}
        details = {"product_types": project["product_type_id"], "products": project["product_id"],
                   "engagements": project["engagement_id"]}
        if work.operation in ("import", "replay"):
            lists = {"tests/": {"engagement", "title"}, "test_imports/": {"test"}, "findings/": {"test"}}
            details["tests"] = row["native_test_id"]
        if path in lists:
            if set(fields) != lists[path] or any(type(v) is not str or not 1 <= len(v) <= 1024
                       or any(ord(c) < 32 or ord(c) == 127 for c in v) for v in fields.values()):
                raise ConsumerTransportError("invalid native list filters")
            if ("test" in fields and row["native_test_id"] is not None
                    and fields["test"] != str(row["native_test_id"])):
                raise ConsumerTransportError("native Test filter differs")
            if ("engagement" in fields and project["engagement_id"] is not None
                    and fields["engagement"] != str(project["engagement_id"])):
                raise ConsumerTransportError("native Engagement filter differs")
            if ("product" in fields and project["product_id"] is not None
                    and fields["product"] != str(project["product_id"])):
                raise ConsumerTransportError("native Product filter differs")
            return
        match = re.fullmatch(r"([a-z_]+)/([1-9][0-9]{0,18})/", path)
        if (fields or match is None or match[1] not in details or int(match[2]) >= 2**63
                or (details[match[1]] is not None and int(match[2]) != details[match[1]])):
            raise ConsumerTransportError("invalid native detail scope")

    def _running(self, work, row, running):
        """Verify actual durable running intent against independently pinned original artifact."""
        scope = self._plan.scope
        stream = self._streams[work]
        key = CheckpointKey(scope.deployment_id, scope.run_id, "consume", "consume_sarif",
                             project_id=stream.project_id, instance_id=stream.consumer_instance_id,
                             scanner_instance_id=stream.scanner_instance_id, analyzer_id=stream.analyzer_id)
        if (type(running) is not Checkpoint or parse_checkpoint(running.record) != running
                or running.key != key or running.header_sha256 != scope.header_sha256
                or running.state != "running" or self._store.load(key) != running):
            raise ConsumerTransportError("exact durable submission intent unavailable")
        artifact = row["artifact"]
        if running.current["generation"] != {
                "run_id": artifact["run_id"], "generation_id": artifact["generation_id"],
                "manifest_sha256": artifact["manifest_sha256"], "artifact_path": artifact["artifact_path"],
                "artifact_sha256": artifact["artifact_sha256"]}:
            raise ConsumerTransportError("original submission artifact differs")
        return running.current["attempt_id"]

    def _request(self, work, method, path, fields, *, submission=None, prior=None):
        """Build an exact scope before any credential lookup."""
        _, project, _, row = self._selection(work)
        if (method not in ("GET", "POST") or not _literal_path(path)
                or type(fields) is not dict or "limit" in fields or "offset" in fields):
            raise ConsumerTransportError("invalid request selection")
        guard_nonsecret_json(fields)
        request_id, intent_digest, running = str(uuid4()), None, None
        if method == "GET" and submission is None:
            self._get_scope(work, project, row, path, fields)
            if (path == "tests/" and fields["title"] != megalinter_test_title(self._streams[work])
                    or path == "engagements/" and fields["name"] != self._settings["engagement"]):
                raise ConsumerTransportError("native list selection differs")
        elif work.operation == "provision" and method == "POST" and submission is None and path in ("products/", "engagements/"):
            request_id, intent_digest = self._parent_intent(work, path, fields, project)
        elif work.operation in ("import", "replay") and method == "POST" and submission is not None:
            selected, stream, generation, running, version, recurring = submission
            if (stream != self._streams[work] or version != self._consumer["observed_version"]
                    or type(prior) is not frozenset or any(type(i) is not int or not 1 <= i < 2**63 for i in prior)
                    or bool(prior) != recurring or (row["native_test_id"] is not None) != recurring):
                raise ConsumerTransportError("invalid submission baseline or native stream")
            request_id = self._running(work, row, running)
            intent_digest = running.sha256
            if (row["native_test_id"] is not None and running.current["bindings"]["stream"] != str(row["native_test_id"])):
                raise ConsumerTransportError("native Test differs")
            for kind, field in (("project", "product_id"), ("context", "engagement_id")):
                if project[field] is not None and running.current["bindings"][kind] != str(project[field]):
                    raise ConsumerTransportError("native parent differs")
            expected_path, expected_fields = submission_fields(
                self._settings, selected, stream=stream, generation=generation, running=running,
                observed_version=version, recurring=recurring)
            if (path != expected_path or _canonical(fields) != _canonical(expected_fields)
                    or generation.generation_id != row["artifact"]["generation_id"]):
                raise ConsumerTransportError("actual multipart fields differ")
        else:
            raise ConsumerTransportError("unsupported scoped transport request")
        stream_fields = ({} if row is None else {
            "generation_id": row["artifact"]["generation_id"], "scanner_instance_id": row["scanner_instance_id"],
            "analyzer_id": row["analyzer_id"]})
        context = OperationContext(work.deployment_id, work.instance_id, "consumer",
                                   "provision" if row is None else "consume_sarif", request_id,
                                   project_id=work.project_id, **stream_fields)
        request = TransportRequest(self._plan.sha256, work, context, self._consumer["credential_id"],
                                   _canonical(self._settings), method, path, _canonical(fields),
                                   intent_digest, running, prior)
        self._check(request)
        return request

    def _check(self, request):
        """Recheck exact independent authority and actual current intent, without credentials."""
        try:
            project_index, project, position, row = self._selection(request.work)
            self._settings_current()
            for reference in self._plan.references:
                path = reference.path
                if (len(path) == 2 or (path[0] == "projects" and path[1] == str(project_index) and path[2] == "evidence")
                        or (position is not None and path[0] == "streams" and path[1] == str(position)
                            and path[2] == "evidence")):
                    if self._current_evidence(self._plan, reference) is not True:
                        raise ConsumerTransportError("current independent evidence withdrawn")
            if request.running is not None:
                if self._running(request.work, row, request.running) != request.context.request_id:
                    raise ConsumerTransportError("running submission changed")
            elif request.method == "POST":
                from noctis_lorica.deployment_loader import _decode
                attempt, digest = self._parent_intent(request.work, request.path, _decode(request.fields), project)
                if (attempt, digest) != (request.context.request_id, request.intent_sha256):
                    raise ConsumerTransportError("shared running intent changed")
            if self._authorize(request) is not True:
                raise ConsumerTransportError("exact native request denied")
        except Exception:
            raise ConsumerTransportError("current transport authority rejected") from None

    def client_for(self, work: ProjectWork, method: str, path: str, fields=None) -> DefectDojoClient:
        """Select an exact one-use native read or shared parent mutation client.

        :param work: Exact independently selected native project work.
        :param method: GET or explicitly authorized shared POST.
        :param path: Exact API-relative path.
        :param fields: Exact base filters or JSON payload; None means empty filters.
        :returns: Client with deferred, scoped credential retrieval.
        :raises ConsumerTransportError: Denied or unsupported request.
        """
        try:
            request = self._request(work, method, path, {} if fields is None else fields)
            return DefectDojoClient(self._settings, None, allowed_endpoints=((method, path),),
                                   scope=_Scope(self, request, None))
        except Exception:
            raise ConsumerTransportError("native client selection rejected") from None

    def submission_client(self, work, method, path, fields, *, selected, stream, generation,
                          running, observed_version, recurring, prior_history_ids):
        """Select a one-use multipart client after exact native baseline observation.

        The actual native importer supplies the exact original selection,
        current durable running intent, and its freshly observed empty
        occupancy or prior history IDs, not a static plan assertion.

        :returns: Deferred exact multipart client.
        :raises ConsumerTransportError: Invalid, stale or denied submission.
        """
        try:
            submission = (selected, stream, generation, running, observed_version, recurring)
            request = self._request(work, method, path, fields, submission=submission, prior=prior_history_ids)
            return DefectDojoClient(self._settings, None, allowed_endpoints=((method, path),),
                                   scope=_Scope(self, request, submission))
        except Exception:
            raise ConsumerTransportError("native submission selection rejected") from None

    def candidate_receipt(self, work: ProjectWork, kind: str, native: int) -> bool:
        """Correlate a new native candidate to this invocation's actual POST.

        This is only provenance for a bounded candidate read, not authorization,
        semantic confirmation or adoption. The runtime independently checks
        current work, destination, reservations and applicable durable intent.
        No arbitrary returned ID, copied response, or prior attempt qualifies.

        :param work: Exact authorized native work.
        :param kind: Registry binding kind (project, context or stream).
        :param native: Exact candidate native ID.
        :returns: Whether the retained actual acceptance correlates.
        """
        try:
            if type(native) is not int or not 1 <= native < 2**63:
                return False
            witness = self._witness if kind == "stream" else self._parent_witness
            if witness is None or witness.request.work != work:
                return False
            request = witness.request
            actual = witness.receipt()
            if (type(actual) is not AcceptedSubmission or actual.status != 201
                    or witness.status != 201 or type(actual.payload) is not dict
                    or _hash(_canonical(actual.payload)) != witness.payload_sha256):
                return False
            from noctis_lorica.deployment_loader import _decode
            fields, row = _decode(request.fields), actual.payload
            if kind == "project":
                return (request.path == "products/" and type(row.get("id")) is int
                        and row["id"] == native and row.get("name") == fields["name"]
                        and type(row.get("prod_type")) is int and row["prod_type"] == fields["prod_type"])
            if kind == "context":
                return (request.path == "engagements/" and type(row.get("id")) is int
                        and row["id"] == native and row.get("name") == fields["name"]
                        and type(row.get("product")) is int and row["product"] == fields["product"]
                        and row.get("deduplication_on_engagement") is True
                        and row.get("status") == "In Progress")
            if kind == "stream":
                bindings = request.running.current["bindings"]
                return (request.path == self._settings["import_path"]
                        and bindings["stream"] is None
                        and all(type(row.get(k)) is int for k in ("test", "test_id", "product_id", "engagement_id"))
                        and row["test"] == row["test_id"] == native
                        and str(row["product_id"]) == bindings["project"]
                        and str(row["engagement_id"]) == bindings["context"]
                        and row.get("build_id") == request.context.request_id
                        and row.get("deduplication_complete") is True
                        and row.get("deduplication_execution_mode") == "sync"
                        and row.get("scan_type") == "SARIF")
            return False
        except Exception:
            return False

    def verify_submission(self, plan: TestPlan, running: Checkpoint, actual: AcceptedSubmission,
                          selected, prior_history_ids=None) -> bool:
        """Authenticate actual call-local receipt identity and exact original submission.

        The native importer separately proves prior occupancy/history and
        semantic remote completion under external protection. This only
        correlates the actual HTTPS acceptance with its authorized local
        request, immutable bytes and durable intent; it does not assert
        success. No raw receipt or report bytes are retained in the witness.

        :param plan: Exact native stream plan.
        :param running: Exact durable running checkpoint.
        :param actual: Actual returned acceptance object, not a copied receipt.
        :param selected: Original individual artifact.
        :param prior_history_ids: Native recurring baseline or None for initial.
        :returns: Whether actual receipt correlation and current authority hold.
        """
        try:
            witness = self._witness
            if witness is None or type(plan) is not TestPlan or type(actual) is not AcceptedSubmission:
                return False
            request = witness.request
            artifact = running.current["generation"]
            if (witness.receipt() is not actual or actual.status != witness.status
                    or _hash(_canonical(actual.payload)) != witness.payload_sha256
                    or request.work != plan.work or request.running != running
                    or self._streams[plan.work] != plan.stream
                    or (prior_history_ids is not None and type(prior_history_ids) is not frozenset)
                    or (frozenset() if prior_history_ids is None else prior_history_ids) != request.prior_history_ids
                    or (selected.generation.deployment_id, selected.generation.project_id,
                        selected.generation.scanner_instance_id, selected.analyzer_id)
                    != (running.key.deployment_id, running.key.project_id,
                        running.key.scanner_instance_id, running.key.analyzer_id)
                    or selected.generation.generation_id != artifact["generation_id"]
                    or selected.generation.run_id != artifact["run_id"]
                    or selected.manifest_sha256 != artifact["manifest_sha256"]
                    or selected.path != artifact["artifact_path"] or selected.sha256 != artifact["artifact_sha256"]
                    or hashlib.sha256(selected.data).hexdigest() != selected.sha256):
                return False
            self._check(request)
            return True
        except Exception:
            return False
