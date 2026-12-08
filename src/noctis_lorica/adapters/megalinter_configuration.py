"""Validate the operator-owned MegaLinter reference settings under ADR-095.

The schema is intentionally conservative. This module does not resolve
images, parse native YAML, build container commands or invoke a scanner.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.central_yaml import observe_central_yaml, validate_yaml_path
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.intelligence_selection import REFERENCE_IMAGE, parse_intelligence_selection
from noctis_lorica.scanner_execution_identity import (
    ScannerExecutionIdentity, parse_execution_identity,
)

_REQUIRED = {"image", "config_path"}
_OPTIONAL = {"tag", "digest", "network", "mounts", "resources", "execution_identity", "prepared_intelligence"}
_COMPONENT = r"[a-z0-9]+(?:[._-][a-z0-9]+)*"
_TAG = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}"
_MOUNTS = {"source": "read-only", "configuration": "read-only", "reports": "read-write"}


class MegaLinterSettingsError(ConfigurationError):
    """Indicate unsupported or unavailable reference scanner configuration."""


@dataclass(frozen=True, slots=True, repr=False)
class ScannerResources:
    """Record explicit per-container resource policy, not measured capacity."""

    cpu_count: int
    memory_mib: int
    pids_limit: int


@dataclass(frozen=True, slots=True, repr=False)
class MegaLinterSettings:
    """Describe a validated candidate image and central configuration policy.

    Exactly one of tag or digest is populated. Mount roles are fixed and
    cannot specify host or container paths. Network none is the only
    supported initial policy; this record does not enforce isolation.
    """

    image: str
    tag: str | None
    digest: str | None
    config_path: str
    network: str
    mounts: tuple[tuple[str, str], ...]
    resources: ScannerResources
    execution_identity: ScannerExecutionIdentity | None
    prepared_intelligence: bytes | None = None

    @property
    def image_reference(self) -> str:
        """Return the declared candidate image reference, not runtime identity."""
        return self.image + (":" + self.tag if self.tag is not None else "@" + self.digest)


@dataclass(frozen=True, slots=True, repr=False)
class ResolvedMegaLinter:
    """Bind a selected effective scanner to its observed central YAML and limits."""

    instance_id: str
    plugin_id: str
    settings: MegaLinterSettings
    central_yaml: Path
    workers: int
    timeout_seconds: int


def _image(value: object) -> str:
    """Accept a conservative untagged container repository name.

    Optional registry port requires an explicit slash-separated repository.
    No scheme, embedded tag, digest, shell syntax or implicit latest tag is
    accepted. Runtime availability and registry identity remain separate.

    :param value: Candidate repository name.
    :returns: Original validated name.
    :raises MegaLinterSettingsError: Unsupported repository syntax.
    """
    if type(value) is not str or not 1 <= len(value) <= 255:
        raise MegaLinterSettingsError("invalid scanner image name")
    components = value.split("/")
    first = components[0]
    if ":" in first:
        host, separator, port = first.partition(":")
        if (len(components) < 2 or not separator
                or not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", host)
                or not re.fullmatch(r"[1-9][0-9]{0,4}", port) or int(port) > 65535):
            raise MegaLinterSettingsError("invalid scanner image registry")
        components = components[1:]
    if any(re.fullmatch(_COMPONENT, part) is None for part in components):
        raise MegaLinterSettingsError("invalid scanner image name")
    return value


def _limit(value: object, minimum: int, maximum: int) -> int:
    """Validate one exact integer without coercing Boolean or text values."""
    if type(value) is not int or not minimum <= value <= maximum:
        raise MegaLinterSettingsError("invalid scanner resource or execution limit")
    return value


def parse_megalinter_settings(value: object) -> MegaLinterSettings:
    """Validate a closed scanner schema with fixed isolation defaults.

    Generic workers and timeout are resolved under ADR-053, not accepted
    inside this vendor object. No arbitrary mounts, environment, arguments,
    privileged mode, host network or repository-local configuration exist.

    :param value: Finite decoded nonsecret scanner-specific settings.
    :returns: Immutable typed policy with explicit conservative defaults.
    :raises MegaLinterSettingsError: Invalid or unsupported settings.
    """
    if type(value) is not dict or not _REQUIRED <= value.keys() <= _REQUIRED | _OPTIONAL:
        raise MegaLinterSettingsError("invalid scanner settings fields")
    if ("tag" in value) == ("digest" in value):
        raise MegaLinterSettingsError("select exactly one scanner tag or digest")
    image = _image(value["image"])
    tag, digest = value.get("tag"), value.get("digest")
    if "tag" in value and (type(tag) is not str or re.fullmatch(_TAG, tag) is None
                           or tag.lower() == "latest"):
        raise MegaLinterSettingsError("invalid scanner image tag")
    if "digest" in value and (type(digest) is not str
                              or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None
                              or digest == "sha256:" + "0" * 64):
        raise MegaLinterSettingsError("invalid scanner image digest")
    network = value.get("network", "none")
    if type(network) is not str or network != "none":
        raise MegaLinterSettingsError("unsupported scanner network policy")
    mounts = value.get("mounts", _MOUNTS)
    if type(mounts) is not dict or mounts != _MOUNTS:
        raise MegaLinterSettingsError("unsupported scanner mount policy")
    resources = value.get("resources", {"cpu_count": 2, "memory_mib": 4096, "pids_limit": 256})
    if type(resources) is not dict or set(resources) != {"cpu_count", "memory_mib", "pids_limit"}:
        raise MegaLinterSettingsError("invalid scanner resource fields")
    limits = ScannerResources(_limit(resources["cpu_count"], 1, 64),
                              _limit(resources["memory_mib"], 128, 262144),
                              _limit(resources["pids_limit"], 32, 4096))
    try:
        identity = (None if "execution_identity" not in value
                    else parse_execution_identity(value["execution_identity"]))
        intelligence = (None if "prepared_intelligence" not in value
                        else parse_intelligence_selection(value["prepared_intelligence"]))
        if intelligence is not None and (image != REFERENCE_IMAGE or identity is None):
            raise MegaLinterSettingsError("unsupported prepared intelligence profile")
        path = validate_yaml_path(value["config_path"])
        guard_nonsecret_json(value)
    except ApplicationError:
        raise MegaLinterSettingsError("invalid scanner configuration metadata") from None
    return MegaLinterSettings(image, tag, digest, path, network, tuple(_MOUNTS.items()), limits, identity, intelligence)


def validate_megalinter_settings(value: object) -> None:
    """Validate metadata without applying defaults to the deployment object."""
    parse_megalinter_settings(value)


def resolve_megalinter_settings(effective: EffectiveConfiguration, *, instance_id: str,
                                plugin_id: str) -> ResolvedMegaLinter:
    """Select an independently mapped, enabled scanner and observe its YAML.

    Effective configuration must already have been resolved through ADR-053.
    The expected implementation ID comes from trusted composition, not
    the selected instance itself. Source checkout contents and ambient
    environment are not consulted. Current execution authority is separate.

    :param effective: Independently resolved deployment/project settings.
    :param instance_id: Explicit configured scanner instance ID.
    :param plugin_id: Independently selected trusted MegaLinter implementation ID.
    :returns: Selected policy, effective worker/timeout limits and observed YAML.
    :raises MegaLinterSettingsError: Invalid, disabled or unsafe scanner selection.
    """
    try:
        if type(effective) is not EffectiveConfiguration or not effective.settings["enabled"]:
            raise MegaLinterSettingsError("scanner deployment unavailable")
        matches = [item for item in effective.settings["instances"] if item["id"] == instance_id]
        if len(matches) != 1:
            raise MegaLinterSettingsError("scanner instance unavailable")
        item = matches[0]
        if (item["kind"] != "scanner" or item["plugin"] != plugin_id or item["enabled"] is not True
                or "scan" not in item["required_capabilities"]):
            raise MegaLinterSettingsError("scanner instance unavailable")
        policy = parse_megalinter_settings(item["configuration"])
        workers = _limit(item["workers"], 1, 256)
        timeout = _limit(item["timeout_seconds"], 1, 86400)
        path = observe_central_yaml(policy.config_path, effective.settings)
        return ResolvedMegaLinter(instance_id, plugin_id, policy, path, workers, timeout)
    except (ApplicationError, KeyError, TypeError, ValueError):
        raise MegaLinterSettingsError("selected scanner configuration unavailable or invalid") from None
