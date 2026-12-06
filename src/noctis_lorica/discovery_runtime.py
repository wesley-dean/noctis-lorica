"""Compose independently authorized managed discovery without other-phase effects."""

import json
import re
from dataclasses import asdict, dataclass
from datetime import timezone
from pathlib import Path

from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.consumer_evidence import _now
from noctis_lorica.coordinated_names import NameClaim, NameDestination
from noctis_lorica.credentials import OperationContext
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.managed_discovery import ManagedDiscovery
from noctis_lorica.name_allocation import _occupied_keys
from noctis_lorica.phase_authority import PhaseAuthority, PhaseScope
from noctis_lorica.project_configuration import validate_project_settings
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.registry_reader import JsonRegistryReader
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.run_header import _canonical, _hash, build_run_header
from noctis_lorica.run_store import RunStore


class DiscoveryRuntimeError(ApplicationError):
    """Indicate rejected or unresolved independent discovery."""


@dataclass(frozen=True, slots=True)
class _Occupancy:
    """Name-only observation from independently protected complete occupancy."""

    status: str
    binding: None = None
    reason: None = None


class DiscoveryRuntime:
    """Execute exactly one independently selected discovery operation.

    The external issuer and supervisor establish provenance, stable ownership,
    retention, visibility and former-writer containment. Local checks do not
    measure those conditions or grant authority for any other phase.
    """

    def __init__(self, *, scope: PhaseScope, authority_path: Path, authority_sha256: str,
                 evidence_directory: Path, identity, current_deployment, current_project,
                 base_directory: Path, validate_plugin_settings, environment, clock=_now,
                 known_credentials=()):
        """Select protected current inputs without executing or publishing.

        :param scope: Independently selected original discovery or new-run scope.
        :param authority_path: Protected exact authority file.
        :param authority_sha256: Independently retained authority digest.
        :param evidence_directory: Protected independently issued observations.
        :param identity: Independently observed storage identity.
        :param current_deployment: Trusted current resolved deployment loader.
        :param current_project: Trusted current effective UUID settings resolver.
        :param base_directory: Actual trusted deployment loader directory.
        :param validate_plugin_settings: Trusted integration schema validator.
        :param environment: Explicit live credential mapping.
        :param clock: Trusted aware UTC clock.
        :param known_credentials: Explicit already-known disclosure values.
        :raises DiscoveryRuntimeError: Invalid or unavailable selection.
        """
        try:
            if type(scope) is not PhaseScope or scope.phase != "discovery":
                raise DiscoveryRuntimeError("independent discovery scope required")
            self._authority = PhaseAuthority(
                scope=scope, authority_path=authority_path, authority_sha256=authority_sha256,
                evidence_directory=evidence_directory, identity=identity,
                current_deployment=current_deployment, current_project=current_project,
                validate_plugin_settings=validate_plugin_settings, environment=environment,
                clock=clock, known_credentials=known_credentials)
            self._scope, self._identity = scope, identity
            self._load_deployment, self._load_project = current_deployment, current_project
            self._validator, self._clock, self._known = validate_plugin_settings, clock, known_credentials
            self._selection = self._authority.document()["selection"]
            self._policy = self._selection["discovery"]
            self._base = base_directory
            self._reader = JsonRegistryReader(identity, registry_id=scope.registry_id)
            self._runs = RunStore(identity, validate_plugin_settings=self._validator)
            self._claims = tuple(NameClaim(SourceBinding(row["forge_instance_id"], row["native_id"]),
                                           row["preferred_name"])
                                 for row in self._policy["bootstrap"]["mappings"])
            self._destinations = {row["instance_id"]: row for row in self._policy["destinations"]}
            self._ports = tuple(NameDestination(key, self._port(key)) for key in sorted(self._destinations))
            snapshot = self._reader.read()
            self._pending = {row["project_id"]: snapshot.by_id(row["project_id"])
                             for row in self._policy["recover_pending"]}
            if any(record is None or record.lifecycle != "active" or record.initialization_state != "pending"
                   for record in self._pending.values()):
                raise DiscoveryRuntimeError("selected pending registration differs")
            self._admitted, self._fresh, self._initializing, self._project_pins = {}, {}, {}, {}
            self._allocation = None
            self._inventory_passes, self._snapshot, self._coverage = 0, None, None
            self._started = False
            self._header = self._authority.header
            original = self._configuration_snapshot()
            if self._header is not None and self._header.configuration_snapshot() != original:
                raise DiscoveryRuntimeError("original configuration snapshot differs")
        except Exception:
            raise DiscoveryRuntimeError("independent discovery runtime selection rejected") from None

    def _timestamp(self):
        """Return the trusted canonical checkpoint timestamp."""
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise DiscoveryRuntimeError("invalid discovery clock")
        return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def _deployment(self):
        """Require the actual current protected deployment and exact pinned digest."""
        if not self._authority.current():
            raise DiscoveryRuntimeError("discovery authority withdrawn")
        value = self._load_deployment()
        if _hash(_canonical(value)) != self._selection["configuration_sha256"]:
            raise DiscoveryRuntimeError("discovery deployment changed")
        return value

    def _configuration_snapshot(self):
        """Capture the actual resolved deployment and trusted loader directory."""
        return capture_configuration_snapshot(
            EffectiveConfiguration(self._deployment(), None, None), base_directory=self._base,
            validate_plugin_settings=self._validator, known_credentials=self._known)

    def _configuration(self, record):
        """Reobserve actual project settings and independently resolved effective policy.

        Pin the first eligible observation for this invocation. Subsequent
        checks must agree; do not substitute inherited defaults for missing
        files or apply a changed project policy after inventory preparation.
        """
        deployment = self._deployment()
        if record is None:
            return ForgeConfiguration(deployment, validate_plugin_settings=self._validator)
        settings = load_project_settings(self._identity, record)
        validate_project_settings(settings, deployment=deployment, expected_project_id=record.project_id)
        effective = self._load_project(record)
        if (type(effective) is not EffectiveConfiguration or effective.project_id != record.project_id
                or effective.preferred_name != settings["overrides"].get("preferred_name")
                or effective.settings["deployment_id"] != self._scope.deployment_id
                or load_project_settings(self._identity, record) != settings
                or self._deployment() != deployment):
            raise DiscoveryRuntimeError("current effective project settings differ")
        guard_nonsecret_json(settings, known_credentials=self._known)
        guard_nonsecret_json(effective.settings, known_credentials=self._known)
        pin = (_canonical(settings), _canonical(effective.settings))
        if self._project_pins.setdefault(record.project_id, pin) != pin:
            raise DiscoveryRuntimeError("project settings changed during discovery")
        return ForgeConfiguration(effective.settings, validate_plugin_settings=self._validator)

    def _observe(self, context, observation):
        """Retain only actual correlated rows admitted by the exact forge grant."""
        if self._authority.authorize_observation(context, observation) is not True:
            return False
        source = SourceBinding(context.forge_instance_id, observation["native_id"])
        self._admitted.setdefault(source, set()).add((context, _canonical(observation)))
        return True

    def _row_allowed(self, source, context, row, configuration):
        """Recheck an exact originally admitted normalized row against current policy."""
        return ((context, _canonical(row)) in self._admitted.get(source, ())
                and source == SourceBinding(context.forge_instance_id, row["native_id"])
                and evaluate_repository_scope(
                    configuration, context, source=source,
                    metadata=SourceMetadata(row["namespace"], row["name"], row["archived"]),
                    fork=row["fork"], private=row["private"]) is RepositoryPolicyDecision.ALLOWED)

    def _source_authority(self, record, source, context):
        """Allow only actual admitted observation and independently selected local policy."""
        try:
            if record is None:
                if not self._policy["allow_new"]:
                    return False
            elif (record.source != source.source
                  or (record.metadata != source.metadata and not self._policy["allow_metadata"])):
                return False
            row = source.observation()
            return (context in source.access and self._row_allowed(
                source.source, context, row, self._configuration(None))
                and self._authority.authorize_observation(context, row) is True)
        except Exception:
            return False

    def _snapshot_matches(self, snapshot):
        """Check the actual complete observed registry without nested locks."""
        actual = self._reader.read()
        return actual == snapshot and actual.record_sizes == snapshot.record_sizes

    def _port(self, instance_id):
        """Bind a local occupancy reader to one independently selected destination."""
        def read(name):
            """Read the current pinned complete name inventory, not a remote credential."""
            selected = self._allocation
            self._allocation = None
            if (selected is None or selected[1] != name
                    or instance_id not in {port.consumer_instance_id for port in selected[0].destinations}
                    or not self._authority.discovery_running()):
                raise DiscoveryRuntimeError("destination candidate not authorized")
            row = self._destinations[instance_id]
            deployment = self._deployment()
            instance = next(item for item in deployment["instances"] if item["id"] == instance_id)
            if (not ForgeConfiguration(deployment, validate_plugin_settings=self._validator).permits_instance(
                    instance_id, kind="consumer")
                    or _hash(_canonical(instance["configuration"])) != row["configuration_sha256"]):
                raise DiscoveryRuntimeError("destination observation differs")
            occupied = bool(_occupied_keys((name,)) & _occupied_keys(tuple(row["names"])))
            if not self._authority.discovery_running():
                raise DiscoveryRuntimeError("destination observation withdrawn")
            return _Occupancy("occupied" if occupied else "missing")
        return read

    def _destinations_for(self, source):
        """Select the complete independently authorized read-only occupancy ports."""
        if not self._policy["allow_new"] or not self._authority.discovery_running():
            raise DiscoveryRuntimeError("new destination allocation not authorized")
        if source.source not in self._admitted:
            raise DiscoveryRuntimeError("destination allocation lacks admitted source")
        return self._ports

    def _authorize_allocation(self, snapshot, request, name, claims):
        """Authorize the exact current candidate, claims and destination selection."""
        self._allocation = None
        try:
            if (not self._policy["allow_new"] or not self._authority.discovery_running()
                    or not self._snapshot_matches(snapshot) or snapshot.by_source(request.source) is not None
                    or snapshot.source_reservations(request.source) or claims != self._claims
                    or request.destinations != self._ports or not self._ports
                    or request.source not in self._admitted
                    or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}", name) is None):
                return False
            self._allocation = (request, name, snapshot)
            return True
        except Exception:
            return False

    def _authorize_initialization(self, snapshot, request, record, phase, settings):
        """Distinguish newly reserved, explicitly recovered and established settings."""
        try:
            if (not self._authority.discovery_running() or not self._snapshot_matches(snapshot)
                    or record.source != request.source or record.lifecycle != "active"
                    or record.source not in self._admitted):
                return False
            owner = snapshot.by_source(record.source)
            if phase == "reserve":
                allocation = self._allocation
                self._allocation = None
                if (not self._policy["allow_new"] or allocation != (request, record.allocated_name, snapshot)
                        or owner is not None or snapshot.by_id(record.project_id) is not None
                        or record.metadata != request.metadata or record.initialization_state != "pending"
                        or settings is not None or any(
                            _occupied_keys((record.allocated_name,)) & _occupied_keys(tuple(row["names"]))
                            for row in self._destinations.values())):
                    return False
                self._fresh[record.project_id] = record
                return True
            if owner != record:
                return False
            if settings is not None:
                if load_project_settings(self._identity, record) != settings:
                    return False
                validate_project_settings(settings, deployment=self._deployment(),
                                          expected_project_id=record.project_id)
            if phase == "existing":
                return record.initialization_state != "pending" and settings is not None
            if record.initialization_state != "pending":
                return False
            if phase == "create":
                allowed = self._fresh.get(record.project_id) == record and settings is None
            elif phase in ("recover_missing", "recover_existing"):
                allowed = (self._pending.get(record.project_id) == record
                           and (settings is None) == (phase == "recover_missing"))
            elif phase == "complete":
                return self._initializing.get(record.project_id) == record and settings is not None
            else:
                return False
            if allowed:
                self._initializing[record.project_id] = record
            return allowed
        except Exception:
            return False

    def _authorize_inventory(self, snapshot, coverage):
        """Check exact configured scope and actual coordinated registry before retention."""
        try:
            configuration = self._configuration(None)
            expected = [(i["id"], i["forge_instance_id"], a["id"], ns)
                        for i in configuration.instances for a in i["accounts"] for ns in a["namespaces"]]
            actual = [(row.instance_id, row.installation_id, row.account_id, row.namespace)
                      for account in coverage.accounts for row in account.namespaces]
            if (not self._authority.discovery_running() or not self._snapshot_matches(snapshot)
                    or coverage.deployment_id != self._scope.deployment_id or expected != actual
                    or self._inventory_passes >= 2
                    or self._coverage is not None and self._coverage != coverage):
                return False
            self._inventory_passes += 1
            self._snapshot, self._coverage = snapshot, coverage
            return True
        except Exception:
            return False

    def _contained(self):
        """Require current independent containment and completed coordinated reconciliation."""
        return self._inventory_passes == 2 and self._authority.current()

    def _retention(self, inventory):
        """Reverify prepared bytes, coverage, actual owners and current effective policy."""
        try:
            if (not self._contained() or not self._authority.authorize_inventory_retention(inventory)
                    or not self._snapshot_matches(self._snapshot)):
                return False
            document = inventory.document()
            coverage = [{key: value for key, value in row.items() if key != "request_id"}
                        for row in document["coverage"]]
            expected = [asdict(row) for account in self._coverage.accounts for row in account.namespaces]
            if _canonical(coverage) != _canonical(expected):
                return False
            configuration = self._configuration(None)
            availability = {row["project_id"]: row for row in document["availability"]}
            if set(availability) != {record.project_id for record in self._snapshot.records}:
                return False
            for record in self._snapshot.records:
                row = availability[record.project_id]
                if row["source"] != asdict(record.source):
                    return False
                if row["status"] == "observed" and not any(
                        self._row_allowed(record.source, context, json.loads(raw), configuration)
                        for context, raw in self._admitted.get(record.source, ())):
                    return False
            for project_id in self._project_pins:
                record = self._snapshot.by_id(project_id)
                if record is None:
                    return False
                self._configuration(record)
            for candidate in document["eligible"]:
                record = self._snapshot.by_id(candidate["project_id"])
                row = candidate["observation"]
                if (record is None or candidate["source"] != asdict(record.source)
                        or record.lifecycle != "active" or record.initialization_state == "pending"
                        or record.metadata != SourceMetadata(row["namespace"], row["name"], row["archived"])):
                    return False
                effective = self._configuration(record)
                for access in candidate["access"]:
                    context = OperationContext(self._scope.deployment_id, access["instance_id"], "forge",
                        "discover_repositories", access["request_id"], access["installation_id"],
                        access["account_id"], access["namespace"])
                    _, account = configuration.select(context)
                    if (account["credential_id"] != access["credential_id"]
                            or not self._row_allowed(record.source, context, row, configuration)
                            or not self._row_allowed(record.source, context, row, effective)):
                        return False
            return (self._snapshot_matches(self._snapshot)
                    and self._authority.authorize_inventory_retention(inventory))
        except Exception:
            return False

    def execute(self):
        """Create or select the exact original run and execute only managed discovery.

        :returns: Exact verified terminal discovery result.
        :raises DiscoveryRuntimeError: Denied or unresolved durable work; inspect
            the selected run and checkpoint, never implicitly retry.
        """
        try:
            if self._started or not self._authority.current():
                raise DiscoveryRuntimeError("discovery execution not available")
            self._started = True
            if self._header is None:
                header = build_run_header(
                    storage_id=self._identity.storage_id, configuration=self._configuration_snapshot(),
                    plugins=self._authority.pinned, created_at=self._timestamp(),
                    phases=("discovery", "scan", "consume"), inventory_run_id=self._scope.run_id,
                    inventory_sha256=None, validate_plugin_settings=self._validator,
                    known_credentials=self._known)
                if not self._authority.current():
                    raise DiscoveryRuntimeError("new run authority withdrawn")
                self._header = self._runs.create(header, known_credentials=self._known)
            manager = ManagedDiscovery(
                self._identity, run_id=self._scope.run_id, header_sha256=self._header.sha256,
                authorize=self._authority.authorize_run, integrity_verified=self._authority.current,
                quiescent=self._authority.current, contained=self._contained,
                validate_plugin_settings=self._validator, known_credentials=self._known)
            return manager.execute(
                expected_checkpoint_sha256=self._policy["checkpoint_sha256"], timestamp=self._timestamp,
                registry=self._authority.registry, working_directory=Path(self._selection["control_directory"]),
                dispatch_options={"nonsecret": self._selection["nonsecret"], "provider": self._authority,
                                  "authorize": self._authority.authorize_discovery,
                                  "authorize_observation": self._observe},
                reconciliation_options={"registry_id": self._scope.registry_id, "claims": self._claims,
                    "current_deployment": self._deployment, "current_configuration": self._configuration,
                    "destinations_for": self._destinations_for, "authorize_source": self._source_authority,
                    "authorize_inventory": self._authorize_inventory,
                    "authorize_allocation": self._authorize_allocation,
                    "authorize_initialization": self._authorize_initialization},
                authorize_retention=self._retention)
        except Exception:
            raise DiscoveryRuntimeError("independent discovery rejected or unresolved; inspect exact durable state") from None
