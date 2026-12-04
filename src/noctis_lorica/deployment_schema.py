"""Validate decoded deployment configuration under ADR-046.

This boundary validates the core shape and local reference invariants.  It
never loads files, resolves precedence, discovers plugins, or resolves secrets.
Nonempty integration settings require an explicitly trusted schema collaborator;
no generic data validator can establish that arbitrary strings contain no secrets.
"""

import re
import unicodedata
from collections.abc import Callable
from copy import deepcopy

from noctis_lorica.errors import ConfigurationError

_IDENTIFIER = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_FORBIDDEN = frozenset({"credential", "credentials", "credential_id", "token",
                       "access_token", "refresh_token", "password", "secret",
                       "api_key", "private_key", "authorization", "client_secret"})


class DeploymentSchemaError(ConfigurationError):
    """Indicate invalid decoded deployment settings using fixed diagnostics."""


class DeploymentCompatibilityError(DeploymentSchemaError):
    """Indicate an unsupported positive integer deployment schema version."""


def _object(value: object, required: set[str], optional: set[str] | None = None) -> dict:
    """Require a closed object with exactly the permitted field names.

    :param value: Decoded configuration value.
    :param required: Required members.
    :param optional: Optional members, or none.
    :returns: Validated object.
    :raises DeploymentSchemaError: Invalid shape.
    """
    if not isinstance(value, dict) or not required <= value.keys() <= required | (optional or set()):
        raise DeploymentSchemaError("invalid deployment object fields")
    return value


def _text(value: object, limit: int = 1024) -> str:
    """Require bounded nonempty text without controls or edge whitespace.

    :param value: Decoded string.
    :param limit: Maximum character count.
    :returns: Original validated text.
    :raises DeploymentSchemaError: Invalid text.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise DeploymentSchemaError("invalid deployment text")
    return value


def _identifier(value: object) -> str:
    """Validate an instance, capability, deployment or credential reference ID.

    :param value: Decoded identifier.
    :returns: Original identifier, not a resolved credential or authorization.
    :raises DeploymentSchemaError: Invalid identifier syntax.
    """
    token = _text(value, 128)
    if re.fullmatch(_IDENTIFIER, token) is None:
        raise DeploymentSchemaError("invalid deployment identifier or credential reference")
    return token


def _integer(value: object, maximum: int) -> None:
    """Require a positive JSON integer within an explicit bound.

    :param value: Decoded numeric value.
    :param maximum: Inclusive upper bound.
    :raises DeploymentSchemaError: Wrong type or out of range.
    """
    if type(value) is not int or not 1 <= value <= maximum:
        raise DeploymentSchemaError("invalid deployment numeric limit")


def _path(value: object) -> str:
    """Validate an absolute non-root POSIX path lexically, without I/O.

    :param value: Decoded path.
    :returns: Original path.
    :raises DeploymentSchemaError: Invalid path syntax.
    """
    path = _text(value, 4096)
    if (not path.startswith("/") or "\\" in path
            or any(part in ("", ".", "..") for part in path[1:].split("/"))):
        raise DeploymentSchemaError("invalid deployment path")
    return path


def _unique(value: object, check: Callable, *, nonempty: bool = False) -> list:
    """Validate an array of unique scalar values without changing its order.

    :param value: Decoded array.
    :param check: Scalar validation function returning the original string.
    :param nonempty: Whether at least one item is required.
    :returns: Validated strings in declaration order.
    :raises DeploymentSchemaError: Invalid array or duplicate item.
    """
    if not isinstance(value, list) or (nonempty and not value):
        raise DeploymentSchemaError("invalid deployment array")
    items = [check(item) for item in value]
    if len(set(items)) != len(items):
        raise DeploymentSchemaError("duplicate deployment array item")
    return items


def _namespace(value: object) -> str:
    """Require an exact namespace, not a wildcard authorization expression.

    :param value: Decoded namespace.
    :returns: Original slash-separated namespace.
    :raises DeploymentSchemaError: Invalid or wildcard namespace.
    """
    name = _text(value)
    if any(c in name for c in "\\*?[]") or any(
        part in ("", ".", "..") or len(part) > 255 for part in name.split("/")
    ):
        raise DeploymentSchemaError("invalid authorized namespace")
    return name


def _repository_pattern(value: object) -> str:
    """Validate the narrow ADR-072 whole-path repository glob syntax.

    Star and question mark are the only wildcard operators. Reject
    unsupported bracket and escape syntax rather than silently interpreting
    a malformed exclusion as a literal. The pattern is not a filesystem path.

    :param value: Decoded repository pattern.
    :returns: Original pattern, without case folding or normalization.
    :raises DeploymentSchemaError: Invalid or unsupported pattern syntax.
    """
    pattern = _text(value)
    if (any(c in pattern for c in "\\[]")
            or any(part in ("", ".", "..") for part in pattern.split("/"))):
        raise DeploymentSchemaError("invalid repository authorization pattern")
    return pattern


def _overlap(first: str, second: str) -> bool:
    """Check lexical containment in either direction, including equality.

    :param first: Validated absolute path.
    :param second: Validated absolute path.
    :returns: Whether either path contains the other lexically.
    """
    return first == second or first.startswith(second + "/") or second.startswith(first + "/")


def _plugin_settings(value: object) -> dict:
    """Reject conventional secret fields before independent plugin validation.

    The check is defense in depth, not secret detection.  In particular, a
    token placed in a plausible nonsecret field can evade lexical inspection.

    :param value: Decoded integration-specific object.
    :returns: Validated object shape, not yet approved by a plugin schema.
    :raises DeploymentSchemaError: Nonobject or prohibited nested field.
    """
    if not isinstance(value, dict):
        raise DeploymentSchemaError("invalid plugin configuration object")
    pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            for key, item in node.items():
                if not isinstance(key, str) or key.lower().replace("-", "_") in _FORBIDDEN:
                    raise DeploymentSchemaError("prohibited plugin credential field")
                pending.append(item)
        elif isinstance(node, list):
            pending.extend(node)
    return value


def validate_deployment(
    value: object, *, validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
) -> None:
    """Validate decoded deployment shape and local invariants without loading it.

    Accept only JSON-decoded data.  Nonempty plugin settings must pass a trusted
    collaborator selected by implementation and kind.  It must enforce that
    integration's closed nonsecret schema and endpoint policy.  This function
    does not establish filesystem trust, authorization, or usable credentials.
    No setting is mutated; the collaborator receives a separate copy.

    :param value: Decoded deployment document.
    :param validate_plugin_settings: Trusted nonsecret schema validator; raises
        on invalid settings.  Required for nonempty integration payloads.
    :raises DeploymentSchemaError: Invalid settings or unvalidated payload.
    :raises DeploymentCompatibilityError: Unsupported schema version.
    """
    if not isinstance(value, dict):
        raise DeploymentSchemaError("invalid deployment document")
    version = value.get("schema_version")
    if type(version) is not int or version < 1:
        raise DeploymentSchemaError("invalid deployment schema version")
    if version != 1:
        raise DeploymentCompatibilityError("unsupported deployment schema version")
    root = _object(value, {"schema_version", "deployment_id", "enabled", "storage",
                           "plugins", "execution", "policy", "instances"})
    _identifier(root["deployment_id"])
    if type(root["enabled"]) is not bool:
        raise DeploymentSchemaError("invalid deployment enable policy")
    storage = _object(root["storage"], {"root", "workspace_root", "retention_days"})
    persistent, workspace = _path(storage["root"]), _path(storage["workspace_root"])
    if _overlap(persistent, workspace):
        raise DeploymentSchemaError("overlapping deployment storage and workspace")
    _integer(storage["retention_days"], 36500)
    plugins = _object(root["plugins"], {"search_paths", "excluded_roots"})
    roots = _unique(plugins["search_paths"], _path, nonempty=True)
    excluded = _unique(plugins["excluded_roots"], _path)
    for index, path in enumerate(roots):
        if any(_overlap(path, other) for other in roots[:index] + excluded + [persistent, workspace]):
            raise DeploymentSchemaError("overlapping plugin search and excluded paths")
    execution = _object(root["execution"], {"timeout_seconds", "workers"})
    _integer(execution["timeout_seconds"], 86400)
    _integer(execution["workers"], 256)
    policy = _object(root["policy"], {"include_archived", "include_forks", "include_private",
                                    "allowed_consumers"})
    if any(type(policy[key]) is not bool for key in ("include_archived", "include_forks", "include_private")):
        raise DeploymentSchemaError("invalid deployment discovery policy")
    consumers = _unique(policy["allowed_consumers"], _identifier)
    if not isinstance(root["instances"], list):
        raise DeploymentSchemaError("invalid deployment instances")
    seen, installations, consumer_ids = set(), set(), set()
    pending_settings = []
    for item in root["instances"]:
        if not isinstance(item, dict) or item.get("kind") not in ("forge", "scanner", "consumer"):
            raise DeploymentSchemaError("invalid configured plugin kind")
        kind = item["kind"]
        required = {"id", "plugin", "kind", "enabled", "required_capabilities", "configuration"}
        if kind == "forge":
            required |= {"forge_instance_id", "accounts"}
        elif kind == "consumer":
            required.add("credential_id")
        instance = _object(item, required, {"timeout_seconds", "workers"})
        instance_id, plugin_id = _identifier(instance["id"]), _identifier(instance["plugin"])
        if instance_id in seen:
            raise DeploymentSchemaError("duplicate configured instance ID")
        seen.add(instance_id)
        if type(instance["enabled"]) is not bool:
            raise DeploymentSchemaError("invalid configured instance enable policy")
        _unique(instance["required_capabilities"], _identifier)
        for key, bound in (("timeout_seconds", 86400), ("workers", 256)):
            if key in instance:
                _integer(instance[key], bound)
        settings = _plugin_settings(instance["configuration"])
        pending_settings.append((plugin_id, kind, settings))
        if kind == "forge":
            installation = _identifier(instance["forge_instance_id"])
            if installation in installations:
                raise DeploymentSchemaError("duplicate forge installation ID")
            installations.add(installation)
            accounts = instance["accounts"]
            if not isinstance(accounts, list) or not accounts:
                raise DeploymentSchemaError("invalid configured forge accounts")
            account_ids = set()
            for account in accounts:
                account = _object(account, {"id", "credential_id", "namespaces", "include", "exclude"})
                account_id = _identifier(account["id"])
                if account_id in account_ids:
                    raise DeploymentSchemaError("duplicate forge account ID")
                account_ids.add(account_id)
                _identifier(account["credential_id"])
                _unique(account["namespaces"], _namespace, nonempty=True)
                _unique(account["include"], _repository_pattern)
                _unique(account["exclude"], _repository_pattern)
        elif kind == "consumer":
            _identifier(instance["credential_id"])
            consumer_ids.add(instance_id)
    if not set(consumers) <= consumer_ids:
        raise DeploymentSchemaError("unknown approved consumer instance")
    for plugin_id, kind, settings in pending_settings:
        if validate_plugin_settings is None:
            if settings:
                raise DeploymentSchemaError("plugin configuration validation required")
        else:
            try:
                validate_plugin_settings(plugin_id, kind, deepcopy(settings))
            except Exception:
                raise DeploymentSchemaError("invalid plugin configuration settings") from None
