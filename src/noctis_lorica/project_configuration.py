"""Validate operator project settings and bootstrap mappings under ADR-052.

These pure decoded-data checks consume an already validated deployment and,
for project settings, an independently supplied registry identity. They do not
read or update registry state, allocate names, resolve precedence or authorize
operations. Names are requests for later allocation or reconciliation.
"""

import unicodedata
from typing import TYPE_CHECKING
from uuid import UUID

from noctis_lorica.errors import ConfigurationError

if TYPE_CHECKING:
    from noctis_lorica.deployment_configuration import DeploymentSettings


class ProjectConfigurationError(ConfigurationError):
    """Indicate invalid project settings or bootstrap mappings safely."""


def _object(value: object, required: set[str], optional: set[str] | None = None) -> dict:
    """Require a closed decoded object, rejecting unknown fields.

    :param value: Decoded configuration value.
    :param required: Required member names.
    :param optional: Additional permitted member names.
    :returns: Validated object, without modifying it.
    :raises ProjectConfigurationError: Invalid shape.
    """
    if not isinstance(value, dict) or not required <= value.keys() <= required | (optional or set()):
        raise ProjectConfigurationError("invalid project configuration fields")
    return value


def _document(value: object, deployment_id: str, fields: set[str]) -> dict:
    """Require the supported schema and the independently selected deployment.

    :param value: Decoded configuration document.
    :param deployment_id: Identity from the validated deployment context.
    :param fields: Required document-specific members.
    :returns: Validated top-level object.
    :raises ProjectConfigurationError: Invalid version, shape or deployment ownership.
    """
    document = _object(value, {"schema_version", "deployment_id"} | fields)
    version = document["schema_version"]
    if type(version) is not int or version != 1:
        raise ProjectConfigurationError("unsupported or invalid project configuration schema version")
    if document["deployment_id"] != deployment_id:
        raise ProjectConfigurationError("project configuration deployment mismatch")
    return document


def _uuid(value: object) -> str:
    """Require a canonical non-nil application UUID, as in ADR-045.

    :param value: Decoded or independently supplied project identity.
    :returns: Original canonical UUID string.
    :raises ProjectConfigurationError: Invalid UUID representation.
    """
    if not isinstance(value, str) or len(value) != 36:
        raise ProjectConfigurationError("invalid project UUID")
    try:
        parsed = UUID(value)
    except ValueError:
        raise ProjectConfigurationError("invalid project UUID") from None
    if str(parsed) != value or not parsed.int:
        raise ProjectConfigurationError("invalid project UUID")
    return value


def _text(value: object, label: str) -> str:
    """Require bounded opaque text without normalization or unsafe reflection.

    :param value: Native identity or requested project name.
    :param label: Fixed developer-controlled diagnostic category.
    :returns: Original text, not an authorized name or filesystem path.
    :raises ProjectConfigurationError: Invalid text.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= 1024
            or value != value.strip()
            or any(unicodedata.category(char).startswith("C") for char in value)):
        raise ProjectConfigurationError(f"invalid {label}")
    return value


def _execution_overrides(value: dict) -> None:
    """Check optional participation and execution declarations, not precedence.

    :param value: Closed override object with optional enabled and numeric fields.
    :raises ProjectConfigurationError: Invalid type or numeric limit.
    """
    if "enabled" in value and type(value["enabled"]) is not bool:
        raise ProjectConfigurationError("invalid project enable setting")
    for key, maximum in (("timeout_seconds", 86400), ("workers", 256)):
        if key in value and (type(value[key]) is not int or not 1 <= value[key] <= maximum):
            raise ProjectConfigurationError("invalid project execution limit")


def _instance_overrides(value: object, allowed: set[str]) -> None:
    """Check instance-keyed overrides against one configured plugin kind.

    :param value: Decoded map of configured instance IDs to override objects.
    :param allowed: IDs of configured instances of the expected kind.
    :raises ProjectConfigurationError: Invalid map, reference or override.
    """
    if not isinstance(value, dict) or not value.keys() <= allowed:
        raise ProjectConfigurationError("unknown or invalid project instance reference")
    for override in value.values():
        _execution_overrides(_object(override, set(), {"enabled", "timeout_seconds", "workers"}))


def validate_project_settings(
    value: object, *, deployment: "DeploymentSettings", expected_project_id: str,
) -> None:
    """Validate an editable project document against independent identity context.

    Missing overrides inherit; empty objects contain no overrides. Explicit
    participation cannot grant authorization or override deployment or instance
    denial. The registry supplies the expected UUID independently of this file.
    Deployment must already have passed ADR-046 validation. No data is mutated.

    :param value: Finite acyclic decoded project JSON document.
    :param deployment: Validated deployment settings, not inferred from this file.
    :param expected_project_id: Independently selected application project UUID.
    :raises ProjectConfigurationError: Invalid schema, ownership or references.
    """
    document = _document(value, deployment["deployment_id"], {"project_id", "overrides"})
    if _uuid(document["project_id"]) != _uuid(expected_project_id):
        raise ProjectConfigurationError("project configuration UUID mismatch")
    overrides = _object(document["overrides"], set(), {
        "enabled", "timeout_seconds", "workers", "preferred_name", "scanners", "consumers",
    })
    _execution_overrides(overrides)
    if "preferred_name" in overrides:
        _text(overrides["preferred_name"], "preferred project name")
    for field, kind in (("scanners", "scanner"), ("consumers", "consumer")):
        if field in overrides:
            allowed = {item["id"] for item in deployment["instances"] if item["kind"] == kind}
            _instance_overrides(overrides[field], allowed)


def validate_bootstrap_mappings(value: object, *, deployment: "DeploymentSettings") -> None:
    """Validate preferred-name requests keyed by forge installation and native ID.

    Equal opaque native IDs on different installations are independent. Reject
    duplicate composite keys and exact duplicate requested names in this file.
    Registry history, destination occupancy and migration remain later checks.
    Deployment must already have passed ADR-046 validation. No data is mutated.

    :param value: Finite acyclic decoded bootstrap mapping JSON document.
    :param deployment: Validated deployment settings supplying installation IDs.
    :raises ProjectConfigurationError: Invalid schema, ownership or mappings.
    """
    document = _document(value, deployment["deployment_id"], {"mappings"})
    installations = {item["forge_instance_id"] for item in deployment["instances"]
                     if item["kind"] == "forge"}
    if not isinstance(document["mappings"], list):
        raise ProjectConfigurationError("invalid bootstrap mapping array")
    identities, names = set(), set()
    for item in document["mappings"]:
        mapping = _object(item, {"forge_instance_id", "native_id", "preferred_name"})
        installation = mapping["forge_instance_id"]
        if not isinstance(installation, str) or installation not in installations:
            raise ProjectConfigurationError("unknown bootstrap forge installation")
        native = _text(mapping["native_id"], "bootstrap native repository ID")
        name = _text(mapping["preferred_name"], "preferred project name")
        identity = (installation, native)
        if identity in identities:
            raise ProjectConfigurationError("duplicate bootstrap repository mapping")
        if name in names:
            raise ProjectConfigurationError("duplicate bootstrap preferred name")
        identities.add(identity)
        names.add(name)
