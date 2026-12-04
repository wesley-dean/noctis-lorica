"""Create protected canonical configuration records and redacted inspection views.

Only trusted, nonsecret configuration metadata belongs in a protected snapshot.
The public inspection projection deliberately excludes opaque operator strings.
Neither boundary resolves credentials or establishes execution authorization.
"""

import hashlib
import json
import math
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.disclosure_guard import CredentialDisclosureError, guard_nonsecret_json
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.project_configuration import validate_project_settings


class ConfigurationSnapshotError(ConfigurationError):
    """Indicate an invalid configuration snapshot input without reflecting data."""


@dataclass(frozen=True, slots=True)
class ConfigurationSnapshot:
    """Hold exact canonical bytes and their SHA-256 digest for protected storage.

    The record contains administrative metadata, not resolved secrets. It is
    intentionally excluded from repr; a digest is not proof of trusted origin.
    """

    record: bytes = field(repr=False)
    sha256: str


def _validate_json_tree(value: object) -> None:
    """Reject non-JSON values, cycles and excessive nesting before schema checks.

    The loader already imposes a 64-container depth limit. Reapply it to
    mutable in-memory settings to prevent cyclic or nonfinite data from
    entering the decoded validator or the canonical encoder.

    :param value: Candidate decoded settings tree.
    :raises ConfigurationSnapshotError: Invalid JSON representation.
    """
    pending = [(value, 0)]
    while pending:
        node, depth = pending.pop()
        if type(node) in (dict, list):
            if depth >= 64:
                raise ConfigurationSnapshotError("invalid configuration snapshot nesting")
            if type(node) is dict:
                if any(type(key) is not str for key in node):
                    raise ConfigurationSnapshotError("invalid configuration snapshot member")
                children = (*node.keys(), *node.values())
            else:
                children = node
            pending.extend((child, depth + 1) for child in children)
        elif type(node) is str:
            if any(0xD800 <= ord(char) <= 0xDFFF for char in node):
                raise ConfigurationSnapshotError("invalid configuration snapshot Unicode")
        elif type(node) is float:
            if not math.isfinite(node):
                raise ConfigurationSnapshotError("invalid configuration snapshot number")
        elif node is not None and type(node) not in (bool, int):
            raise ConfigurationSnapshotError("invalid configuration snapshot value")


def _validate_effective(
    effective: EffectiveConfiguration,
    validate_plugin_settings: Callable[[str, str, dict], None] | None,
) -> None:
    """Recheck mutable resolved settings before inspection or serialization.

    :param effective: Resolved configuration from the trusted application boundary.
    :param validate_plugin_settings: Independent trusted nonsecret schema validator.
    :raises ConfigurationError: Invalid resolved configuration or metadata.
    """
    if type(effective) is not EffectiveConfiguration:
        raise ConfigurationSnapshotError("invalid effective configuration record")
    _validate_json_tree(effective.settings)
    validate_deployment(effective.settings, validate_plugin_settings=validate_plugin_settings)
    if effective.project_id is None:
        if effective.preferred_name is not None:
            raise ConfigurationSnapshotError("unexpected project configuration metadata")
    else:
        overrides = {} if effective.preferred_name is None else {"preferred_name": effective.preferred_name}
        validate_project_settings({"schema_version": 1,
                                   "deployment_id": effective.settings["deployment_id"],
                                   "project_id": effective.project_id,
                                   "overrides": overrides},
                                  deployment=effective.settings, expected_project_id=effective.project_id)
    if not effective.settings["enabled"] and any(item["enabled"] for item in effective.settings["instances"]):
        raise ConfigurationSnapshotError("inconsistent effective enable policy")
    if any(not {"timeout_seconds", "workers"} <= item.keys() for item in effective.settings["instances"]):
        raise ConfigurationSnapshotError("unresolved instance execution settings")
    allowed = effective.settings["policy"]["allowed_consumers"]
    if any(item["kind"] == "consumer" and item["enabled"] and item["id"] not in allowed
           for item in effective.settings["instances"]):
        raise ConfigurationSnapshotError("inconsistent effective consumer policy")


def capture_configuration_snapshot(
    effective: EffectiveConfiguration, *, base_directory: Path,
    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
    known_credentials: tuple[str, ...] = (),
) -> ConfigurationSnapshot:
    """Serialize validated nonsecret run inputs deterministically without I/O.

    The resolved deployment directory is retained for relative integration
    settings. Callers must supply the original trusted loader directory and
    keep the result protected. No provider, environment or filesystem is read.
    Validation cannot identify arbitrary secrets hidden in plausible metadata;
    independent nonsecret validation and trusted input ownership are required.

    :param effective: Trusted resolved configuration, not modified since resolution.
    :param base_directory: Absolute resolved directory from the deployment loader.
    :param validate_plugin_settings: Trusted validator required for nonempty settings.
    :param known_credentials: Explicit already-known current values; no secret lookup.
    :returns: Canonical version-one UTF-8 JSON bytes and lowercase SHA-256 digest.
    :raises ConfigurationError: Invalid resolved settings, directory or JSON data.
    """
    _validate_effective(effective, validate_plugin_settings)
    if not isinstance(base_directory, Path):
        raise ConfigurationSnapshotError("invalid configuration base directory")
    base = str(base_directory)
    if (not base_directory.is_absolute() or base.startswith("//") or ".." in base_directory.parts
            or "\\" in base or len(base) > 4096 or base != base.strip()
            or any(unicodedata.category(char).startswith("C") for char in base)):
        raise ConfigurationSnapshotError("invalid configuration base directory")
    document = {"schema_version": 1, "base_directory": base,
                "deployment": effective.settings, "project_id": effective.project_id,
                "preferred_name": effective.preferred_name}
    try:
        guard_nonsecret_json(document, known_credentials=known_credentials)
        record = json.dumps(document, sort_keys=True, ensure_ascii=True, allow_nan=False,
                            separators=(",", ":")).encode("utf-8")
    except (CredentialDisclosureError, TypeError, ValueError, RecursionError, OverflowError):
        raise ConfigurationSnapshotError("invalid configuration snapshot JSON") from None
    return ConfigurationSnapshot(record, hashlib.sha256(record).hexdigest())


def inspect_configuration(
    effective: EffectiveConfiguration, *,
    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
) -> dict:
    """Return an allowlisted redacted view, not a replayable snapshot.

    Instance ordinals follow declaration order. No opaque strings, paths,
    plugin payloads, references, account names, patterns or hashes are shown.
    Fixed kind names, booleans, limits and counts describe the resolved policy.

    :param effective: Trusted resolved configuration.
    :param validate_plugin_settings: Trusted validator required for nonempty settings.
    :returns: Fresh JSON-compatible inspection projection.
    :raises ConfigurationError: Invalid resolved settings or project metadata.
    """
    _validate_effective(effective, validate_plugin_settings)
    settings = effective.settings
    policy = settings["policy"]
    return {"schema_version": 1, "redacted": True, "enabled": settings["enabled"],
            "project_selected": effective.project_id is not None,
            "preferred_name_requested": effective.preferred_name is not None,
            "execution": dict(settings["execution"]),
            "retention_days": settings["storage"]["retention_days"],
            "plugin_search_root_count": len(settings["plugins"]["search_paths"]),
            "plugin_excluded_root_count": len(settings["plugins"]["excluded_roots"]),
            "policy": {"include_archived": policy["include_archived"],
                       "include_forks": policy["include_forks"],
                       "include_private": policy["include_private"],
                       "allowed_consumer_count": len(policy["allowed_consumers"])},
            "instances": [{"ordinal": ordinal, "kind": item["kind"], "enabled": item["enabled"],
                           "timeout_seconds": item["timeout_seconds"], "workers": item["workers"],
                           "configuration_present": bool(item["configuration"]),
                           "credential_reference_count": (len(item["accounts"]) if item["kind"] == "forge"
                                                          else int(item["kind"] == "consumer"))}
                          for ordinal, item in enumerate(settings["instances"], 1)]}
