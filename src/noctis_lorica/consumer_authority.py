"""Validate independently selected, protected named-consumer plan inputs.

ADR-147 separates an operator declaration from actual current operational
authority. No credential lookup, remote operation, storage initialization,
or proof of external protection is implemented by this input boundary.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_engagement import EngagementPlan
from noctis_lorica.adapters.defectdojo_sarif import _PARSERS
from noctis_lorica.adapters.defectdojo_stream import StreamKey, validate_megalinter_titles
from noctis_lorica.adapters.defectdojo_test import TestPlan
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.credentials import OperationContext
from noctis_lorica.deployment_loader import MAX_CONFIGURATION_BYTES, _decode, _read_file
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.observation_protocol import _digest, _path
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_registry import SourceBinding, _identifier, _uuid
from noctis_lorica.run_header import RunHeader, _canonical, parse_run_header
from noctis_lorica.scan_manifest import GenerationIdentity

MAX_PLAN_UNITS = 1000


class ConsumerAuthorityError(ConfigurationError):
    """Indicate invalid or unverified independent consumer plan input."""


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerScope:
    """Identify the independently selected invocation, not a grant."""

    deployment_id: str
    storage_id: str
    registry_id: str
    run_id: str
    header_sha256: str
    consumer_instance_id: str

    def __post_init__(self) -> None:
        """Reject malformed independently selected identities."""
        _identifier(self.deployment_id)
        _identifier(self.consumer_instance_id)
        for value in (self.storage_id, self.registry_id, self.run_id):
            _uuid(value)
        _digest(self.header_sha256)


@dataclass(frozen=True, slots=True, repr=False)
class EvidenceReference:
    """Pin external evidence to a precise claim in the selected plan.

    A digest is a comparison token, not proof of origin, current validity,
    sufficient authority, absence of effects, or actual external fencing.
    The independent verifier must establish those properties.
    """

    path: tuple[str, ...]
    sha256: str


def _object(value, fields):
    """Require a closed exact JSON object."""
    if type(value) is not dict or set(value) != set(fields):
        raise ConsumerAuthorityError("invalid consumer authority fields")
    return value


def _array(value):
    """Limit input work before constructing indexes or native plans."""
    if type(value) is not list or len(value) > MAX_PLAN_UNITS:
        raise ConsumerAuthorityError("invalid consumer authority list")
    return value


def _native(value, *, nullable=False):
    """Require an independently selected bounded positive native ID."""
    if nullable and value is None:
        return
    if type(value) is not int or not 1 <= value < 2**63:
        raise ConsumerAuthorityError("invalid native authority identity")


def _reference(value, path, references, *, optional=False):
    """Collect a digest reference, never interpret it as proof."""
    if optional and value is None:
        return
    _digest(value)
    references.append(EvidenceReference(path, value))


def _claims(value, fields, path, references, *, optional=False):
    """Validate and scope every required or explicitly optional evidence reference."""
    for name, digest in _object(value, fields).items():
        _reference(digest, (*path, name), references, optional=optional)


def _validate(value):
    """Validate all declared scopes, cross references, and supported selection shape."""
    root = _object(value, ("schema_version", "scope", "consumer", "current_deployment_sha256",
                           "evidence", "projects", "streams"))
    if type(root["schema_version"]) is not int or root["schema_version"] != 1:
        raise ConsumerAuthorityError("unsupported consumer authority version")
    scope = ConsumerScope(**_object(root["scope"], ConsumerScope.__dataclass_fields__))
    _digest(root["current_deployment_sha256"])
    consumer = _object(root["consumer"], ("plugin_id", "implementation", "observed_version",
                        "manifest_sha256", "executable_sha256", "credential_id",
                        "environment_name", "settings"))
    for key in ("plugin_id", "credential_id"):
        _identifier(consumer[key])
    for key in ("manifest_sha256", "executable_sha256"):
        _digest(consumer[key])
    name = consumer["environment_name"]
    if (consumer["implementation"] != "defectdojo" or consumer["observed_version"] != "3.5.400"
            or type(name) is not str or len(name) > 255
            or re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", name) is None):
        raise ConsumerAuthorityError("unsupported consumer implementation or credential binding")
    settings = parse_defectdojo_settings(consumer["settings"])
    if settings != consumer["settings"]:
        raise ConsumerAuthorityError("explicit effective consumer settings required")
    references = []
    _claims(root["evidence"], ("operation_authority", "expected_coverage", "installation",
                             "provider_qualification", "protection", "containment_policy"),
            ("evidence",), references)
    projects, product_ids, engagement_ids = {}, set(), set()
    for index, row in enumerate(_array(root["projects"])):
        path = ("projects", str(index))
        _object(row, ("project_id", "source_context", "observation", "product_type_id",
                      "product_id", "engagement_id", "target_start", "target_end",
                      "inventory", "evidence", "initialize"))
        project = row["project_id"]
        _uuid(project)
        if project in projects or project == scope.run_id:
            raise ConsumerAuthorityError("duplicate or overlapping project scope")
        context = OperationContext(**_object(row["source_context"], OperationContext.__dataclass_fields__))
        if (context.kind != "forge" or context.operation != "discover_repositories"
                or context.deployment_id != scope.deployment_id):
            raise ConsumerAuthorityError("invalid current source context")
        observed = validate_repository_observation(row["observation"], namespace=context.namespace)
        source = SourceBinding(context.forge_instance_id, observed["native_id"])
        provision = ProjectWork(scope.deployment_id, project, source, "provision",
                                scope.consumer_instance_id, context.request_id, True)
        parent = EngagementPlan(provision, row["product_type_id"], settings["product_type"],
                                settings["engagement"], row["target_start"], row["target_end"])
        for field, ids in (("product_id", product_ids), ("engagement_id", engagement_ids)):
            native = row[field]
            _native(native, nullable=True)
            if native is not None:
                if native in ids:
                    raise ConsumerAuthorityError("ambiguous native parent ownership")
                ids.add(native)
        if row["engagement_id"] is not None and row["product_id"] is None:
            raise ConsumerAuthorityError("native Engagement without Product")
        inventory = tuple(StreamKey(scope.consumer_instance_id, project, item["scanner_instance_id"],
                                    item["analyzer_id"])
                          for item in (_object(item, ("scanner_instance_id", "analyzer_id"))
                                       for item in _array(row["inventory"])))
        if len(set(inventory)) != len(inventory):
            raise ConsumerAuthorityError("duplicate retained stream identity")
        validate_megalinter_titles(inventory)
        _claims(row["evidence"], ("current_source", "native_parent_scope", "stream_inventory"),
                (*path, "evidence"), references)
        _claims(row["initialize"], ("product", "engagement"), (*path, "initialize"),
                references, optional=True)
        if ((row["initialize"]["product"] is not None and row["product_id"] is not None)
                or (row["initialize"]["engagement"] is not None and row["engagement_id"] is not None)):
            raise ConsumerAuthorityError("initialization conflicts with native binding")
        projects[project] = (row, parent, inventory)

    selected, covered, native_tests, generations = set(), set(), set(), {}
    for index, row in enumerate(_array(root["streams"])):
        path = ("streams", str(index))
        _object(row, ("project_id", "scanner_instance_id", "analyzer_id", "required",
                      "checkpoint_sha256", "artifact", "test_type_id", "native_test_id",
                      "evidence", "initialize"))
        project, scanner, analyzer = row["project_id"], row["scanner_instance_id"], row["analyzer_id"]
        key = CheckpointKey(scope.deployment_id, scope.run_id, "consume", "consume_sarif",
                            project_id=project, instance_id=scope.consumer_instance_id,
                            scanner_instance_id=scanner, analyzer_id=analyzer)
        parent_row, parent, inventory = projects[project]
        stream = StreamKey(scope.consumer_instance_id, project, scanner, analyzer)
        if key in selected or stream not in inventory or type(row["required"]) is not bool:
            raise ConsumerAuthorityError("duplicate or inconsistent expected stream")
        selected.add(key)
        covered.add(project)
        _reference(row["checkpoint_sha256"], (*path, "checkpoint_sha256"), [], optional=True)
        artifact = row["artifact"]
        if artifact is not None:
            _object(artifact, ("run_id", "generation_id", "source_header_sha256",
                               "source_checkpoint_sha256", "manifest_sha256",
                               "artifact_path", "artifact_sha256"))
            generation = GenerationIdentity(scope.deployment_id, artifact["run_id"], project,
                                            scanner, artifact["generation_id"])
            for field in ("source_header_sha256", "source_checkpoint_sha256",
                          "manifest_sha256", "artifact_sha256"):
                _digest(artifact[field])
            _path(artifact["artifact_path"], absolute=False)
            if (generation.run_id == scope.run_id
                    and artifact["source_header_sha256"] != scope.header_sha256):
                raise ConsumerAuthorityError("same-run source header mismatch")
            signature = tuple(artifact[field] for field in ("source_header_sha256",
                              "source_checkpoint_sha256", "manifest_sha256"))
            if generations.setdefault(generation, signature) != signature:
                raise ConsumerAuthorityError("conflicting original generation evidence")
        _native(row["test_type_id"], nullable=True)
        _native(row["native_test_id"], nullable=True)
        if row["test_type_id"] is not None:
            if analyzer not in _PARSERS:
                raise ConsumerAuthorityError("unsupported native parser selection")
            native_work = ProjectWork(scope.deployment_id, project, parent.work.source, "import",
                                      scope.consumer_instance_id, parent.work.request_id, row["required"])
            TestPlan(native_work, stream, parent.product_type_id, parent.product_type_name, inventory).title
            if artifact is not None and artifact["artifact_path"] != f"sarif/{analyzer}.sarif":
                raise ConsumerAuthorityError("individual artifact scope mismatch")
        native = row["native_test_id"]
        if native is not None:
            if (native in native_tests or parent_row["engagement_id"] is None
                    or row["test_type_id"] is None):
                raise ConsumerAuthorityError("ambiguous native Test ownership")
            native_tests.add(native)
        _claims(row["evidence"], ("stream_authority", "freshness"), (*path, "evidence"), references)
        _claims(row["initialize"], ("checkpoint", "ordering"), (*path, "initialize"),
                references, optional=True)
        initial = row["initialize"]
        if ((initial["checkpoint"] is not None and row["checkpoint_sha256"] is not None)
                or (initial["ordering"] is not None and native is not None)
                or (any(d is not None for d in initial.values())
                    and (artifact is None or row["test_type_id"] is None))):
            raise ConsumerAuthorityError("invalid explicit stream initialization")
    if covered != set(projects):
        raise ConsumerAuthorityError("unexpected project plan")
    return scope, tuple(references)


@dataclass(frozen=True, slots=True, repr=False)
class ConsumerAuthorityPlan:
    """Retain exact independently selected protected input bytes.

    Direct construction does not establish validation or authorization.
    Use parse/load for structural validation and select for current
    selection and independently verified evidence. Runtime boundaries
    must still independently establish current operation authorization.
    """

    record: bytes
    scope: ConsumerScope
    references: tuple[EvidenceReference, ...]

    @property
    def sha256(self) -> str:
        """Return the SHA-256 of exact original file bytes."""
        return hashlib.sha256(self.record).hexdigest()

    def document(self) -> dict:
        """Return a detached decoded copy of the protected input."""
        return _decode(self.record)

    @classmethod
    def parse(cls, record: bytes, *, expected_sha256: str, expected_scope: ConsumerScope,
              known_credentials: tuple[str, ...] = ()) -> "ConsumerAuthorityPlan":
        """Validate bounded exact bytes against independently expected scope and digest.

        :param record: Exact original bounded operator JSON bytes.
        :param expected_sha256: Independently retained raw file SHA-256.
        :param expected_scope: Independently selected invocation identities.
        :param known_credentials: Already-known disclosure sentinels, not lookup requests.
        :returns: Structurally validated protected input, not operational authority.
        :raises ConsumerAuthorityError: Invalid, unverified or mismatched input.
        """
        try:
            _digest(expected_sha256)
            if (type(record) is not bytes or not 1 <= len(record) <= MAX_CONFIGURATION_BYTES
                    or type(expected_scope) is not ConsumerScope
                    or hashlib.sha256(record).hexdigest() != expected_sha256):
                raise ConsumerAuthorityError("consumer authority selection mismatch")
            value = _decode(record)
            guard_nonsecret_json(value, known_credentials=known_credentials)
            scope, references = _validate(value)
            if scope != expected_scope:
                raise ConsumerAuthorityError("consumer authority scope mismatch")
            return cls(record, scope, references)
        except Exception:
            raise ConsumerAuthorityError("consumer authority input rejected") from None

    @classmethod
    def load(cls, location: str | Path, *, expected_sha256: str, expected_scope: ConsumerScope,
             known_credentials: tuple[str, ...] = ()) -> "ConsumerAuthorityPlan":
        """Read one explicit bounded protected file, without credential or network I/O.

        The operator independently protects its ancestors, ownership,
        selection and publication. File mode is not proof of origin.

        :param location: Explicit independently selected protected file.
        :param expected_sha256: Independently retained raw file SHA-256.
        :param expected_scope: Independently selected invocation identities.
        :param known_credentials: Already-known disclosure sentinels.
        :returns: Structurally validated protected input.
        :raises ConsumerAuthorityError: Unsafe, missing or mismatched input.
        """
        try:
            _, record = _read_file(location, protected=True)
            return cls.parse(record, expected_sha256=expected_sha256,
                             expected_scope=expected_scope, known_credentials=known_credentials)
        except Exception:
            raise ConsumerAuthorityError("consumer authority file rejected") from None

    def select(self, *, expected_scope: ConsumerScope, expected_sha256: str,
               header: RunHeader, current_deployment: dict, verify_evidence: Callable,
               validate_plugin_settings: Callable | None = None,
               known_credentials: tuple[str, ...] = ()) -> "ConsumerAuthorityPlan":
        """Validate exact original/current consumer and independent evidence selection.

        The independently trusted verifier receives the complete immutable
        plan and one EvidenceReference. It must retrieve and authenticate
        actual current external evidence, check its digest, precise claim
        path, invocation scope and substantive sufficiency; a digest or
        assertion is not sufficient. The input boundary provides no such
        verifier, default approval, credential lookup, or mutation grant.
        Runtime must reestablish current authority, protection, eligibility,
        association, ordering and receipt/semantic completion at their
        applicable boundaries; no later operation is authorized by this
        return alone. Current deployment must be fully resolved.

        :param expected_scope: Independently selected invocation.
        :param expected_sha256: Independently retained exact plan file digest.
        :param header: Independently observed protected original header.
        :param current_deployment: Fresh validated resolved deployment settings.
        :param verify_evidence: Trusted independent exact claim verifier.
        :param validate_plugin_settings: Trusted integration schema validator.
        :param known_credentials: Already-known disclosure sentinels.
        :returns: Validated selected input; not an execution or credential grant.
        :raises ConsumerAuthorityError: Any mismatch or unavailable evidence.
        """
        try:
            plan = self.parse(self.record, expected_sha256=expected_sha256,
                              expected_scope=expected_scope, known_credentials=known_credentials)
            if plan != self or type(header) is not RunHeader or not callable(verify_evidence):
                raise ConsumerAuthorityError("invalid independent selection")
            original = parse_run_header(header.record, validate_plugin_settings=validate_plugin_settings,
                                        known_credentials=known_credentials)
            scope = plan.scope
            if (original != header or (header.deployment_id, header.storage_id, header.run_id, header.sha256)
                    != (scope.deployment_id, scope.storage_id, scope.run_id, scope.header_sha256)
                    or "consume" not in header.document()["phases"]):
                raise ConsumerAuthorityError("original consumer run mismatch")
            value = plan.document()
            current = _decode(_canonical(current_deployment))
            guard_nonsecret_json(current, known_credentials=known_credentials)
            if hashlib.sha256(_canonical(current)).hexdigest() != value["current_deployment_sha256"]:
                raise ConsumerAuthorityError("current deployment digest mismatch")
            previous = header.document()["configuration"]["snapshot"]["deployment"]
            for deployment in (previous, current):
                configuration = ForgeConfiguration(deployment, validate_plugin_settings=validate_plugin_settings)
                if (configuration.deployment_id != scope.deployment_id
                        or not configuration.permits_instance(scope.consumer_instance_id, kind="consumer")):
                    raise ConsumerAuthorityError("named consumer not currently permitted")
            old, new = (next(row for row in cfg["instances"] if row["id"] == scope.consumer_instance_id)
                        for cfg in (previous, current))
            consumer = value["consumer"]
            installed = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                             if row["instance_id"] == scope.consumer_instance_id)
            if (old != new or new["plugin"] != consumer["plugin_id"]
                    or new["credential_id"] != consumer["credential_id"]
                    or "consume_sarif" not in new["required_capabilities"]
                    or parse_defectdojo_settings(new["configuration"]) != consumer["settings"]
                    or installed["plugin_id"] != consumer["plugin_id"]
                    or installed["manifest_sha256"] != consumer["manifest_sha256"]
                    or installed["executable_sha256"] != consumer["executable_sha256"]):
                raise ConsumerAuthorityError("named consumer authority mismatch")
            for reference in plan.references:
                if verify_evidence(plan, reference) is not True:
                    raise ConsumerAuthorityError("independent evidence unverified")
            return plan
        except Exception:
            raise ConsumerAuthorityError("consumer authority selection rejected") from None
