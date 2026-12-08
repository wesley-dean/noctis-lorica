"""Independently selected discovery and scan control-plane authority (ADR-152).

No operation is launched or persistent state initialized here. The
operator independently selects the protected authority bytes and issuer
records. Administrative attestations are not measurements of external
visibility, daemon quiescence, retention exclusion or fencing.
"""

import os
import re
import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import resolve_megalinter_settings
from noctis_lorica.adapters.megalinter_identity import DockerImageInspector, ScannerIdentity, _digest as _image_digest
from noctis_lorica.central_yaml import checksum_central_yaml
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.consumer_evidence import _interval, _now, _protected
from noctis_lorica.credentials import CredentialGrant, OperationContext
from noctis_lorica.discovery_inventory_store import InventoryStore
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.environment_credentials import EnvironmentCredentialProvider
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import parse_forge_request, validate_repository_observation
from noctis_lorica.page_coverage import PAGE_EVIDENCE_CAPABILITY, PAGE_EVIDENCE_VERSION
from noctis_lorica.generation_order import _ledger, _name, _read_record, _scope
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.intelligence_selection import (
    parse_intelligence_selection, verify_intelligence_selection,
)
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding
from noctis_lorica.project_configuration import validate_bootstrap_mappings
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import SourceBinding, SourceMetadata, _identifier, _uuid
from noctis_lorica.registry_reader import JsonRegistryReader, _child, _root
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.run_store import RunStore
from noctis_lorica.scanner_execution_identity import parse_execution_identity
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.storage_preflight import StorageIdentity, _root_path

MAX_UNITS = 1000
_CLAIMS = ("operation", "coverage", "installation", "protection", "phase_policy")


class PhaseAuthorityError(ConfigurationError):
    """Indicate missing or inconsistent independently selected phase authority."""


@dataclass(frozen=True, slots=True, repr=False)
class PhaseScope:
    """Select one deployment, registry, original run and independent phase."""

    deployment_id: str
    storage_id: str
    registry_id: str
    run_id: str
    phase: str
    header_sha256: str | None

    def __post_init__(self):
        """Validate explicit scope; only new discovery may lack a header digest."""
        _identifier(self.deployment_id)
        for value in (self.storage_id, self.registry_id, self.run_id):
            _uuid(value)
        if self.phase not in ("discovery", "scan"):
            raise PhaseAuthorityError("unsupported independent phase")
        if self.header_sha256 is not None or self.phase == "scan":
            _digest(self.header_sha256)


def _object(value, fields):
    """Require closed decoded object membership."""
    if type(value) is not dict or set(value) != set(fields):
        raise PhaseAuthorityError("invalid phase authority fields")
    return value


def _rows(value):
    """Bound authority arrays before deriving indexes."""
    if type(value) is not list or len(value) > MAX_UNITS:
        raise PhaseAuthorityError("invalid phase authority array")
    return value


def _audit(value):
    """Require an external audit record identifier when explicitly selected."""
    if value is not None:
        _identifier(value)


def _scope_key(context):
    """Return exact forge scope without the per-request correlation ID."""
    return context.instance_id, context.forge_instance_id, context.account_id, context.namespace


def _access_key(row):
    """Return the exact independently selected forge access scope."""
    return tuple(row[key] for key in ("instance_id", "installation_id", "account_id", "namespace"))


def _context(deployment, row, request_id, *, native=None):
    """Construct exact forge context using the existing credential contract."""
    instance, installation, account, namespace = _access_key(row)
    return OperationContext(deployment, instance, "forge",
        "discover_repositories" if native is None else "checkout", request_id,
        installation, account, namespace, native)


def _projection(value, claim):
    """Compare each independently obtained structured observation to the selected input."""
    selection = value["selection"]
    if claim == "operation":
        return {k: selection[k] for k in ("configuration_sha256", "control_directory", "nonsecret", "forge_scopes")}
    if claim == "coverage":
        if value["scope"]["phase"] == "discovery":
            return {"forge_scopes": selection["forge_scopes"]}
        return {k: selection["scan"][k] for k in
                ("inventory_attempt_id", "inventory_sha256", "discovery_checkpoint_sha256", "projects")}
    if claim == "installation":
        return {"plugin_identity_sha256": selection["plugin_identity_sha256"]}
    if claim == "protection":
        return {"control_directory": selection["control_directory"], "scan": selection["scan"] is not None}
    if claim == "phase_policy":
        return selection[value["scope"]["phase"]]
    raise PhaseAuthorityError("unknown phase claim")


def read_phase_authority(*, scope, path, pin, directory, clock, known=()):
    """Read the exact independently pinned phase and all current issuer records.

    This shared read-only boundary is used by PhaseAuthority and the
    reference scanner handoff. It does not establish current installed
    configuration, actual workspace ownership, or operational supervision.
    Those separate parent and supervisor checks remain required.

    :param scope: Independently selected exact PhaseScope.
    :param path: Explicit protected authority file.
    :param pin: Independently selected exact authority digest.
    :param directory: Protected digest-named issuer evidence directory.
    :param clock: Trusted current UTC clock collaborator.
    :param known: Explicit known values for disclosure checking.
    :returns: Fresh corroborated authority and earliest issuer/authority expiry.
    :raises ApplicationError: Unavailable or inconsistent evidence.
    """
    value = _protected(path, pin, known)
    _object(value, ("schema_version", "scope", "issued_at", "expires_at", "supervisor_id",
                    "selection", "evidence"))
    if (type(value["schema_version"]) is not int or value["schema_version"] not in (1, 2)
            or (value["schema_version"] == 2 and scope.phase != "scan")
            or _canonical(value["scope"]) != _canonical(asdict(scope))):
        raise PhaseAuthorityError("independent phase scope mismatch")
    _, end = _interval(value["issued_at"], value["expires_at"], clock())
    valid_until = end
    _identifier(value["supervisor_id"])
    selection = _object(value["selection"], ("configuration_sha256", "plugin_identity_sha256",
                        "control_directory", "nonsecret", "forge_scopes", "discovery", "scan"))
    for key in ("configuration_sha256", "plugin_identity_sha256"):
        _digest(selection[key])
    for claim, reference in _object(value["evidence"], _CLAIMS).items():
        _object(reference, ("issuer", "sha256"))
        _identifier(reference["issuer"])
        _digest(reference["sha256"])
        proof = _protected(directory / (reference["sha256"] + ".json"), reference["sha256"], known)
        _object(proof, ("schema_version", "scope", "claim", "issuer", "observed_at", "expires_at",
                        "basis", "observation"))
        if (type(proof["schema_version"]) is not int or proof["schema_version"] != value["schema_version"]
                or _canonical(proof["scope"]) != _canonical(value["scope"])
                or proof["claim"] != claim or proof["issuer"] != reference["issuer"]
                or _canonical(proof["observation"]) != _canonical(_projection(value, claim))):
            raise PhaseAuthorityError("independent phase evidence mismatch")
        _, expires = _interval(proof["observed_at"], proof["expires_at"], clock())
        if expires > end:
            raise PhaseAuthorityError("phase evidence outlives authority")
        valid_until = min(valid_until, expires)
        fields = {"system_id", "record_id"}
        if claim == "protection":
            fields |= {"supervisor_id", "ownership_control_id", "retention_control_id",
                       "egress_control_id", "deadline_control_id", "installation_control_id",
                       "containment_policy_id", "former_writer_control_id"}
        if claim == "phase_policy":
            fields |= {"supervisor_id", "initialization_audit_id", "source_authority_record_id"}
            if scope.phase == "discovery":
                fields |= {"allocation_visibility_record_id", "bootstrap_coverage_record_id"}
            else:
                fields |= {"inventory_authority_record_id", "resource_budget_record_id", "daemon_control_id"}
                if value["schema_version"] == 2:
                    fields.add("intelligence_control_id")
        basis = _object(proof["basis"], fields)
        for item in basis.values():
            _identifier(item)
        if "supervisor_id" in basis and basis["supervisor_id"] != value["supervisor_id"]:
            raise PhaseAuthorityError("phase supervisor mismatch")
    return value, valid_until


class PhaseAuthority:
    """Retain one independently selected phase and issue exact one-use forge grants.

    Startup requires stable protected observation enforced outside this
    process. Current guards reread the independently pinned authority,
    issuer records, current resolved configuration and installed identity.
    Runtime still owns coordinated admission, actual response correlation,
    current project policy, durable effects and external supervision.
    """

    def __init__(self, *, scope: PhaseScope, authority_path: Path, authority_sha256: str,
                 evidence_directory: Path, identity: StorageIdentity, current_deployment,
                 current_project, validate_plugin_settings, environment: Mapping[str, str],
                 clock=_now, known_credentials=()):
        """Read and corroborate independent protected inputs without mutation or execution.

        :param scope: Explicit independently retained phase identity.
        :param authority_path: Independently selected protected authority file.
        :param authority_sha256: Independent raw authority file digest.
        :param evidence_directory: Independently protected digest-named issuer files.
        :param identity: Independently observed protected local storage.
        :param current_deployment: Fresh fully resolved deployment document loader.
        :param current_project: Fresh resolved EffectiveConfiguration for actual record.
        :param validate_plugin_settings: Trusted schema validator.
        :param environment: Explicit live credential mapping; never enumerated here.
        :param clock: Trusted aware UTC clock.
        :param known_credentials: Already-known disclosure values.
        :raises PhaseAuthorityError: Any invalid or unavailable independent selection.
        """
        try:
            if (type(scope) is not PhaseScope or type(identity) is not StorageIdentity
                    or (scope.deployment_id, scope.storage_id) != (identity.deployment_id, identity.storage_id)
                    or not isinstance(environment, Mapping)
                    or not all(callable(fn) for fn in (current_deployment, current_project, validate_plugin_settings, clock))
                    or not all(isinstance(path, Path) and path.is_absolute()
                               for path in (authority_path, evidence_directory))):
                raise PhaseAuthorityError("invalid independent phase selection")
            self.scope, self.identity = scope, identity
            self._path, self._pin, self._directory = authority_path, authority_sha256, evidence_directory
            self._deployment, self._project, self._validator = current_deployment, current_project, validate_plugin_settings
            self._environment, self._clock, self._known = environment, clock, known_credentials
            self._runs = RunStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._checkpoints = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
            self._reader = JsonRegistryReader(identity, registry_id=scope.registry_id)
            self._value = self._authority()
            self._selection = self._value["selection"]
            self._grants, self._used, self._observed, self._issued = {}, set(), set(), set()
            self._lock = threading.Lock()
            self._header, self._inventory, self._candidates = None, None, {}
            self._scopes, self._jobs, self._priors = {}, {}, {}
            self._discovery_prior, self._attempt = None, None
            current, registry, pinned = self._current()
            self._validate_selection(current)
            self._validate_original(pinned)
            self._reader.read()
            self._registry, self._pinned = registry, pinned
        except Exception:
            raise PhaseAuthorityError("independent phase authority selection rejected") from None

    def _authority(self):
        """Read current independently pinned authority and issuer observations."""
        return read_phase_authority(scope=self.scope, path=self._path, pin=self._pin,
                                    directory=self._directory, clock=self._clock,
                                    known=self._known)[0]

    def _current(self):
        """Reobserve local storage, exact configuration and installed plugin content."""
        value = self._authority()
        if _canonical(value) != _canonical(self._value):
            raise PhaseAuthorityError("phase authority changed")
        current = self._deployment()
        guard_nonsecret_json(current, known_credentials=self._known)
        configuration = ForgeConfiguration(current, validate_plugin_settings=self._validator)
        if (configuration.deployment_id != self.scope.deployment_id or not current["enabled"]
                or _hash(_canonical(current)) != self._selection["configuration_sha256"]
                or Path(current["storage"]["root"]) != self.identity.root):
            raise PhaseAuthorityError("current deployment differs")
        with _root(self.identity):
            pass
        roots = current["plugins"]
        registry = InMemoryPluginRegistry(discover_plugins(
            [Path(p) for p in roots["search_paths"]], excluded_roots=[Path(p) for p in roots["excluded_roots"]]),
            [InstanceBinding(row["id"], row["plugin"], row["kind"], tuple(row["required_capabilities"]))
             for row in current["instances"]])
        pinned = capture_run_identity(registry, deployment_id=self.scope.deployment_id, run_id=self.scope.run_id)
        if _hash(pinned.record()) != self._selection["plugin_identity_sha256"]:
            raise PhaseAuthorityError("installed plugin identity changed")
        private_directory(_root_path(self._selection["control_directory"]))
        return current, registry, pinned

    def current(self):
        """Return whether selected administrative and observable local authority remains current.

        No external condition is measured. Actual phase runtime must use
        its governed locks and current operation-specific state checks.

        :returns: False on any unavailable, withdrawn or changed evidence.
        """
        try:
            self._current()
            self._reader.read()
            if self._header is not None and self._observe_header() != self._header:
                return False
            if self.scope.phase == "scan":
                private_directory(Path(self._selection["scan"]["workspace_root"]))
            return True
        except Exception:
            return False

    def document(self):
        """Return a fresh decoded copy of the independently pinned selection."""
        from noctis_lorica.deployment_loader import _decode
        return _decode(_canonical(self._value))

    @property
    def registry(self):
        """Return the verified initial inert registry for original runtime selection."""
        return self._registry

    @property
    def pinned(self):
        """Return the independently selected original installed identity observation."""
        return self._pinned

    @property
    def header(self):
        """Return the exact observed original header, or None before new discovery."""
        return self._header

    @property
    def inventory(self):
        """Return exact original scan inventory; no new discovery is inferred."""
        return self._inventory

    def _validate_selection(self, current):
        """Require complete configured forge scope and exact distinct phase-specific policy."""
        selection = self._selection
        control = _root_path(selection["control_directory"])
        if control == self.identity.root or control in self.identity.root.parents or self.identity.root in control.parents:
            raise PhaseAuthorityError("control directory overlaps storage")
        nonsecret = selection["nonsecret"]
        if (type(nonsecret) is not dict or not set(nonsecret) <= {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"}
                or any(type(v) is not str or not v or len(v) > 4096 or any(ord(c) < 32 for c in v)
                       for v in nonsecret.values())):
            raise PhaseAuthorityError("invalid explicit child environment")
        configuration = ForgeConfiguration(current, validate_plugin_settings=self._validator)
        names = {}
        for row in _rows(selection["forge_scopes"]):
            _object(row, ("instance_id", "installation_id", "account_id", "namespace",
                          "credential_id", "environment_name", "configuration_sha256"))
            context = _context(self.scope.deployment_id, row, "authority")
            instance, account = configuration.select(context)
            _identifier(row["credential_id"])
            _digest(row["configuration_sha256"])
            name = row["environment_name"]
            if (account["credential_id"] != row["credential_id"]
                    or _hash(_canonical(instance["configuration"])) != row["configuration_sha256"]
                    or type(name) is not str or len(name) > 255
                    or re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", name) is None
                    or (name in names and names[name] != row["credential_id"])
                    or any(v == row["credential_id"] and k != name for k, v in names.items())
                    or _scope_key(context) in self._scopes):
                raise PhaseAuthorityError("invalid independent forge reference")
            names[name] = row["credential_id"]
            self._scopes[_scope_key(context)] = row
        if self.scope.phase == "discovery":
            if selection["scan"] is not None:
                raise PhaseAuthorityError("cross-phase scan selection")
            expected = {(i["id"], i["forge_instance_id"], a["id"], ns)
                        for i in configuration.instances if i["enabled"]
                        for a in i["accounts"] for ns in a["namespaces"]
                        if a["include"] and "*" not in a["exclude"] and ns + "/*" not in a["exclude"]}
            if set(self._scopes) != expected:
                raise PhaseAuthorityError("incomplete discovery scope coverage")
            policy = _object(selection["discovery"], ("checkpoint_sha256", "new_run_audit_id",
                "new_checkpoint_audit_id", "bootstrap", "allow_new", "allow_metadata",
                "recover_pending", "destinations"))
            _audit(policy["new_run_audit_id"])
            _audit(policy["new_checkpoint_audit_id"])
            if policy["checkpoint_sha256"] is not None:
                _digest(policy["checkpoint_sha256"])
            if ((policy["new_run_audit_id"] is not None) != (self.scope.header_sha256 is None)
                    or (policy["checkpoint_sha256"] is None) != (policy["new_checkpoint_audit_id"] is not None)
                    or self.scope.header_sha256 is None and policy["checkpoint_sha256"] is not None
                    or type(policy["allow_new"]) is not bool or type(policy["allow_metadata"]) is not bool):
                raise PhaseAuthorityError("invalid explicit discovery initialization selection")
            validate_bootstrap_mappings(policy["bootstrap"], deployment=current)
            _rows(policy["bootstrap"]["mappings"])
            seen = set()
            for row in _rows(policy["recover_pending"]):
                _object(row, ("project_id", "audit_id"))
                _uuid(row["project_id"])
                _identifier(row["audit_id"])
                if row["project_id"] in seen:
                    raise PhaseAuthorityError("duplicate pending recovery selection")
                seen.add(row["project_id"])
            destinations = {}
            for row in _rows(policy["destinations"]):
                _object(row, ("instance_id", "configuration_sha256", "visibility_record_id", "names"))
                _identifier(row["instance_id"])
                _identifier(row["visibility_record_id"])
                instance = next(i for i in current["instances"] if i["id"] == row["instance_id"])
                if (not configuration.permits_instance(instance["id"], kind="consumer")
                        or _hash(_canonical(instance["configuration"])) != row["configuration_sha256"]
                        or instance["id"] in destinations
                        or any(type(name) is not str or not 1 <= len(name) <= 255
                               or name != name.strip() or any(ord(c) < 32 for c in name) for name in _rows(row["names"]))
                        or len(set(row["names"])) != len(row["names"])):
                    raise PhaseAuthorityError("invalid independently observed occupancy inventory")
                destinations[instance["id"]] = row
            applicable = {i["id"] for i in current["instances"] if configuration.permits_instance(i["id"], kind="consumer")}
            if (policy["allow_new"] and (not applicable or set(destinations) != applicable)
                    or not policy["allow_new"] and destinations):
                raise PhaseAuthorityError("incomplete independent destination occupancy coverage")
        else:
            if selection["discovery"] is not None:
                raise PhaseAuthorityError("cross-phase discovery selection")
            scan_fields = ("scanner_instance_id", "plugin_id", "workspace_root", "workers",
                "runtime", "execution_identity", "discovery_checkpoint_sha256", "inventory_attempt_id",
                "inventory_sha256", "projects")
            corrected = self._value["schema_version"] == 2
            if corrected:
                scan_fields += ("prepared_intelligence",)
            scan = _object(selection["scan"], scan_fields)
            for key in ("scanner_instance_id", "plugin_id"):
                _identifier(scan[key])
            _uuid(scan["inventory_attempt_id"])
            for key in ("discovery_checkpoint_sha256", "inventory_sha256"):
                _digest(scan[key])
            instance = next(i for i in current["instances"] if i["id"] == scan["scanner_instance_id"])
            execution_identity = parse_execution_identity(scan["execution_identity"])
            resolved = resolve_megalinter_settings(
                EffectiveConfiguration(current, None, None),
                instance_id=scan["scanner_instance_id"], plugin_id=scan["plugin_id"])
            if (not configuration.permits_instance(instance["id"], kind="scanner")
                    or instance["plugin"] != scan["plugin_id"] or "scan" not in instance["required_capabilities"]
                    or type(scan["workers"]) is not int or not 1 <= scan["workers"] <= instance["workers"]
                    or resolved.settings.execution_identity != execution_identity):
                raise PhaseAuthorityError("invalid selected scanner, execution identity or resource budget")
            intelligence = (parse_intelligence_selection(scan["prepared_intelligence"])
                            if corrected else None)
            if intelligence != resolved.settings.prepared_intelligence:
                raise PhaseAuthorityError("independent prepared intelligence differs from configured intent")
            workspace = _root_path(scan["workspace_root"])
            private_directory(workspace)
            if (workspace != Path(current["storage"]["workspace_root"])
                    or any(workspace == p or workspace in p.parents or p in workspace.parents
                           for p in (control, self.identity.root))):
                raise PhaseAuthorityError("unsafe selected scan workspace")
            runtime = _object(scan["runtime"], ("executable", "socket", "config_directory"))
            # Constructor observes only local path types/modes; it does not
            # invoke Docker. Actual pinned-image inspection is runtime work.
            DockerImageInspector(*(_root_path(runtime[k]) for k in ("executable", "socket", "config_directory")))
            _rows(scan["projects"])

    def _observe_header(self):
        """Observe exact protected header under externally enforced stable read ownership."""
        header = self._runs._load_locked(self.scope.run_id, known_credentials=self._known)
        if (not self._accept_header(header)
                or header.storage_id != self.scope.storage_id or header.deployment_id != self.scope.deployment_id
                or (self.scope.header_sha256 is not None and header.sha256 != self.scope.header_sha256)
                or self.scope.phase not in header.document()["phases"]
                or header.document()["configuration"]["snapshot"]["deployment"] != self._deployment()
                or _hash(header.plugin_record()) != self._selection["plugin_identity_sha256"]):
            raise PhaseAuthorityError("original phase header differs")
        return header

    def _accept_header(self, header):
        """Keep ordinary phase admission restricted to original headers."""
        return header.document()["schema_version"] == 1

    def _checkpoint(self, key, *, allow_absent=False):
        """Read exact checkpoint under stable external observation; runtime locks govern writes."""
        header = self._header if self._header is not None else self._observe_header()
        return self._checkpoints._read_locked(key, header, known_credentials=self._known, allow_absent=allow_absent)

    def _validate_original(self, pinned):
        """Corroborate new reservation absence or exact original header/inventory/checkpoints."""
        scope = self.scope
        if scope.header_sha256 is None:
            with _root(self.identity) as root, _child(root, "runs", self.identity) as runs:
                try:
                    os.stat(scope.run_id, dir_fd=runs, follow_symlinks=False)
                except FileNotFoundError:
                    return
                raise PhaseAuthorityError("new run already reserved")
        self._header = self._observe_header()
        if self._header.plugin_record() != pinned.record():
            raise PhaseAuthorityError("original installation differs")
        key = CheckpointKey(scope.deployment_id, scope.run_id, "discovery", "phase")
        if scope.phase == "discovery":
            cp = self._checkpoint(key, allow_absent=True)
            expected = self._selection["discovery"]["checkpoint_sha256"]
            if (None if cp is None else cp.sha256) != expected or (
                    cp is not None and (cp.state != "pending" or cp.schema_version != 3)):
                raise PhaseAuthorityError("original pending discovery differs")
            self._discovery_prior = cp
            return
        scan = self._selection["scan"]
        self._select_scan_inventory(key, scan)
        self._candidates = self._candidate_rows()
        snapshot = self._reader.read()
        selected_scopes, projects, generations = set(), set(), set()
        for row in scan["projects"]:
            _object(row, ("project_id", "candidate_sha256", "project_settings_sha256", "effective_sha256",
                          "disposition", "access", "generation_id", "checkpoint_sha256", "expected_analyzers",
                          "image", "initialize", "retry_audit_id"))
            project = row["project_id"]
            _uuid(project)
            if project in projects or project not in self._candidates:
                raise PhaseAuthorityError("unexpected or duplicate inventory project")
            projects.add(project)
            candidate = self._candidates[project]
            if _hash(_canonical(candidate)) != row["candidate_sha256"]:
                raise PhaseAuthorityError("original candidate differs")
            record = snapshot.by_id(project)
            if record is None or record.source != SourceBinding(**candidate["source"]):
                raise PhaseAuthorityError("current project owner differs")
            self._project_configuration(record, row)
            prior = self._checkpoint(CheckpointKey(scope.deployment_id, scope.run_id, "scan", "scan",
                        project_id=project, instance_id=scan["scanner_instance_id"]), allow_absent=True)
            if (None if prior is None else prior.sha256) != row["checkpoint_sha256"]:
                raise PhaseAuthorityError("selected scan checkpoint differs")
            self._priors[project] = prior
            initialization = _object(row["initialize"], ("checkpoint", "ordering", "report_parent"))
            for item in initialization.values():
                _audit(item)
            _audit(row["retry_audit_id"])
            if row["disposition"] != "scan":
                if (row["disposition"] not in ("complete", "excluded", "blocked")
                        or any(row[k] is not None for k in ("access", "generation_id", "image", "retry_audit_id"))
                        or row["expected_analyzers"] != [] or any(initialization.values())
                        or row["disposition"] == "complete" and (prior is None or prior.state != "success")):
                    raise PhaseAuthorityError("invalid nonexecution project selection")
                continue
            if (record.lifecycle != "active" or record.initialization_state == "pending"
                    or (prior is None) != (initialization["checkpoint"] is not None)
                    or (prior is not None and (prior.schema_version != 2 or prior.state not in ("pending", "failed")))
                    or (row["retry_audit_id"] is not None) != (prior is not None and prior.state == "failed")
                    or prior is not None and prior.state == "failed" and prior.current["reason"] not in
                        ("definite_failure", "reconciled_no_effect", "reconciled_failure", "abandoned_local")):
                raise PhaseAuthorityError("scan attempt or initialization unavailable")
            _uuid(row["generation_id"])
            if row["generation_id"] in generations or row["generation_id"] in (project, scope.run_id):
                raise PhaseAuthorityError("duplicate or overlapping generation")
            generations.add(row["generation_id"])
            if row["access"] not in candidate["access"]:
                raise PhaseAuthorityError("checkout reference not in original inventory")
            access = _access_key(row["access"])
            if access not in self._scopes or self._scopes[access]["credential_id"] != row["access"]["credential_id"]:
                raise PhaseAuthorityError("checkout reference not independently authorized")
            selected_scopes.add(access)
            analyzers = _rows(row["expected_analyzers"])
            if (not analyzers or any(type(a) is not str or re.fullmatch(r"[A-Z0-9_]{1,128}", a) is None for a in analyzers)
                    or len(set(analyzers)) != len(analyzers)):
                raise PhaseAuthorityError("invalid expected analyzer inventory")
            observed = candidate["observation"]
            if record.metadata != SourceMetadata(observed["namespace"], observed["name"], observed["archived"]):
                raise PhaseAuthorityError("current source metadata differs")
            self._initialization(row, prior)
            self._scanner_identity(record, row)
            self._jobs[project] = row
        if projects != set(self._candidates) or selected_scopes != set(self._scopes):
            raise PhaseAuthorityError("incomplete independently selected scan coverage")

    def _select_scan_inventory(self, key, scan):
        """Verify the ordinary same-run terminal discovery and exact published inventory."""
        cp = self._checkpoint(key)
        if (cp.sha256 != scan["discovery_checkpoint_sha256"] or cp.schema_version != 3
                or cp.state not in ("success", "failed") or cp.current["attempt_id"] != scan["inventory_attempt_id"]
                or cp.current["discovery_evidence"]["publication"] != "published"
                or cp.current["discovery_evidence"]["inventory_sha256"] != scan["inventory_sha256"]):
            raise PhaseAuthorityError("original discovery checkpoint differs")
        self._inventory = InventoryStore(self.identity, validate_plugin_settings=self._validator)._observe(
            self._header, scan["inventory_attempt_id"], self._known)
        if (self._inventory.sha256 != scan["inventory_sha256"]
                or self._inventory.document()["disposition"] != cp.current["discovery_evidence"]["disposition"]):
            raise PhaseAuthorityError("original inventory differs")

    def _candidate_rows(self):
        """Return the complete original eligible inventory for ordinary scan work."""
        return {row["project_id"]: row for row in self._inventory.document()["eligible"]}

    def _initialization(self, row, prior):
        """Corroborate explicit ordering/report-parent selections without creating them.

        Only independent external history/ownership evidence can establish
        first-use authority. These checks establish current local presence
        or absence, and reject contradictory initialization selections.
        """
        project = row["project_id"]
        scanner = self._selection["scan"]["scanner_instance_id"]
        order_scope = _scope(self.identity, project, scanner)
        ledger = _read_record(self.identity, _name(order_scope))
        init = row["initialize"]
        if (ledger is None) != (init["ordering"] is not None):
            raise PhaseAuthorityError("generation order initialization differs")
        if ledger is None:
            if prior is not None and prior.state != "pending":
                raise PhaseAuthorityError("prior scan history requires ordering")
        else:
            _, ledger = _ledger(self.identity, project, scanner)
            if any(r["generation_id"] == row["generation_id"] for r in ledger["reservations"]):
                raise PhaseAuthorityError("generation already reserved")
        with _root(self.identity) as root, _child(root, "reports", self.identity) as reports:
            try:
                os.stat(project, dir_fd=reports, follow_symlinks=False)
            except FileNotFoundError:
                present = False
            else:
                with _child(reports, project, self.identity) as directory:
                    try:
                        os.stat(self.scope.run_id, dir_fd=directory, follow_symlinks=False)
                    except FileNotFoundError:
                        present = False
                    else:
                        with _child(directory, self.scope.run_id, self.identity) as run:
                            present = True
                            try:
                                os.stat(row["generation_id"], dir_fd=run, follow_symlinks=False)
                            except FileNotFoundError:
                                pass
                            else:
                                raise PhaseAuthorityError("selected generation already exists")
        if present == (init["report_parent"] is not None):
            raise PhaseAuthorityError("report parent initialization differs")

    def _project_configuration(self, record, row):
        """Observe actual UUID settings and exact independently resolved effective policy."""
        settings = load_project_settings(self.identity, record)
        effective = self._project(record)
        if (type(effective) is not EffectiveConfiguration or effective.project_id != record.project_id
                or _hash(_canonical(settings)) != row["project_settings_sha256"]
                or _hash(_canonical(effective.settings)) != row["effective_sha256"]):
            raise PhaseAuthorityError("current project settings differ")
        ForgeConfiguration(effective.settings, validate_plugin_settings=self._validator)
        return effective

    def _scanner_identity(self, record, row):
        """Corroborate exact local YAML and selected image metadata, without invoking Docker."""
        scan = self._selection["scan"]
        effective = self._project_configuration(record, row)
        selected = resolve_megalinter_settings(effective, instance_id=scan["scanner_instance_id"], plugin_id=scan["plugin_id"])
        image = _object(row["image"], ("repository_digest", "local_image_id", "declared_version", "configuration_sha256"))
        _image_digest(image["repository_digest"])
        _image_digest(image["local_image_id"])
        _digest(image["configuration_sha256"])
        version = image["declared_version"]
        if (version is not None and (type(version) is not str or not 1 <= len(version) <= 128)
                or selected.settings.digest is not None and selected.settings.digest != image["repository_digest"]
                or checksum_central_yaml(selected.central_yaml, effective.settings)[1] != image["configuration_sha256"]):
            raise PhaseAuthorityError("selected scanner provenance differs")
        intelligence = selected.settings.prepared_intelligence
        if intelligence is not None:
            if intelligence != parse_intelligence_selection(scan["prepared_intelligence"]):
                raise PhaseAuthorityError("effective intelligence differs from original selection")
            verify_intelligence_selection(
                intelligence, expected_analyzers=row["expected_analyzers"],
                local_image_id=image["local_image_id"], now=self._clock(),
                excluded_roots=(self.identity.root, scan["workspace_root"], selected.central_yaml,
                                self._selection["control_directory"], *scan["runtime"].values(),
                                *effective.settings["plugins"]["excluded_roots"]),
                known_credentials=self._known)
        elif "prepared_intelligence" in scan:
            raise PhaseAuthorityError("effective intelligence selection unavailable")
        return ScannerIdentity(selected, image["repository_digest"], image["local_image_id"],
                               version, image["configuration_sha256"])

    def scanner_identity(self, project_id):
        """Return the selected locally corroborated scanner identity for actual runtime verification.

        The runtime must independently inspect the pinned image through
        the selected daemon and recheck all policy before execution.
        """
        if self.scope.phase != "scan" or not self.current():
            raise PhaseAuthorityError("scan authority unavailable")
        return self._scanner_identity(self._reader.read().by_id(project_id), self._jobs[project_id])

    def scan_inventory_current(self):
        """Corroborate exact original discovery evidence without nested coordination."""
        try:
            if self.scope.phase != "scan" or not self.current():
                return False
            selected = self._selection["scan"]
            key = CheckpointKey(self.scope.deployment_id, self.scope.run_id, "discovery", "phase")
            cp = self._checkpoint(key)
            if (cp.sha256 != selected["discovery_checkpoint_sha256"] or cp.schema_version != 3
                    or cp.state not in ("success", "failed")
                    or cp.current["attempt_id"] != selected["inventory_attempt_id"]
                    or cp.current["discovery_evidence"]["publication"] != "published"
                    or cp.current["discovery_evidence"]["inventory_sha256"] != selected["inventory_sha256"]):
                return False
            actual = InventoryStore(self.identity, validate_plugin_settings=self._validator)._observe(
                self._header, selected["inventory_attempt_id"], self._known)
            return actual == self._inventory
        except Exception:
            return False

    def authorize_scan_inventory(self, header, attempt_id):
        """Permit read-only original discovery history, never another discovery attempt.

        ManagedDiscovery.resume verifies every earlier terminal inventory as
        well as the selected current one. The independently pinned complete
        checkpoint anchors those earlier exact read references.
        """
        try:
            _uuid(attempt_id)
            if header != self._header or not self.scan_inventory_current():
                return False
            key = CheckpointKey(self.scope.deployment_id, self.scope.run_id, "discovery", "phase")
            cp = self._checkpoint(key)
            return any(event["attempt_id"] == attempt_id and event["state"] in ("success", "failed")
                       for event in cp.document()["history"])
        except Exception:
            return False

    def authorize_run(self, header, attempt_id):
        """Recheck exact original discovery header and current authority for managed operations."""
        try:
            _uuid(attempt_id)
            actual = self._observe_header()
            if not self.current() or header != actual or self._header not in (None, actual):
                return False
            if self.scope.phase == "scan" and attempt_id != self._selection["scan"]["inventory_attempt_id"]:
                return False
            with self._lock:
                if self._attempt is not None and self._attempt != attempt_id:
                    return False
                self._attempt, self._header = attempt_id, actual
            return True
        except Exception:
            return False

    def _request(self, context, request, reference, configuration):
        """Validate exact actual request envelope, configured implementation and credential reference."""
        if context.deployment_id != self.scope.deployment_id or context.kind != "forge":
            raise PhaseAuthorityError("unexpected credential scope")
        row = self._scopes[_scope_key(context)]
        instance, account = configuration.select(context)
        selected = self._registry.select(context.instance_id, kind="forge",
            required_capabilities=tuple(dict.fromkeys((*instance["required_capabilities"], context.operation))))
        self._pinned.verify(selected, deployment_id=context.deployment_id)
        guard_nonsecret_json(request, known_credentials=self._known)
        parsed = parse_forge_request(_canonical(request))
        if (reference != account["credential_id"] or reference != row["credential_id"]
                or _hash(_canonical(instance["configuration"])) != row["configuration_sha256"]
                or parsed["configuration"] != instance["configuration"]
                or parsed["contract_version"] != selected.registration.manifest.contract_version
                or (parsed["instance_id"], parsed["request_id"], parsed["operation"])
                != (context.instance_id, context.request_id, context.operation)
                or parsed["parameters"]["scope"] != {"forge_instance_id": context.forge_instance_id,
                    "account_id": context.account_id, "namespace": context.namespace}):
            raise PhaseAuthorityError("actual forge request differs")
        if context.operation == "discover_repositories":
            detail = PAGE_EVIDENCE_VERSION if PAGE_EVIDENCE_CAPABILITY in selected.registration.manifest.capabilities else None
            if parsed["parameters"].get("coverage_detail") != detail:
                raise PhaseAuthorityError("discovery coverage contract differs")
        return row["environment_name"]

    @staticmethod
    def _appended(prior, running):
        """Check selected prior history and one current append, not a replacement."""
        history = running.document()["history"]
        if prior is None:
            return len(history) == 2 and history[0]["state"] == "pending"
        old = prior.document()["history"]
        return len(history) == len(old) + 1 and history[:-1] == old

    def _issue(self, context, reference, name, unit, recheck):
        """Latch exact work selection and retain only a one-use deferred credential grant."""
        with self._lock:
            if context in self._used or context in self._grants or unit in self._issued or len(self._issued) >= MAX_UNITS:
                raise PhaseAuthorityError("forge attempt already selected")
            grant = CredentialGrant(context, reference)
            self._grants[context] = (grant, name, recheck)
            self._issued.add(unit)
            return grant

    def _discovery_running(self):
        """Require actual version-three running intent, not a proposed request alone."""
        key = CheckpointKey(self.scope.deployment_id, self.scope.run_id, "discovery", "phase")
        cp = self._checkpoint(key)
        if (self._attempt is None or cp.schema_version != 3 or cp.state != "running"
                or cp.current["reason"] != "started" or cp.current["attempt_id"] != self._attempt
                or not self._appended(self._discovery_prior, cp)):
            raise PhaseAuthorityError("discovery intent unavailable")
        return cp.sha256

    def discovery_running(self):
        """Check current exact started discovery intent for local reconciliation."""
        try:
            return (self.scope.phase == "discovery" and self.current()
                    and bool(self._discovery_running()))
        except Exception:
            return False

    def authorize_inventory_retention(self, inventory):
        """Check the exact prepared inventory and independently selected prior intent.

        This is a publication-scope guard, not permission to manufacture
        observations. The runtime separately verifies actual admitted rows,
        registry ownership, effective settings and complete coverage.
        """
        try:
            from noctis_lorica.discovery_inventory import DiscoveryInventory
            from noctis_lorica.discovery_evidence import unresolved_discovery_evidence

            if (self.scope.phase != "discovery" or not self.current()
                    or type(inventory) is not DiscoveryInventory or self._header is None
                    or inventory.run_id != self.scope.run_id or inventory.attempt_id != self._attempt
                    or inventory.document()["header_sha256"] != self._header.sha256):
                return False
            key = CheckpointKey(self.scope.deployment_id, self.scope.run_id, "discovery", "phase")
            checkpoint = self._checkpoint(key)
            history = checkpoint.document()["history"]
            if (checkpoint.schema_version != 3 or checkpoint.state != "running"
                    or len(history) < 3 or checkpoint.current["reason"] != "prepared"
                    or checkpoint.current["attempt_id"] != self._attempt
                    or checkpoint.current["discovery_evidence"] != unresolved_discovery_evidence(inventory.sha256)
                    or history[-2]["state"] != "running" or history[-2]["reason"] != "started"
                    or history[-2]["attempt_id"] != self._attempt):
                return False
            prior = self._discovery_prior
            return (len(history) == 3 and history[0]["state"] == "pending" if prior is None
                    else history[:-2] == prior.document()["history"])
        except Exception:
            return False

    def authorize_discovery(self, context, request, reference):
        """Issue one exact namespace discovery grant only after durable running intent.

        Actual correlated result admission remains a distinct current
        policy and retention check; this grant cannot authorize checkout.
        """
        try:
            if (self.scope.phase != "discovery" or context.operation != "discover_repositories"
                    or not self.current()):
                return None
            intent = self._discovery_running()
            configuration = ForgeConfiguration(self._deployment(), validate_plugin_settings=self._validator)
            name = self._request(context, request, reference, configuration)
            return self._issue(context, reference, name, _scope_key(context),
                               lambda: self._discovery_running() == intent)
        except Exception:
            return None

    def authorize_observation(self, context, observation):
        """Admit only current policy-matching observations from a used discovery grant.

        The dispatcher must supply its actual correlated, validated
        response row. This checks retention scope, not remote truth.
        """
        try:
            with self._lock:
                used = context in self._observed
            if (self.scope.phase != "discovery" or not used or not self.current()
                    or context.operation != "discover_repositories"):
                return False
            self._discovery_running()
            row = validate_repository_observation(observation, namespace=context.namespace)
            guard_nonsecret_json(row, known_credentials=self._known)
            return evaluate_repository_scope(
                ForgeConfiguration(self._deployment(), validate_plugin_settings=self._validator), context,
                source=SourceBinding(context.forge_instance_id, row["native_id"]),
                metadata=SourceMetadata(row["namespace"], row["name"], row["archived"]),
                fork=row["fork"], private=row["private"]) is RepositoryPolicyDecision.ALLOWED
        except Exception:
            return False

    def _checkout_state(self, work, observed_context, observed, request):
        """Corroborate exact original candidate, actual current project and running generation."""
        row = self._jobs[work.project_id]
        candidate = self._candidates[work.project_id]
        record = self._reader.read().by_id(work.project_id)
        source = SourceBinding(**candidate["source"])
        observation = candidate["observation"]
        expected = SourceObservation(source, SourceMetadata(observation["namespace"], observation["name"],
            observation["archived"]), observation["clone_url"], observation["default_branch"],
            observation["fork"], observation["private"])
        context = _context(self.scope.deployment_id, row["access"], work.request_id, native=source.native_id)
        original = _context(self.scope.deployment_id, row["access"], row["access"]["request_id"])
        effective = self._project_configuration(record, row)
        configuration = ForgeConfiguration(effective.settings, validate_plugin_settings=self._validator)
        cp = self._checkpoint(CheckpointKey(self.scope.deployment_id, self.scope.run_id, "scan", "scan",
                    project_id=work.project_id, instance_id=self._selection["scan"]["scanner_instance_id"]))
        params = request["parameters"]
        workspace = _root_path(params["workspace"])
        root = Path(self._selection["scan"]["workspace_root"])
        if (type(work) is not ProjectWork or work.operation != "checkout" or work.deployment_id != self.scope.deployment_id
                or work.instance_id != context.instance_id or work.source != source
                or record.source != source or record.metadata != expected.metadata or record.lifecycle != "active"
                or record.initialization_state == "pending" or observed != expected
                or observed_context not in (context, original)
                or cp.state != "running" or cp.schema_version != 2
                or not self._appended(self._priors[work.project_id], cp)
                or cp.current["reason"] != "started" or cp.current["generation"]["generation_id"] != row["generation_id"]
                or cp.current["scan_evidence"]["expected_analyzers"] != row["expected_analyzers"]
                or params["native_id"] != source.native_id or params["clone_url"] != observation["clone_url"]
                or params["revision"] != observation["revision"]
                or workspace.name != "source" or workspace.parent.parent != root
                or evaluate_repository_scope(configuration, context, source=source, metadata=expected.metadata,
                    fork=expected.fork, private=expected.private) is not RepositoryPolicyDecision.ALLOWED):
            raise PhaseAuthorityError("current exact checkout selection differs")
        for path in (root, workspace.parent, workspace):
            private_directory(path)
        if any(workspace.iterdir()):
            raise PhaseAuthorityError("checkout workspace not empty")
        return context, configuration, cp.sha256

    def authorize_checkout(self, record, work, observed_context, observed, request, reference):
        """Authorize only exact selected original revision and current durable scan attempt.

        No credential value is read until the runner resolves the exact
        returned grant. No source revision is resolved or rediscovered.
        """
        try:
            if self.scope.phase != "scan" or not self.current() or self._reader.read().by_id(work.project_id) != record:
                return None
            context, configuration, digest = self._checkout_state(work, observed_context, observed, request)
            name = self._request(context, request, reference, configuration)
            raw = _canonical(request)
            from noctis_lorica.deployment_loader import _decode
            return self._issue(context, reference, name, work.project_id,
                lambda: self._checkout_state(work, observed_context, observed, _decode(raw))[2] == digest)
        except Exception:
            return None

    def resolve(self, credential_id, *, context):
        """Resolve exactly one current previously issued grant, never ambient or other-phase secrets.

        Wrong reference/context, repeated invocation, changed intent and
        withdrawn authority fail before accessing the selected variable.
        The fresh environment provider never retains credential values.

        :param credential_id: Exact external reference selected by the runner.
        :param context: Exact original authorized invocation context.
        :returns: Current authorized credential, or None on denial.
        """
        try:
            with self._lock:
                selected = self._grants.get(context)
                if selected is None or selected[0].credential_id != credential_id:
                    return None
                grant, name, recheck = self._grants.pop(context)
                self._used.add(context)
            if not self.current() or not recheck():
                return None
            provider = EnvironmentCredentialProvider(grant=grant, bindings={credential_id: name},
                                                     environment=self._environment)
            result = provider.resolve(credential_id, context=context)
            if result is None or not self.current() or not recheck():
                return None
            if context.operation == "discover_repositories":
                with self._lock:
                    self._observed.add(context)
            return result
        except Exception:
            return None
