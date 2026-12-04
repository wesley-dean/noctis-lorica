"""Load explicit operator JSON configuration under ADR-051.

The Linux filesystem adapter bounds reads, rejects ambiguous JSON, resolves
only governed core paths, and delegates decoded validation to ADR-046.
It neither discovers plugins nor checks referenced paths on disk.  The
operator must select a trusted configuration file and containing directory.
"""

import json
import math
import os
import stat
from collections.abc import Callable
from pathlib import Path
from typing import cast

from noctis_lorica.deployment_configuration import (
    DeploymentConfiguration, DeploymentSettings,
)
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.errors import ConfigurationError

MAX_CONFIGURATION_BYTES = 1048576
MAX_CONFIGURATION_DEPTH = 64
MAX_INTEGER_DIGITS = 640


class DeploymentLoadError(ConfigurationError):
    """Report configuration loading failures with fixed, safe diagnostics."""


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    """Reject duplicate JSON member names before they disappear into a mapping.

    :param pairs: Decoded object member names and values.
    :returns: Object preserving declaration order.
    :raises DeploymentLoadError: Duplicate member name at any depth.
    """
    result = {}
    for key, value in pairs:
        if key in result:
            raise DeploymentLoadError("duplicate configuration JSON member")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    """Reject nonstandard JSON numeric constants without reflecting input.

    :param _value: Decoder-supplied nonstandard numeric token.
    :raises DeploymentLoadError: Always; the token is not valid JSON.
    """
    raise DeploymentLoadError("nonfinite configuration JSON number")


def _finite_float(value: str) -> float:
    """Reject floating-point overflow even for syntactically valid JSON numbers.

    :param value: JSON numeric token with fractional or exponential syntax.
    :returns: Finite decoded number.
    :raises DeploymentLoadError: Number cannot be represented as finite.
    """
    number = float(value)
    if not math.isfinite(number):
        raise DeploymentLoadError("nonfinite configuration JSON number")
    return number


def _bounded_integer(value: str) -> int:
    """Bound integer decoding independently of interpreter integer limits.

    :param value: JSON integer token.
    :returns: Decoded integer.
    :raises DeploymentLoadError: Too many decimal digits.
    """
    if len(value.lstrip("-")) > MAX_INTEGER_DIGITS:
        raise DeploymentLoadError("configuration JSON integer exceeds limit")
    return int(value)


def _check_tree(value: object) -> None:
    """Reject excessive container nesting and unpaired Unicode surrogates.

    Walk the bounded decoded tree iteratively before schema validation or
    collaborator invocation.  A root object or array has depth one.

    :param value: Decoded JSON value.
    :raises DeploymentLoadError: Depth limit or invalid Unicode scalar value.
    """
    pending = [(value, 0)]
    while pending:
        node, depth = pending.pop()
        if isinstance(node, (dict, list)):
            if depth >= MAX_CONFIGURATION_DEPTH:
                raise DeploymentLoadError("configuration JSON nesting exceeds limit")
            children = (*node.keys(), *node.values()) if isinstance(node, dict) else node
            pending.extend((child, depth + 1) for child in children)
        elif isinstance(node, str) and any(0xD800 <= ord(char) <= 0xDFFF for char in node):
            raise DeploymentLoadError("invalid configuration JSON Unicode")


def _decode(document: bytes) -> object:
    """Decode one strict UTF-8 JSON document and enforce raw-input constraints.

    :param document: Bounded complete file bytes.
    :returns: Finite acyclic JSON data.
    :raises DeploymentLoadError: Invalid encoding, syntax or bounded representation.
    """
    try:
        text = document.decode("utf-8")
    except UnicodeError:
        raise DeploymentLoadError("configuration must use UTF-8 JSON") from None
    try:
        value = json.loads(text, object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant, parse_float=_finite_float,
                           parse_int=_bounded_integer)
    except json.JSONDecodeError as error:
        raise DeploymentLoadError(
            f"invalid configuration JSON at line {error.lineno}, column {error.colno}"
        ) from None
    except (ValueError, RecursionError):
        raise DeploymentLoadError("invalid or excessively nested configuration JSON") from None
    _check_tree(value)
    return value


def _core_path(value: object, base: Path) -> object:
    """Anchor a clean relative core path without interpreting unsafe syntax.

    Absolute paths and malformed values pass through to the existing schema.
    Relative paths use its component grammar; no expansion or normalization
    may hide empty, dot or parent components.

    :param value: Decoded core path declaration.
    :param base: Absolute resolved containing directory.
    :returns: Anchored path, or original value for schema rejection.
    """
    if not isinstance(value, str) or not value or value.startswith("/"):
        return value
    if (value != value.strip() or "\\" in value
            or any(part in ("", ".", "..") for part in value.split("/"))):
        raise DeploymentLoadError("invalid relative configuration path")
    return str(base / value)


def _anchor_core_paths(value: object, base: Path) -> None:
    """Anchor only version-one storage and discovery fields before validation.

    Unknown fields, unsupported versions and malformed shapes remain for the
    decoded validator.  Integration-specific settings are not rewritten.

    :param value: Fresh decoded JSON document owned by this adapter.
    :param base: Absolute configuration containing directory.
    :raises DeploymentLoadError: Invalid relative core path syntax.
    """
    if (not isinstance(value, dict) or type(value.get("schema_version")) is not int
            or value["schema_version"] != 1):
        return
    storage = value.get("storage")
    if isinstance(storage, dict):
        for key in ("root", "workspace_root"):
            if key in storage:
                storage[key] = _core_path(storage[key], base)
    plugins = value.get("plugins")
    if isinstance(plugins, dict):
        for key in ("search_paths", "excluded_roots"):
            if isinstance(plugins.get(key), list):
                plugins[key] = [_core_path(item, base) for item in plugins[key]]


def _read_file(location: str | Path, *, protected: bool = False) -> tuple[Path, bytes]:
    """Read one explicitly selected regular file with a bounded allocation.

    Resolve the selected path once, then open the resolved final component
    without following a replacement symlink.  Nonblocking open prevents FIFO
    waits; descriptor metadata, not a preliminary path stat, selects regular
    files.  Trusted ancestors are an operator precondition, not a sandbox.

    :param location: Explicit file name, absolute or relative to caller CWD.
    :param protected: Require owner or root ownership and no group/other write.
    :returns: Resolved file path and complete bounded file bytes.
    :raises DeploymentLoadError: Missing, unreadable, nonregular or oversized file.
    """
    if not isinstance(location, (str, Path)) or not str(location):
        raise DeploymentLoadError("explicit configuration file location required")
    try:
        source = Path(location).resolve(strict=True)
        descriptor = os.open(source, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                raise DeploymentLoadError("configuration must be a regular file")
            if protected and (info.st_uid not in (0, os.geteuid()) or info.st_mode & 0o022):
                raise DeploymentLoadError("unprotected authority configuration")
            if info.st_size > MAX_CONFIGURATION_BYTES:
                raise DeploymentLoadError("configuration file exceeds byte limit")
            data = bytearray()
            while len(data) <= MAX_CONFIGURATION_BYTES:
                chunk = os.read(descriptor, min(65536, MAX_CONFIGURATION_BYTES + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
            document = bytes(data)
        finally:
            os.close(descriptor)
    except FileNotFoundError:
        raise DeploymentLoadError("configuration file not found") from None
    except (OSError, RuntimeError, ValueError):
        raise DeploymentLoadError("cannot read configuration file") from None
    if len(document) > MAX_CONFIGURATION_BYTES:
        raise DeploymentLoadError("configuration file exceeds byte limit")
    return source, document


class JsonDeploymentLoader:
    """Implement the configuration loading port for trusted operator JSON files."""

    def __init__(self, *, validate_plugin_settings: Callable[[str, str, dict], None] | None = None):
        """Retain the explicitly trusted integration-settings collaborator.

        :param validate_plugin_settings: Independent schema/endpoint validator;
            required by ADR-046 for nonempty integration-specific settings.
        """
        self._validate_plugin_settings = validate_plugin_settings

    def load(self, location: str | Path) -> DeploymentConfiguration:
        """Read, decode, anchor core paths and validate the selected file.

        No credential resolution, environment substitution, plugin discovery,
        executable settings, or filesystem mutation occurs at this boundary.
        All schema failures retain their existing fixed diagnostic categories.

        :param location: Explicit operator-selected file location.
        :returns: Validated typed configuration envelope with a fresh JSON tree.
        :raises ConfigurationError: Required configuration is missing or invalid.
        """
        source, document = _read_file(location)
        value = _decode(document)
        _anchor_core_paths(value, source.parent)
        validate_deployment(value, validate_plugin_settings=self._validate_plugin_settings)
        return DeploymentConfiguration(source, cast(DeploymentSettings, value))
