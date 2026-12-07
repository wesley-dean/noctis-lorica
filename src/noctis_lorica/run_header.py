"""Define canonical run headers preserving independently resolved inputs.

ADR-091 binds the original protected configuration and plugin snapshots to
one run UUID and explicit inventory identity. These records are provenance,
not authorization, current plugin observations, or proof of actual inventory.
"""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.configuration_snapshot import ConfigurationSnapshot, capture_configuration_snapshot
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _digest, _path, _text, _token
from noctis_lorica.plugin_identity import RunPluginIdentity
from noctis_lorica.plugin_manifest import _ENTRYPOINT, _VERSION
from noctis_lorica.scan_manifest import _timestamp, _uuid

MAX_HEADER_BYTES = 16 * 1024 * 1024
_PHASES = ("discovery", "scan", "consume")
_FIELDS = {"schema_version", "deployment_id", "storage_id", "run_id", "created_at",
           "phases", "inventory", "configuration", "plugins"}
_DERIVED_FIELDS = {"mode", "registry_id", "source_run_id", "source_header_sha256",
                   "inventory_header_sha256", "inventory_attempt_id", "project_id",
                   "scanner_instance_id", "source_checkpoint_sha256", "generation_id",
                   "manifest_sha256", "target_instance_id", "analyzer_id",
                   "artifact_path", "artifact_sha256", "project_configuration_sha256",
                   "selection_sha256"}
_PLUGIN_FIELDS = {"instance_id", "plugin_id", "kind", "version", "contract_version",
                  "required_capabilities", "manifest_path", "entrypoint", "manifest_sha256",
                  "executable_sha256", "manifest_mode", "executable_mode"}


class RunHeaderError(ApplicationError):
    """Indicate invalid, inconsistent or unsupported run provenance."""


def new_run_id() -> str:
    """Return a UUIDv4 candidate; durable reservation is a separate operation."""
    return str(uuid4())


def _canonical(value: object) -> bytes:
    """Encode a finite JSON value in the established Noctis canonical form."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def _hash(record: bytes) -> str:
    """Return the SHA-256 of exact bytes, without claiming origin integrity."""
    return hashlib.sha256(record).hexdigest()


def _object(value: object, fields: set[str]) -> dict:
    """Require the exact decoded version-one member set."""
    if type(value) is not dict or value.keys() != fields:
        raise RunHeaderError("invalid run header fields")
    return value


def _version(value: object) -> None:
    """Reject Boolean, unsupported or non-integer schema versions."""
    if type(value) is not int or value != 1:
        raise RunHeaderError("unsupported run header version")


def _wrapped(value: object) -> dict:
    """Check a protected nested snapshot against its declared canonical digest."""
    wrapper = _object(value, {"sha256", "snapshot"})
    _digest(wrapper["sha256"])
    if _hash(_canonical(wrapper["snapshot"])) != wrapper["sha256"]:
        raise RunHeaderError("run snapshot digest mismatch")
    return wrapper["snapshot"]


def _configuration(value: object, deployment_id: str,
                   validator: Callable[[str, str, dict], None] | None,
                   known_credentials: tuple[str, ...]) -> dict:
    """Revalidate the complete deployment-level ADR-054 resolved snapshot.

    Use its original base directory and trusted integration schema validator;
    do not resolve it again with the current environment or runtime options.

    :param value: Wrapped original canonical configuration and digest.
    :param deployment_id: Independent expected deployment scope.
    :param validator: Trusted nonsecret integration schema validator.
    :param known_credentials: Already-known credential values.
    :returns: Validated original deployment settings.
    :raises ApplicationError: Invalid snapshot or mismatched scope.
    """
    snapshot = _object(_wrapped(value), {"schema_version", "base_directory", "deployment",
                                        "project_id", "preferred_name"})
    _version(snapshot["schema_version"])
    if snapshot["project_id"] is not None or snapshot["preferred_name"] is not None:
        raise RunHeaderError("run requires a deployment-level configuration snapshot")
    effective = EffectiveConfiguration(snapshot["deployment"], None, None)
    rebuilt = capture_configuration_snapshot(effective, base_directory=Path(snapshot["base_directory"]),
                                              validate_plugin_settings=validator,
                                              known_credentials=known_credentials)
    if rebuilt.record != _canonical(snapshot) or effective.settings["deployment_id"] != deployment_id:
        raise RunHeaderError("run configuration scope or representation mismatch")
    return effective.settings


def _plugins(value: object, deployment_id: str, run_id: str, settings: dict) -> None:
    """Validate original plugin identity shape and exact configured bindings.

    This is a stored provenance check, not an installation observation.
    Current content comparison remains the responsibility of ADR-050.

    :param value: Wrapped original plugin identity and digest.
    :param deployment_id: Expected deployment identifier.
    :param run_id: Expected canonical run UUID.
    :param settings: Validated original deployment settings.
    :raises ApplicationError: Invalid plugin identity or inconsistent binding.
    """
    snapshot = _object(_wrapped(value), {"schema_version", "deployment_id", "run_id", "instances"})
    _version(snapshot["schema_version"])
    if snapshot["deployment_id"] != deployment_id or snapshot["run_id"] != run_id:
        raise RunHeaderError("run plugin scope mismatch")
    instances = snapshot["instances"]
    configured = {item["id"]: item for item in settings["instances"]}
    if type(instances) is not list or len(instances) != len(configured):
        raise RunHeaderError("run plugin bindings missing or unexpected")
    ids = []
    for item in instances:
        row = _object(item, _PLUGIN_FIELDS)
        instance_id = _token(row["instance_id"])
        ids.append(instance_id)
        config = configured.get(instance_id)
        if (config is None or row["plugin_id"] != config["plugin"] or row["kind"] != config["kind"]
                or row["required_capabilities"] != config["required_capabilities"]):
            raise RunHeaderError("run plugin binding mismatch")
        _version(row["contract_version"])
        if (type(row["version"]) is not str or not 1 <= len(row["version"]) <= 128
                or re.fullmatch(_VERSION, row["version"]) is None
                or type(row["entrypoint"]) is not str or not 1 <= len(row["entrypoint"]) <= 1024
                or re.fullmatch(_ENTRYPOINT, row["entrypoint"]) is None):
            raise RunHeaderError("invalid run plugin metadata")
        path = _path(row["manifest_path"], absolute=True)
        if not path.endswith("/plugin.json"):
            raise RunHeaderError("invalid run plugin manifest path")
        for key in ("manifest_sha256", "executable_sha256"):
            _digest(row[key])
        for key in ("manifest_mode", "executable_mode"):
            mode = row[key]
            if type(mode) is not int or not 0 <= mode <= 0o7777 or mode & 0o022:
                raise RunHeaderError("invalid run plugin protection metadata")
        if not row["executable_mode"] & 0o111:
            raise RunHeaderError("invalid run plugin executable metadata")
    if ids != sorted(configured):
        raise RunHeaderError("run plugin bindings duplicate or unordered")


@dataclass(frozen=True, slots=True, repr=False)
class RunHeader:
    """Retain exact immutable canonical header bytes and scoped identifiers.

    Direct construction is not proof of validation. The filesystem adapter
    reparses bytes before publication; current authority remains independent.
    """

    deployment_id: str
    storage_id: str
    run_id: str
    record: bytes

    @property
    def sha256(self) -> str:
        """Return the digest of the entire canonical header."""
        return _hash(self.record)

    def document(self) -> dict:
        """Return a fresh decoded copy for trusted composition only."""
        return json.loads(self.record)

    def configuration_snapshot(self) -> ConfigurationSnapshot:
        """Recover exact protected ADR-054 bytes and their validated digest."""
        item = self.document()["configuration"]
        return ConfigurationSnapshot(_canonical(item["snapshot"]), item["sha256"])

    def plugin_record(self) -> bytes:
        """Recover exact ADR-050 bytes for current installation verification."""
        return _canonical(self.document()["plugins"]["snapshot"])


def _derived(value: dict, settings: dict) -> None:
    """Validate explicit derived intent without establishing current authorization.

    Version two is reserved for one project and one scan or delivery
    operation. Selection hashes pin independently authorized inputs.
    """
    intent = _object(value["derived"], _DERIVED_FIELDS)
    mode = intent["mode"]
    if type(mode) is not str or mode not in ("replay", "rescan"):
        raise RunHeaderError("invalid derived run mode")
    for field in ("registry_id", "source_run_id", "inventory_attempt_id", "project_id", "generation_id"):
        _uuid(intent[field])
    roles = (value["run_id"], intent["source_run_id"], intent["inventory_attempt_id"],
             intent["project_id"], intent["generation_id"])
    if len(set(roles)) != len(roles) or value["inventory"]["run_id"] == value["run_id"]:
        raise RunHeaderError("overlapping derived run identity")
    for field in ("source_header_sha256", "inventory_header_sha256", "source_checkpoint_sha256",
                  "manifest_sha256", "project_configuration_sha256", "selection_sha256"):
        _digest(intent[field])
    if (value["inventory"]["run_id"] == intent["source_run_id"]
            and intent["inventory_header_sha256"] != intent["source_header_sha256"]):
        raise RunHeaderError("derived inventory header mismatch")
    _token(intent["scanner_instance_id"])
    _token(intent["target_instance_id"])
    phase, kind = ("consume", "consumer") if mode == "replay" else ("scan", "scanner")
    if value["phases"] != [phase]:
        raise RunHeaderError("derived phase selection differs")
    target = next((row for row in settings["instances"] if row["id"] == intent["target_instance_id"]), None)
    if target is None or target["kind"] != kind or not target["enabled"]:
        raise RunHeaderError("derived target not enabled")
    if mode == "replay":
        _text(intent["analyzer_id"])
        _path(intent["artifact_path"], absolute=False)
        _digest(intent["artifact_sha256"])
    elif any(intent[field] is not None for field in ("analyzer_id", "artifact_path", "artifact_sha256")):
        raise RunHeaderError("rescan cannot select a delivery artifact")


def parse_run_header(record: bytes, *,
                     validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                     known_credentials: tuple[str, ...] = ()) -> RunHeader:
    """Validate original canonical bytes, their nested snapshots and scope.

    Pending discovery references the current run's future inventory by UUID,
    never by a mutable latest path. Without discovery, an exact inventory
    digest is required. No actual inventory bytes are read here.

    :param record: Complete canonical version-one run header bytes.
    :param validate_plugin_settings: Trusted integration settings validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Validated immutable header.
    :raises RunHeaderError: Malformed, noncanonical or inconsistent provenance.
    """
    if type(record) is not bytes or not 1 <= len(record) <= MAX_HEADER_BYTES:
        raise RunHeaderError("invalid run header length")
    try:
        value = _decode(record)
        if type(value) is not dict or type(value.get("schema_version")) is not int:
            raise RunHeaderError("invalid run header version")
        schema = value["schema_version"]
        if schema not in (1, 2):
            raise RunHeaderError("unsupported run header version")
        _object(value, _FIELDS if schema == 1 else _FIELDS | {"derived"})
        guard_nonsecret_json(value, known_credentials=known_credentials)
        if _canonical(value) != record:
            raise RunHeaderError("noncanonical run header")
        deployment_id = _token(value["deployment_id"])
        storage_id, run_id = _uuid(value["storage_id"]), _uuid(value["run_id"])
        _timestamp(value["created_at"])
        phases = value["phases"]
        if type(phases) is not list or not phases or phases != [p for p in _PHASES if p in phases]:
            raise RunHeaderError("invalid original run phase selection")
        inventory = _object(value["inventory"], {"run_id", "sha256"})
        inventory_id = _uuid(inventory["run_id"])
        if "discovery" in phases:
            if inventory_id != run_id or inventory["sha256"] is not None:
                raise RunHeaderError("invalid pending discovery inventory identity")
        else:
            _digest(inventory["sha256"])
        settings = _configuration(value["configuration"], deployment_id,
                                  validate_plugin_settings, known_credentials)
        _plugins(value["plugins"], deployment_id, run_id, settings)
        if schema == 2:
            _derived(value, settings)
        return RunHeader(deployment_id, storage_id, run_id, record)
    except (ApplicationError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        raise RunHeaderError("invalid or inconsistent run header") from None


def build_run_header(*, storage_id: str, configuration: ConfigurationSnapshot,
                     plugins: RunPluginIdentity, created_at: str, phases: tuple[str, ...],
                     inventory_run_id: str, inventory_sha256: str | None,
                     derived: dict | None = None,
                     validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                     known_credentials: tuple[str, ...] = ()) -> RunHeader:
    """Combine exact independently captured run inputs without I/O.

    Capture the plugin identity using a fresh candidate run ID before this
    step. Do not recapture either snapshot for an existing run.

    :param storage_id: Independently expected persistent storage UUID.
    :param configuration: Original protected deployment-level snapshot.
    :param plugins: Original captured run plugin identity.
    :param created_at: Fixed six-fractional-digit UTC timestamp.
    :param phases: Original ordered nonempty subset of processing phases.
    :param inventory_run_id: Explicit current or previously resolved inventory run.
    :param inventory_sha256: Null for pending discovery; otherwise exact inventory digest.
    :param derived: Exact version-two derived intent, or None for version one.
    :param validate_plugin_settings: Independent trusted integration validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Validated canonical run header.
    :raises RunHeaderError: Invalid snapshot, identity or original intent.
    """
    if (type(configuration) is not ConfigurationSnapshot or type(plugins) is not RunPluginIdentity
            or type(phases) is not tuple or type(configuration.record) is not bytes
            or not 1 <= len(configuration.record) <= MAX_HEADER_BYTES):
        raise RunHeaderError("invalid run header inputs")
    try:
        config = _decode(configuration.record)
        plugin_bytes = plugins.record()
        if not 1 <= len(plugin_bytes) <= MAX_HEADER_BYTES or _canonical(config) != configuration.record:
            raise RunHeaderError("invalid original snapshot bytes")
        value = {"schema_version": 1, "deployment_id": plugins.deployment_id,
                 "storage_id": storage_id, "run_id": plugins.run_id, "created_at": created_at,
                 "phases": list(phases), "inventory": {"run_id": inventory_run_id, "sha256": inventory_sha256},
                 "configuration": {"sha256": configuration.sha256, "snapshot": config},
                 "plugins": {"sha256": _hash(plugin_bytes), "snapshot": _decode(plugin_bytes)}}
        if derived is not None:
            value.update(schema_version=2, derived=derived)
        return parse_run_header(_canonical(value), validate_plugin_settings=validate_plugin_settings,
                                known_credentials=known_credentials)
    except (ApplicationError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        raise RunHeaderError("invalid or inconsistent run header inputs") from None
