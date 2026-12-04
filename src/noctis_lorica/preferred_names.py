"""Resolve explicit name requests without allocating or changing registry state.

ADR-062 separates first registration from later UUID-specific reconciliation.
Exact local reservation checks are not destination occupancy or authorization.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from noctis_lorica.project_configuration import (
    ProjectConfigurationError, validate_bootstrap_mappings, validate_project_settings,
)
from noctis_lorica.project_registry import (
    ProjectRecord, SourceBinding, validate_registry_records,
)

if TYPE_CHECKING:
    from noctis_lorica.deployment_configuration import DeploymentSettings


class PreferredNameError(ProjectConfigurationError):
    """Indicate conflicting or inapplicable explicit naming configuration."""


@dataclass(frozen=True, slots=True, repr=False)
class NameResolution:
    """Describe an inert name request or retention of an existing assignment.

    Bootstrap drift requires a UUID-specific declaration before reconciliation.
    No outcome represents authorization, allocation or remote adoption.
    """

    action: Literal["automatic", "preferred", "retain", "reconcile", "bootstrap_drift"]
    project_id: str | None
    allocated_name: str | None
    requested_name: str | None


def resolve_preferred_name(
    source: SourceBinding, *, deployment: "DeploymentSettings",
    records: tuple[ProjectRecord, ...], bootstrap: dict | None = None,
    project: dict | None = None,
) -> NameResolution:
    """Resolve the applicable declaration against a complete registry snapshot.

    Before registration only the exact installation/native-ID mapping applies.
    After registration the allocated name persists; a UUID override takes
    precedence. A differing bootstrap-only declaration signals drift, not
    an instruction to rename. Reject historical source reuse and exact name
    conflicts including tombstones and another unregistered bootstrap claim.
    The caller must supply validated deployment settings and a complete stable
    observed snapshot; this function neither coordinates nor authorizes work.

    :param source: Independently selected current or proposed source binding.
    :param deployment: Validated ADR-046 deployment settings.
    :param records: Complete immutable registry record tuple, including tombstones.
    :param bootstrap: Decoded ADR-052 mapping document, or None if absent.
    :param project: Decoded settings for the selected existing UUID, or None.
    :returns: Inert resolution with current assignment and any requested name.
    :raises ProjectConfigurationError: Invalid or conflicting declarations.
    :raises RegistryValidationError: Invalid registry snapshot.
    """
    if type(source) is not SourceBinding:
        raise PreferredNameError("invalid naming source identity")
    validate_registry_records(records, deployment_id=deployment["deployment_id"])
    mappings = {}
    if bootstrap is not None:
        validate_bootstrap_mappings(bootstrap, deployment=deployment)
        mappings = {SourceBinding(item["forge_instance_id"], item["native_id"]): item["preferred_name"]
                    for item in bootstrap["mappings"]}
    if any(source in record.historical_sources for record in records):
        raise PreferredNameError("source has a historical reservation")
    current = next((record for record in records if record.source == source), None)
    requested = mappings.get(source)
    if current is None:
        if project is not None:
            raise PreferredNameError("project settings require a registered identity")
        if not any(item["kind"] == "forge" and item["forge_instance_id"] == source.forge_instance_id
                   for item in deployment["instances"]):
            raise PreferredNameError("unknown naming source installation")
        if requested is None:
            return NameResolution("automatic", None, None, None)
        action = "preferred"
    else:
        if project is not None:
            validate_project_settings(project, deployment=deployment, expected_project_id=current.project_id)
            override = project["overrides"].get("preferred_name")
        else:
            override = None
        if override is not None:
            requested, action = override, "reconcile"
        else:
            action = "bootstrap_drift"
        if requested is None or requested == current.allocated_name:
            return NameResolution("retain", current.project_id, current.allocated_name, requested)
    if any(requested == record.allocated_name or requested in record.historical_names
           for record in records):
        raise PreferredNameError("explicit name conflicts with a registry reservation")
    reserved_sources = {binding for record in records for binding in (record.source, *record.historical_sources)}
    if any(binding != source and binding not in reserved_sources and name == requested
           for binding, name in mappings.items()):
        raise PreferredNameError("explicit name conflicts with another bootstrap request")
    return NameResolution(action, current.project_id if current else None,
                          current.allocated_name if current else None, requested)
