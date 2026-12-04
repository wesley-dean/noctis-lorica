"""Resolve validated deployment and project settings under ADR-053.

Resolution is pure and reads only an explicitly supplied environment mapping.
Numeric overrides follow precedence; authorization restrictions only narrow.
No credential values, ambient environment, registry or filesystem are consulted.
"""

import json
import re
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from noctis_lorica.errors import ConfigurationError
from noctis_lorica.project_configuration import validate_project_settings

if TYPE_CHECKING:
    from noctis_lorica.deployment_configuration import DeploymentSettings

_LIMITS = {"timeout_seconds": 86400, "workers": 256}
_ELIGIBILITY = ("include_archived", "include_forks", "include_private")
_FLAGS = ("enabled", *_ELIGIBILITY)
_FIELDS = (*_FLAGS, *_LIMITS, "allowed_consumers")
_ENVIRONMENT = {f"NOCTIS_{key.upper()}": key for key in _FIELDS}


class ConfigurationResolutionError(ConfigurationError):
    """Indicate invalid explicit overrides using fixed diagnostics."""


@dataclass(frozen=True)
class EffectiveConfiguration:
    """Carry a fresh resolved deployment and optional project context.

    Nested settings remain caller-owned mutable data, not an authorization
    token. Neither settings nor identity/name metadata appear in repr.
    Preferred name is a reconciliation request, never an assigned name.
    """

    settings: "DeploymentSettings" = field(repr=False)
    project_id: str | None = field(repr=False)
    preferred_name: str | None = field(repr=False)


def _validate_overrides(value: Mapping[str, object], consumers: set[str]) -> None:
    """Check one explicit layer against its closed nonsecret field contract.

    :param value: Explicit decoded overrides, not ambient process settings.
    :param consumers: Configured consumer IDs, including disabled instances.
    :raises ConfigurationResolutionError: Unknown field, invalid type or reference.
    """
    if not isinstance(value, Mapping) or not value.keys() <= set(_FIELDS):
        raise ConfigurationResolutionError("unknown configuration override field")
    for key in _FLAGS:
        if key in value and type(value[key]) is not bool:
            raise ConfigurationResolutionError("invalid configuration Boolean override")
    for key, maximum in _LIMITS.items():
        if key in value and (type(value[key]) is not int or not 1 <= value[key] <= maximum):
            raise ConfigurationResolutionError("invalid configuration numeric override")
    if "allowed_consumers" in value:
        items = value["allowed_consumers"]
        if (not isinstance(items, list)
                or any(not isinstance(item, str) or item not in consumers for item in items)
                or len(items) != len(set(items))):
            raise ConfigurationResolutionError("invalid configuration consumer allowlist override")


def _environment_value(key: str, value: str) -> object:
    """Decode a recognized environment value without reflecting its contents.

    :param key: Developer-controlled override key.
    :param value: Explicit environment string for this key.
    :returns: Decoded Boolean, integer or consumer list.
    :raises ConfigurationResolutionError: Invalid or excessive value.
    """
    if not isinstance(value, str) or len(value) > 65536:
        raise ConfigurationResolutionError("invalid configuration environment override")
    if key in _FLAGS and value in ("true", "false"):
        return value == "true"
    if key in _LIMITS and re.fullmatch(r"[1-9][0-9]{0,4}", value):
        return int(value)
    if key == "allowed_consumers":
        try:
            return json.loads(value)
        except (ValueError, RecursionError):
            raise ConfigurationResolutionError("invalid configuration environment allowlist") from None
    raise ConfigurationResolutionError("invalid configuration environment override")


def _environment_overrides(environment: Mapping[str, str]) -> dict:
    """Read only recognized names from the injected environment mapping.

    :param environment: Explicit caller-supplied mapping; no process lookup.
    :returns: Decoded recognized override values, excluding unrelated variables.
    :raises ConfigurationResolutionError: Invalid recognized environment value.
    """
    if not isinstance(environment, Mapping):
        raise ConfigurationResolutionError("invalid configuration environment mapping")
    return {key: _environment_value(key, environment[name])
            for name, key in _ENVIRONMENT.items() if name in environment}


def _numeric(layers: tuple[Mapping, ...]) -> dict:
    """Select the last present declaration of each execution limit.

    :param layers: Validated mappings in ascending precedence order.
    :returns: Resolved numeric limits; deployment supplies both required values.
    """
    return {key: next(layer[key] for layer in reversed(layers) if key in layer)
            for key in _LIMITS}


def _narrow_consumers(initial: list[str], layers: tuple[Mapping, ...]) -> list[str]:
    """Replace list order at each explicit layer while preserving prior denials.

    :param initial: Deployment authorization upper boundary.
    :param layers: Validated explicit override layers in precedence order.
    :returns: Fresh narrowed allowlist, in the last declared list's order.
    """
    result = list(initial)
    for layer in layers:
        if "allowed_consumers" in layer:
            allowed = set(result)
            result = [item for item in layer["allowed_consumers"] if item in allowed]
    return result


def resolve_configuration(
    deployment: "DeploymentSettings", *, project: dict | None = None,
    expected_project_id: str | None = None, environment: Mapping[str, str] | None = None,
    runtime: Mapping[str, object] | None = None,
) -> EffectiveConfiguration:
    """Resolve explicit layers without weakening deployment authorization.

    Deployment must already have passed ADR-046, including trusted plugin
    settings validation. A selected project requires its independently
    supplied UUID and document; the latter is revalidated under ADR-052.
    Numeric precedence is deployment, instance, project, project instance,
    environment, runtime. All explicit disable and deny restrictions win.
    No settings, bindings or credentials are obtained from outside inputs.

    :param deployment: Validated deployment settings, not modified since validation.
    :param project: Decoded project document, or none for deployment-only use.
    :param expected_project_id: Independently selected UUID, or none with no project.
    :param environment: Explicit environment mapping; none means no overrides.
    :param runtime: Explicit decoded runtime overrides; none means no overrides.
    :returns: Fresh effective settings and optional project metadata.
    :raises ConfigurationError: Invalid project identity, settings or overrides.
    """
    if (project is None) != (expected_project_id is None):
        raise ConfigurationResolutionError("project configuration and expected UUID required together")
    overrides = {}
    if project is not None:
        validate_project_settings(project, deployment=deployment, expected_project_id=expected_project_id)
        overrides = project["overrides"]
    consumers = {item["id"] for item in deployment["instances"] if item["kind"] == "consumer"}
    env = _environment_overrides({} if environment is None else environment)
    explicit = {} if runtime is None else runtime
    for layer in (env, explicit):
        _validate_overrides(layer, consumers)
    settings = deepcopy(deployment)
    settings["execution"] = _numeric((deployment["execution"], overrides, env, explicit))
    enabled = all(layer.get("enabled", True) for layer in (deployment, overrides, env, explicit))
    settings["enabled"] = enabled
    for key in _ELIGIBILITY:
        settings["policy"][key] = all(layer.get(key, True) for layer in (deployment["policy"], env, explicit))
    allowed = _narrow_consumers(deployment["policy"]["allowed_consumers"], (env, explicit))
    settings["policy"]["allowed_consumers"] = allowed
    for item in settings["instances"]:
        per_instance = overrides.get(item["kind"] + "s", {}).get(item["id"], {})
        item.update(_numeric((deployment["execution"], item, overrides, per_instance, env, explicit)))
        item["enabled"] = enabled and item["enabled"] and per_instance.get("enabled", True)
        if item["kind"] == "consumer":
            item["enabled"] = item["enabled"] and item["id"] in allowed
    return EffectiveConfiguration(settings, expected_project_id, overrides.get("preferred_name"))
