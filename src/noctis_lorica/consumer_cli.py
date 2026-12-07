"""Expose independent named-consumer execution through ADR-151's CLI boundary."""

import argparse
import json
import os
from collections.abc import Mapping
from pathlib import Path

from noctis_lorica.adapters.defectdojo_configuration import validate_defectdojo_settings
from noctis_lorica.adapters.gitea_client import validate_gitea_settings
from noctis_lorica.adapters.github_client import validate_github_settings
from noctis_lorica.adapters.megalinter_configuration import validate_megalinter_settings
from noctis_lorica.configuration_cli import _runtime, add_runtime_options
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_authority import ConsumerAuthorityPlan, ConsumerScope
from noctis_lorica.consumer_evidence import _now
from noctis_lorica.consumer_phase import ConsumerPhaseResult
from noctis_lorica.consumer_runtime import ConsumerRuntime, ConsumerRuntimeError
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.operational_cli import emit_operational_result
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.registry_cli import _observe_storage
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.replay_runtime import ReplayRuntime

_SCHEMAS = {
    "github": ("forge", validate_github_settings),
    "gitea": ("forge", validate_gitea_settings),
    "megalinter": ("scanner", validate_megalinter_settings),
    "defectdojo": ("consumer", validate_defectdojo_settings),
}
_STATUSES = ("complete", "excluded", "blocked", "failed", "indeterminate", "running", "pending")
_REASONS = (
    "confirmed_success", "expected_exclusion", "shared_integrity_or_containment",
    "plan_or_integrity_unverified", "checkpoint_missing", "original_artifact_mismatch",
    "skip_not_currently_expected", "reconciliation_required", "current_eligibility_denied",
    "independence_or_freshness_unverified", "confirmed_original_source_unavailable",
    "unsupported_retry_state", "durable_delivery_outcome", "stream_incomplete",
)


def add_consume_command(commands: argparse._SubParsersAction, *, replay: bool = False) -> None:
    """Register only explicit supported selections; do not access resources.

    :param commands: Root CLI subcommand collection.
    :param replay: Register the explicit prepared-run replay command instead.
    """
    command = "replay" if replay else "consume"
    help_text = "replay one preserved artifact through a prepared derived run" if replay else "deliver original reports to one named consumer"
    parser = commands.add_parser(command, help=help_text, allow_abbrev=False)
    parser.add_argument("--config", required=True, metavar="PATH")
    parser.add_argument("--deployment-id", required=True, metavar="ID")
    parser.add_argument("--storage-id", required=True, metavar="UUID")
    parser.add_argument("--registry-id", required=True, metavar="UUID")
    parser.add_argument("--run-id", required=True, metavar="UUID")
    parser.add_argument("--header-sha256", required=True, metavar="SHA256")
    parser.add_argument("--consumer", required=True, metavar="ID")
    parser.add_argument("--plan", required=True, metavar="PATH")
    parser.add_argument("--plan-sha256", required=True, metavar="SHA256")
    parser.add_argument("--authority", required=True, metavar="PATH")
    parser.add_argument("--authority-sha256", required=True, metavar="SHA256")
    parser.add_argument("--evidence-directory", required=True, metavar="PATH")
    parser.add_argument("--implementation", action="append", default=[], metavar="PLUGIN=SCHEMA",
                        help="explicit reference schema selection (repeatable; not a grant)")
    parser.add_argument("--project", metavar="UUID",
                        help="require the independently selected plan to cover this project only")
    parser.add_argument("--format", choices=("text", "json"), default="json")
    add_runtime_options(parser)


def _validator(plan, mappings):
    """Select known local reference validators, without preflight or operation authority.

    The independently pinned plan selects the named consumer schema. Other
    nonempty plugin settings require explicit reference schema selection.
    No plugin is executed or remote endpoint selected by this validator.
    """
    selected = plan.document()["consumer"]["plugin_id"]
    implementations = {selected: "defectdojo"}
    seen = set()
    if len(mappings) > 1000:
        raise ConfigurationError("too many integration schema selections")
    for entry in mappings:
        plugin, separator, implementation = entry.partition("=")
        _identifier(plugin)
        if (not separator or implementation not in _SCHEMAS or plugin in seen
                or (plugin == selected and implementation != "defectdojo")):
            raise ConfigurationError("invalid integration schema selection")
        seen.add(plugin)
        implementations[plugin] = implementation

    def validate(plugin, kind, settings):
        """Apply only the explicitly selected local schema and kind."""
        implementation = implementations.get(plugin)
        if implementation is None and not settings:
            return
        if implementation not in _SCHEMAS or _SCHEMAS[implementation][0] != kind:
            raise ConfigurationError("unrecognized integration schema")
        _SCHEMAS[implementation][1](settings)

    return validate


def _render(result, scope, *, output_format, replay=False):
    """Render bounded exact checkpoint references and fixed operational dispositions.

    No raw checkpoint history, native IDs, configuration, path, receipt or
    exception is presented. Render complete guarded output before printing.
    """
    if (type(result) is not ConsumerPhaseResult or result.status not in ("success", "failure")
            or type(result.stopped) is not bool):
        raise ConsumerRuntimeError("invalid consumer result")
    if result.status == "success" and (result.stopped or any(
            item.status not in ("complete", "excluded") for item in result.streams)):
        raise ConsumerRuntimeError("inconsistent consumer success")
    streams = []
    for item in result.streams:
        key, checkpoint = item.key, item.checkpoint
        if ((key.deployment_id, key.run_id, key.instance_id, key.phase, key.operation)
                != (scope.deployment_id, scope.run_id, scope.consumer_instance_id, "consume", "consume_sarif")
                or item.status not in _STATUSES or item.reason not in _REASONS
                or (checkpoint is not None and (checkpoint.key != key
                                                or checkpoint.header_sha256 != scope.header_sha256))):
            raise ConsumerRuntimeError("invalid consumer stream result")
        streams.append({"project_id": key.project_id, "scanner_instance_id": key.scanner_instance_id,
                        "analyzer_id": key.analyzer_id, "status": item.status, "reason": item.reason,
                        "checkpoint_sha256": None if checkpoint is None else checkpoint.sha256,
                        "checkpoint_state": None if checkpoint is None else checkpoint.state})
    document = {"schema_version": 1, "phase": "consume", "run_id": scope.run_id,
                "consumer_instance_id": scope.consumer_instance_id,
                "header_sha256": scope.header_sha256, "status": result.status,
                "stopped": result.stopped, "streams": streams}
    if replay:
        document["mode"] = "replay"
    guard_nonsecret_json(document)
    if output_format == "json":
        return json.dumps(document, indent=2, ensure_ascii=True)
    lines = [("Replay result: " if replay else "Consumer result: ") + result.status, "Run: " + scope.run_id,
             "Consumer: " + scope.consumer_instance_id, "Header SHA-256: " + scope.header_sha256,
             "Stopped: " + json.dumps(result.stopped)]
    lines.extend(json.dumps(row, ensure_ascii=True, sort_keys=True) for row in streams)
    return "\n".join(lines)


def execute_consume(arguments: argparse.Namespace, *, environment: Mapping[str, str] | None = None) -> int:
    """Run the explicit original consumer or prepared immutable replay.

    :param arguments: Explicit CLI selectors and nonsecret configuration overrides.
    :param environment: Explicit mapping or current process environment at the CLI boundary.
    :returns: ADR-038 zero for complete execution, one for incomplete work.
    :raises ConfigurationError: Invalid required configuration or selection.
    :raises ApplicationError: Missing or inconsistent runtime evidence.
    """
    source = os.environ if environment is None else environment
    try:
        scope = ConsumerScope(arguments.deployment_id, arguments.storage_id, arguments.registry_id,
                              arguments.run_id, arguments.header_sha256, arguments.consumer)
        _digest(arguments.plan_sha256)
        _digest(arguments.authority_sha256)
        if arguments.project is not None:
            _uuid(arguments.project)
        if not all(Path(value).is_absolute() for value in
                   (arguments.plan, arguments.authority, arguments.evidence_directory)):
            raise ConfigurationError("independent control-plane paths must be absolute")
        plan = ConsumerAuthorityPlan.load(Path(arguments.plan), expected_sha256=arguments.plan_sha256,
                                          expected_scope=scope)
        if arguments.project is not None and {p["project_id"] for p in plan.document()["projects"]} != {arguments.project}:
            raise ConfigurationError("project selection does not match independent plan")
        validate = _validator(plan, arguments.implementation)
        overrides = _runtime(arguments)
    except (ApplicationError, TypeError, ValueError, AttributeError):
        raise ConfigurationError("invalid named consumer selection") from None

    loader = JsonDeploymentLoader(validate_plugin_settings=validate)

    def current():
        """Reread explicit current settings with only governed nonsecret overrides."""
        loaded = loader.load(arguments.config)
        effective = resolve_configuration(loaded.settings, environment=source, runtime=overrides).settings
        if effective["deployment_id"] != scope.deployment_id:
            raise ConfigurationError("selected deployment differs")
        return effective

    deployment = current()
    identity = _observe_storage(argparse.Namespace(storage_root=deployment["storage"]["root"],
        deployment_id=scope.deployment_id, storage_id=scope.storage_id))
    options = dict(expected_scope=scope, expected_sha256=arguments.plan_sha256,
        identity=identity, authority_path=Path(arguments.authority),
        authority_sha256=arguments.authority_sha256, evidence_directory=Path(arguments.evidence_directory),
        current_deployment=current, environment=source, validate_plugin_settings=validate, clock=_now)
    replay = getattr(arguments, "command", None) == "replay"
    if replay:
        selected = loader.load(arguments.config)

        def current_project(record):
            """Resolve actual current project settings from the pinned configuration location."""
            loaded = loader.load(arguments.config)
            if loaded.source != selected.source:
                raise ConfigurationError("replay configuration selection differs")
            return resolve_configuration(loaded.settings, project=load_project_settings(identity, record),
                expected_project_id=record.project_id, environment=source, runtime=overrides)

        runtime = ReplayRuntime(plan, current_project=current_project,
                                base_directory=selected.base_directory, **options)
    else:
        runtime = ConsumerRuntime(plan, **options)
    result = runtime.execute()
    output = _render(result, scope, output_format=arguments.format, replay=replay)
    return emit_operational_result(OperationalStatus(result.status), output,
                                   boundary="replay" if replay else "consume")
