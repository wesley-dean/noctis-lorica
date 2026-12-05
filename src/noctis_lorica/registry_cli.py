"""Compose registry inspection and explicit local administration.

The operator independently supplies expected storage and registry identities
and ensures stable access. No preflight probe, initialization, credential
lookup or remote observation occurs here. Lifecycle changes follow ADR-070.
Locate and config load only an explicit deployment file and use its root.
"""

import argparse
import json
import os
from dataclasses import asdict

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.lifecycle_cli import add_lifecycle_actions, execute_lifecycle
from noctis_lorica.project_registry import ProjectRecord
from noctis_lorica.registry_reader import JsonRegistryReader, RegistrySnapshot
from noctis_lorica.storage_preflight import (
    StorageIdentity, StoragePreflightError, _check_marker, _open_root,
    _root_path, storage_marker,
)

_STATES = ("active", "archived", "deleted")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


class ProjectNotFoundError(ApplicationError):
    """Indicate that no observed project matches the supplied selector."""


class AmbiguousProjectError(ApplicationError):
    """Indicate multiple matches without guessing or reflecting input."""


def add_registry_command(commands: argparse._SubParsersAction) -> None:
    """Register project commands without accessing resources.

    :param commands: Root CLI subcommand collection.
    """
    projects = commands.add_parser("projects", help="inspect or administer the project registry", allow_abbrev=False)
    actions = projects.add_subparsers(dest="projects_action", required=True)
    listing = actions.add_parser("list", help="list registered projects", allow_abbrev=False)
    listing.add_argument("--state", choices=("all", *_STATES), default="all")
    show = actions.add_parser("show", help="show a project by UUID or name", allow_abbrev=False)
    show.add_argument("selector", metavar="UUID_OR_NAME")
    for parser in (listing, show):
        parser.add_argument("--storage-root", required=True, metavar="PATH")
        parser.add_argument("--deployment-id", required=True, metavar="ID")
        parser.add_argument("--storage-id", required=True, metavar="UUID")
        parser.add_argument("--registry-id", required=True, metavar="UUID")
        parser.add_argument("--format", choices=("text", "json"), default="text")

    from noctis_lorica.registry_validation_cli import add_validation_action

    add_validation_action(actions)

    locate = actions.add_parser("locate", help="locate UUID-keyed project paths", allow_abbrev=False)
    config = actions.add_parser("config", help="show redacted effective project settings", allow_abbrev=False)
    for parser in (locate, config):
        parser.add_argument("selector", metavar="UUID_NAME_OR_SOURCE_PATH")
        parser.add_argument("--config", required=True, metavar="PATH", help="explicit deployment JSON configuration")
        parser.add_argument("--storage-id", required=True, metavar="UUID")
        parser.add_argument("--registry-id", required=True, metavar="UUID")
    locate.add_argument("--format", choices=("text", "json"), default="text")
    from noctis_lorica.configuration_cli import add_runtime_options

    add_runtime_options(config)
    add_lifecycle_actions(actions)


def _observe_storage(arguments: argparse.Namespace) -> StorageIdentity:
    """Check independent root identity without running the write preflight.

    Reuse ADR-055 lexical and descriptor checks. The reader independently
    reopens and verifies this observation before reading the registry.

    :param arguments: Explicit storage root and expected identities.
    :returns: Local read-only identity observation, not write readiness.
    :raises StoragePreflightError: Invalid or unavailable expected storage.
    """
    path = _root_path(arguments.storage_root)
    expected = storage_marker(arguments.deployment_id, arguments.storage_id)
    try:
        with _open_root(path) as descriptor:
            info = os.fstat(descriptor)
            if info.st_mode & 0o002:
                raise StoragePreflightError("unsafe registry storage root")
            _check_marker(descriptor, expected, info.st_dev)
    except (OSError, ValueError):
        raise StoragePreflightError("registry storage unavailable") from None
    return StorageIdentity(path, arguments.deployment_id, arguments.storage_id,
                           info.st_dev, info.st_ino)


def _select(snapshot: RegistrySnapshot, selector: str, *, include_path: bool = False) -> ProjectRecord:
    """Find exactly one current UUID, allocated name or optional source path.

    UUID matching is exact. Allocated names use ADR-063 ASCII case comparison.
    The union of enabled match sets must contain exactly one project; neither
    UUID-shaped names nor historical reservations are silently reinterpreted.

    :param snapshot: Complete validated observed registry.
    :param selector: Operator-supplied UUID or current allocated name.
    :param include_path: Also match exact current namespace/name when enabled.
    :returns: Unique matching record.
    :raises ProjectNotFoundError: No match.
    :raises AmbiguousProjectError: Multiple distinct matches.
    """
    key = selector.translate(_ASCII_LOWER)
    matches = [record for record in snapshot.records if record.project_id == selector
               or record.allocated_name.translate(_ASCII_LOWER) == key
               or (include_path and record.metadata.canonical_path == selector)]
    if not matches:
        raise ProjectNotFoundError("project not found")
    if len(matches) != 1:
        raise AmbiguousProjectError("project selector is ambiguous")
    return matches[0]


def _project_view(record: ProjectRecord) -> dict:
    """Project governed nonsecret registry fields without inferring availability.

    The registry records upstream archival separately but has no observation
    of current availability. The explicit unknown value is not a live result.
    Convert tuple collections to decoded JSON arrays for the disclosure guard.

    :param record: Validated project domain record.
    :returns: Fresh JSON-shaped inspection projection.
    """
    name_events = [asdict(event) for event in record.name_reconciliation_history]
    for event in name_events:
        event["bindings"] = list(event["bindings"])
    return {
        "project_id": record.project_id,
        "allocated_name": record.allocated_name,
        "lifecycle": record.lifecycle,
        "observed_availability": "unknown",
        "source": asdict(record.source),
        "metadata": asdict(record.metadata),
        "consumer_bindings": [asdict(item) for item in record.consumer_bindings],
        "historical_sources": [asdict(item) for item in record.historical_sources],
        "historical_consumers": [asdict(item) for item in record.historical_consumers],
        "historical_names": list(record.historical_names),
        "lifecycle_history": [asdict(event) for event in record.lifecycle_history],
        "source_migration_history": [asdict(event) for event in record.source_migration_history],
        "name_reconciliation_history": name_events,
        "initialization_state": record.initialization_state,
    }


def _render(rows: list[dict], *, action: str, output_format: str) -> str:
    """Render the entire guarded projection before emitting any output.

    Text uses labeled JSON-escaped field values to avoid terminal controls
    and preserve opaque spelling. This is administrative output, not a log.
    No credential provider or environment is consulted; structural disclosure
    checks cannot prove that arbitrary opaque metadata contains no secrets.

    :param rows: Explicit JSON-shaped inspection projections in UUID order.
    :param action: Parsed list or show action.
    :param output_format: Parsed text or JSON format.
    :returns: Complete output without final newline.
    :raises CredentialDisclosureError: Recognized disclosure in projection.
    """
    document = {"schema_version": 1, "projects": rows} if action == "list" else {
        "schema_version": 1, "project": rows[0],
    }
    guard_nonsecret_json(document)
    if output_format == "json":
        return json.dumps(document, indent=2, ensure_ascii=True)
    if not rows:
        return "No matching projects."
    return "\n\n".join("\n".join(f"{key}: {json.dumps(value, ensure_ascii=True)}"
                                 for key, value in row.items()) for row in rows)


def inspect_projects(arguments: argparse.Namespace) -> int:
    """Dispatch explicit project administration or complete registry inspection.

    Never substitute an empty registry on failure. Filtering occurs only
    after full validation, including archived and deleted reservations.

    :param arguments: Parsed explicit registry command arguments.
    :returns: Zero after successful complete output.
    :raises ApplicationError: Storage, registry, lookup or disclosure failure.
    """
    if arguments.projects_action == "validate":
        from noctis_lorica.registry_validation_cli import validate_registry

        return validate_registry(arguments, observe_storage=_observe_storage)
    if arguments.projects_action in ("archive", "restore", "delete"):
        return execute_lifecycle(arguments)
    if arguments.projects_action in ("locate", "config"):
        return _inspect_configured_project(arguments)
    identity = _observe_storage(arguments)
    snapshot = JsonRegistryReader(identity, registry_id=arguments.registry_id).read()
    if arguments.projects_action == "show":
        records = (_select(snapshot, arguments.selector),)
    else:
        records = tuple(record for record in snapshot.records
                        if arguments.state == "all" or record.lifecycle == arguments.state)
    print(_render([_project_view(record) for record in records],
                  action=arguments.projects_action, output_format=arguments.format))
    return 0

def _inspect_configured_project(arguments: argparse.Namespace) -> int:
    """Resolve a project against the configured root before inspection.

    Reuse the established configuration loader and redacted projection.
    Never substitute the display name for a filesystem key or a missing
    project document for inherited defaults.

    :param arguments: Parsed locate or config options and independent IDs.
    :returns: Zero after complete successful output.
    :raises ApplicationError: Invalid selection, configuration or storage.
    """
    from noctis_lorica.configuration_cli import _runtime
    from noctis_lorica.configuration_resolution import resolve_configuration
    from noctis_lorica.configuration_snapshot import inspect_configuration
    from noctis_lorica.deployment_loader import JsonDeploymentLoader
    from noctis_lorica.project_inspection import load_project_settings, locate_project_paths

    loaded = JsonDeploymentLoader().load(arguments.config)
    deployment = loaded.settings
    identity = _observe_storage(argparse.Namespace(
        storage_root=deployment["storage"]["root"], deployment_id=deployment["deployment_id"],
        storage_id=arguments.storage_id,
    ))
    snapshot = JsonRegistryReader(identity, registry_id=arguments.registry_id).read()
    record = _select(snapshot, arguments.selector, include_path=True)
    if arguments.projects_action == "locate":
        document = locate_project_paths(identity, record)
        guard_nonsecret_json(document)
        if arguments.format == "json":
            output = json.dumps(document, indent=2, ensure_ascii=True)
        else:
            lines = [f"project_id: {json.dumps(record.project_id)}"]
            for label, item in document["paths"].items():
                status = "present" if item["present"] else "absent"
                lines.append(f"{label}: {json.dumps(item['path'], ensure_ascii=True)} ({status})")
            output = "\n".join(lines)
    else:
        settings = load_project_settings(identity, record)
        effective = resolve_configuration(deployment, project=settings,
                                          expected_project_id=record.project_id,
                                          environment=os.environ, runtime=_runtime(arguments))
        output = json.dumps(inspect_configuration(effective), sort_keys=True, indent=2)
    print(output)
    return 0
