"""Expose the independently authorized discovery and original scan runtimes."""

import argparse
import json
import os
from collections.abc import Mapping

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_cli import _runtime, add_runtime_options
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_cli import _SCHEMAS
from noctis_lorica.consumer_evidence import _now
from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.discovery_runtime import DiscoveryRuntime
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.managed_discovery import DiscoveryResult, DiscoveryScanPlan
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.operational_cli import emit_operational_result
from noctis_lorica.outcome_aggregation import (
    AggregationResult, ExpectedWork, OperationalStatus, UnresolvedOutcome, WorkKey, aggregate_outcomes,
)
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.registry_cli import _observe_storage
from noctis_lorica.rescan_runtime import RescanRuntime, RescanRuntimeResult
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_portfolio import ProjectScanResult, ScanPortfolioResult
from noctis_lorica.scan_runtime import ProtectedScanSupervisor, ScanRuntime, ScanRuntimeResult
from noctis_lorica.storage_preflight import _root_path


class PhaseCliError(ApplicationError):
    """Indicate an unavailable or inconsistent safe phase result."""


def add_phase_commands(commands: argparse._SubParsersAction, *, resume: bool = False) -> None:
    """Register explicit independently selected phases without accessing resources.

    :param commands: CLI subcommand collection.
    :param resume: Require an existing original header for discovery as well.
    """
    phases = (
        ("discover", "discover repositories for one independently selected run"),
        ("scan", "scan the exact independently selected original inventory"),
    )
    if not resume:
        phases += (("rescan", "scan an exact historical revision in a prepared new run"),)
    for command, description in phases:
        parser = commands.add_parser(command, help=description, allow_abbrev=False)
        parser.add_argument("--config", required=True, metavar="PATH")
        parser.add_argument("--deployment-id", required=True, metavar="ID")
        parser.add_argument("--storage-id", required=True, metavar="UUID")
        parser.add_argument("--registry-id", required=True, metavar="UUID")
        parser.add_argument("--run-id", required=True, metavar="UUID")
        if command == "discover" and resume:
            parser.add_argument("--header-sha256", required=True, metavar="SHA256")
            parser.set_defaults(new_run=False)
        elif command == "discover":
            selection = parser.add_mutually_exclusive_group(required=True)
            selection.add_argument("--new-run", action="store_true",
                                   help="require explicit independently authorized new run")
            selection.add_argument("--header-sha256", metavar="SHA256",
                                   help="require exact existing original pending run")
        else:
            parser.add_argument("--header-sha256", required=True, metavar="SHA256")
            parser.add_argument("--supervision-directory", required=True, metavar="PATH",
                                help="independently protected current supervisor observations")
        parser.add_argument("--authority", required=True, metavar="PATH")
        parser.add_argument("--authority-sha256", required=True, metavar="SHA256")
        parser.add_argument("--evidence-directory", required=True, metavar="PATH")
        parser.add_argument("--implementation", action="append", default=[], metavar="PLUGIN=SCHEMA",
                            help="explicit reference schema selection (repeatable; not a grant)")
        parser.add_argument("--format", choices=("text", "json"), default="json")
        add_runtime_options(parser)


def _validator(mappings):
    """Bind only explicit known local integration schema selections.

    Empty unknown integration settings retain the existing loader contract.
    Schema selection neither executes a plugin nor grants credentials.

    :param mappings: Explicit repeatable PLUGIN=SCHEMA selections.
    :returns: Local schema validation collaborator.
    :raises ConfigurationError: Invalid or duplicate selection.
    """
    if len(mappings) > 1000:
        raise ConfigurationError("too many integration schema selections")
    implementations = {}
    for entry in mappings:
        plugin, separator, implementation = entry.partition("=")
        _identifier(plugin)
        if not separator or implementation not in _SCHEMAS or plugin in implementations:
            raise ConfigurationError("invalid integration schema selection")
        implementations[plugin] = implementation

    def validate(plugin, kind, settings):
        """Validate only the explicitly selected compatible local schema."""
        implementation = implementations.get(plugin)
        if implementation is None and not settings:
            return
        if implementation not in _SCHEMAS or _SCHEMAS[implementation][0] != kind:
            raise ConfigurationError("unrecognized integration schema")
        _SCHEMAS[implementation][1](settings)

    return validate


def _discovery_view(result, scope, store):
    """Verify exact returned discovery checkpoint references and safe disposition.

    This read does not execute or resume discovery. A newly published header
    digest comes from the actual validated original checkpoint, not a guessed
    value or a new run allocation in the console.

    :param result: Exact managed discovery result.
    :param scope: Explicit independent phase selection.
    :param store: Read-only use of the existing checkpoint store.
    :returns: Header digest and safe discovery result projection.
    """
    if type(result) is not DiscoveryResult:
        raise PhaseCliError("invalid discovery result")
    key = result.history.key
    if (key.deployment_id, key.run_id, key.phase, key.unit_id) != (
            scope.deployment_id, scope.run_id, "discovery", "inventory"):
        raise PhaseCliError("discovery result scope differs")
    _digest(result.checkpoint_sha256)
    _uuid(result.attempt_id)
    if result.inventory_sha256 is not None:
        _digest(result.inventory_sha256)
    expected = {"complete": ProcessingOutcome.COMPLETE, "partial": ProcessingOutcome.LOCAL_PARTIAL,
                "failed": ProcessingOutcome.LOCAL_FAILURE, None: ProcessingOutcome.LOCAL_FAILURE}
    if (result.disposition not in expected or not result.history.outcomes
            or result.history.outcomes[-1] is not expected[result.disposition]
            or (result.inventory_sha256 is None) != (result.disposition is None)):
        raise PhaseCliError("invalid discovery disposition")
    checkpoint = store.load(CheckpointKey(scope.deployment_id, scope.run_id, "discovery", "phase"))
    event = checkpoint.current
    evidence = event["discovery_evidence"]
    state = "success" if result.disposition == "complete" else "failed"
    if (checkpoint.schema_version != 3 or checkpoint.sha256 != result.checkpoint_sha256
            or checkpoint.state != state or event["attempt_id"] != result.attempt_id
            or evidence["inventory_sha256"] != result.inventory_sha256
            or evidence["disposition"] != result.disposition
            or scope.header_sha256 is not None and checkpoint.header_sha256 != scope.header_sha256):
        raise PhaseCliError("discovery result checkpoint differs")
    _digest(checkpoint.header_sha256)
    return checkpoint.header_sha256, {"status": "success" if state == "success" else "failure",
            "checkpoint_state": state, "disposition": result.disposition,
            "checkpoint_sha256": result.checkpoint_sha256, "attempt_id": result.attempt_id,
            "inventory_sha256": result.inventory_sha256}


def _scan_view(result, scope, store):
    """Project complete original obligations and exact last observed scan references.

    The runtime establishes original eligibility and evidence. The console
    checks scope and aggregation consistency, omits raw candidates/history,
    and never substitutes missing results with completion.

    :param result: Independently authorized scan runtime result.
    :param scope: Independently selected original scan scope.
    :param store: Exact original discovery checkpoint reader.
    :returns: Guardable JSON-compatible scan projection.
    """
    if (type(result) is not ScanRuntimeResult or type(result.plan) is not DiscoveryScanPlan
            or type(result.portfolio) is not ScanPortfolioResult
            or type(result.aggregation) is not AggregationResult
            or type(result.portfolio.aggregation) is not AggregationResult
            or type(result.portfolio.stopped) is not bool or result.plan.discovery != result.discovery):
        raise PhaseCliError("invalid scan result")
    header, discovery = _discovery_view(result.discovery, scope, store)
    scanner = result.plan.scanner_instance_id
    _identifier(scanner)
    candidates = {}
    for item in result.plan.candidates:
        project = item.document()["project_id"]
        _uuid(project)
        if project in candidates or type(item.status) is not EligibilityStatus:
            raise PhaseCliError("invalid original candidate result")
        candidates[project] = item.status
    observed = {}
    for item in result.portfolio.projects:
        if (type(item) is not ProjectScanResult or item.project_id in observed
                or candidates.get(item.project_id) is not EligibilityStatus.ALLOWED
                or type(item.outcome) is not ProcessingOutcome):
            raise PhaseCliError("invalid observed scan result")
        _uuid(item.generation_id)
        if (item.checkpoint_sha256 is None) != (item.checkpoint_key is None):
            raise PhaseCliError("incomplete scan checkpoint reference")
        if item.checkpoint_key is not None:
            if item.checkpoint_key != CheckpointKey(scope.deployment_id, scope.run_id, "scan", "scan",
                                                    project_id=item.project_id, instance_id=scanner):
                raise PhaseCliError("scan checkpoint reference differs")
            _digest(item.checkpoint_sha256)
        elif item.outcome is ProcessingOutcome.COMPLETE:
            raise PhaseCliError("scan completion lacks checkpoint")
        observed[item.project_id] = item

    aggregate = result.aggregation
    for value in (aggregate, result.portfolio.aggregation):
        if (type(value.status) is not OperationalStatus or type(value.plan_verified) is not bool
                or aggregate_outcomes(deployment_id=scope.deployment_id, run_id=scope.run_id,
                    expected=tuple(unit.expected for unit in value.units),
                    histories=tuple(unit.history for unit in value.units if unit.history is not None),
                    plan_verified=value.plan_verified) != value):
            raise PhaseCliError("invalid phase aggregation")
    units = {}
    for unit in aggregate.units:
        key = unit.expected.key
        if key.phase == "discovery" and key == result.discovery.history.key:
            if unit.history != result.discovery.history or not unit.expected.required:
                raise PhaseCliError("original discovery obligation differs")
            continue
        if key.phase != "scan" or key.unit_id not in (*candidates, "portfolio-integrity"):
            raise PhaseCliError("unexpected scan obligation")
        if key.unit_id in units:
            raise PhaseCliError("duplicate scan obligation")
        units[key.unit_id] = unit
    if set(units) != {*candidates, "portfolio-integrity"} or len(aggregate.units) != len(units) + 1:
        raise PhaseCliError("incomplete scan obligations")
    portfolio_units = {unit.expected.key.unit_id: unit for unit in result.portfolio.aggregation.units}
    if (set(portfolio_units) != {*result.plan.required_projects, "portfolio-integrity"}
            or len(portfolio_units) != len(result.portfolio.aggregation.units)
            or any(units[key] != unit for key, unit in portfolio_units.items())
            or aggregate.plan_verified != result.portfolio.aggregation.plan_verified
            or not units["portfolio-integrity"].expected.required):
        raise PhaseCliError("combined scan portfolio evidence differs")
    projects = []
    for project, eligibility in candidates.items():
        unit, item = units[project], observed.get(project)
        if unit.expected.required != (eligibility is not EligibilityStatus.EXCLUDED):
            raise PhaseCliError("scan obligation requirement differs")
        current = None if unit.history is None else unit.history.outcomes[-1]
        if current is not None and type(current) not in (ProcessingOutcome, UnresolvedOutcome):
            raise PhaseCliError("invalid scan outcome")
        if item is not None and current is not item.outcome:
            raise PhaseCliError("scan observed outcome differs")
        if current is ProcessingOutcome.COMPLETE and item is None:
            raise PhaseCliError("scan success lacks original reference")
        projects.append({"project_id": project, "eligibility": str(eligibility),
            "required": unit.expected.required, "failed": unit.failed,
            "outcome": None if current is None else str(current),
            "generation_id": None if item is None else item.generation_id,
            "checkpoint_sha256": None if item is None else item.checkpoint_sha256})
    if result.portfolio.stopped and aggregate.status is OperationalStatus.SUCCESS:
        raise PhaseCliError("stopped scan cannot be successful")
    return {"schema_version": 1, "phase": "scan", "run_id": scope.run_id,
            "header_sha256": header, "scanner_instance_id": scanner,
            "status": str(aggregate.status), "portfolio_status": str(result.portfolio.aggregation.status),
            "plan_verified": aggregate.plan_verified, "stopped": result.portfolio.stopped,
            "discovery": discovery, "projects": projects}


def _rescan_view(result, scope, header):
    """Validate one new scan obligation and separate original provenance.

    Only fixed identities, digests and outcome fields are rendered. The
    runtime verifies actual original and destination evidence. No historical
    discovery outcome substitutes for successful new work.

    :param result: Independently authorized cross-run rescan result.
    :param scope: Exact selected new scan run scope.
    :param header: Independently pinned, validated prepared header.
    :returns: Closed nonsecret rescan result projection.
    """
    document = header.document()
    if (type(result) is not RescanRuntimeResult or type(result.portfolio) is not ScanPortfolioResult
            or type(result.aggregation) is not AggregationResult
            or type(result.portfolio.stopped) is not bool or document["schema_version"] != 2
            or (header.deployment_id, header.storage_id, header.run_id, header.sha256)
            != (scope.deployment_id, scope.storage_id, scope.run_id, scope.header_sha256)):
        raise PhaseCliError("invalid rescan result")
    intent, pin = document["derived"], document["inventory"]
    if intent["mode"] != "rescan" or intent["registry_id"] != scope.registry_id:
        raise PhaseCliError("rescan scope differs")
    original = result.original
    inventory = original.inventory
    project, scanner = intent["project_id"], intent["target_instance_id"]
    source_key = CheckpointKey(scope.deployment_id, intent["source_run_id"], "scan", "scan",
                               project_id=project, instance_id=intent["scanner_instance_id"])
    source, = (cp for cp in original.checkpoints if cp.key == source_key)
    if (original.header.run_id != intent["source_run_id"]
            or original.header.sha256 != intent["source_header_sha256"]
            or inventory is None or inventory.run_id != pin["run_id"]
            or inventory.sha256 != pin["sha256"] or inventory.attempt_id != intent["inventory_attempt_id"]
            or inventory.document()["header_sha256"] != intent["inventory_header_sha256"]
            or source.sha256 != intent["source_checkpoint_sha256"]
            or source.current["generation"]["generation_id"] != intent["generation_id"]
            or source.current["generation"]["manifest_sha256"] != intent["manifest_sha256"]):
        raise PhaseCliError("rescan historical references differ")
    aggregate = result.aggregation
    expected = (ExpectedWork(WorkKey(scope.deployment_id, scope.run_id, "scan", project),
                             WorkScope.PROJECT, True),
                ExpectedWork(WorkKey(scope.deployment_id, scope.run_id, "scan", "portfolio-integrity"),
                             WorkScope.DEPLOYMENT, True))
    if (tuple(unit.expected for unit in aggregate.units) != expected
            or aggregate_outcomes(deployment_id=scope.deployment_id, run_id=scope.run_id,
                expected=expected, histories=tuple(unit.history for unit in aggregate.units
                                                   if unit.history is not None),
                plan_verified=aggregate.plan_verified) != aggregate
            or result.portfolio.stopped and aggregate.status is OperationalStatus.SUCCESS):
        raise PhaseCliError("invalid rescan aggregation")
    unit = aggregate.units[0]
    current = None if unit.history is None else unit.history.outcomes[-1]
    items = result.portfolio.projects
    item = None
    if items:
        item, = items
        if (type(item) is not ProjectScanResult or item.project_id != project
                or type(item.outcome) is not ProcessingOutcome or item.outcome is not current
                or item.generation_id == intent["generation_id"]
                or (item.checkpoint_key is None) != (item.checkpoint_sha256 is None)):
            raise PhaseCliError("invalid rescan project result")
        _uuid(item.generation_id)
        if item.checkpoint_key is not None:
            if item.checkpoint_key != CheckpointKey(scope.deployment_id, scope.run_id, "scan", "scan",
                                                    project_id=project, instance_id=scanner):
                raise PhaseCliError("rescan checkpoint scope differs")
            _digest(item.checkpoint_sha256)
    if current is ProcessingOutcome.COMPLETE and (item is None or item.checkpoint_sha256 is None):
        raise PhaseCliError("rescan success lacks new checkpoint")
    return {"schema_version": 1, "phase": "scan", "mode": "rescan", "run_id": scope.run_id,
            "header_sha256": header.sha256, "scanner_instance_id": scanner,
            "status": str(aggregate.status), "portfolio_status": str(aggregate.status),
            "plan_verified": aggregate.plan_verified, "stopped": result.portfolio.stopped,
            "original": {key: intent[key] for key in ("source_run_id", "source_header_sha256",
                         "source_checkpoint_sha256", "scanner_instance_id", "generation_id",
                         "manifest_sha256", "inventory_header_sha256", "inventory_attempt_id")}
                        | {"inventory_run_id": pin["run_id"], "inventory_sha256": pin["sha256"]},
            "projects": [{"project_id": project, "required": True, "failed": unit.failed,
                          "outcome": None if current is None else str(current),
                          "generation_id": None if item is None else item.generation_id,
                          "checkpoint_sha256": None if item is None else item.checkpoint_sha256}]}


def _render(document, output_format):
    """Render guarded safe fields before writing anything to standard output.

    :param document: Closed nonsecret result projection.
    :param output_format: Explicit JSON or text selection.
    :returns: Complete rendered output without the final newline.
    """
    guard_nonsecret_json(document)
    if output_format == "json":
        return json.dumps(document, indent=2, ensure_ascii=True)
    lines = []
    for key, value in document.items():
        if key == "projects":
            lines.extend("project: " + json.dumps(row, ensure_ascii=True, sort_keys=True) for row in value)
        else:
            lines.append(key + ": " + json.dumps(value, ensure_ascii=True, sort_keys=True))
    return "\n".join(lines)


def execute_phase(arguments: argparse.Namespace, *, environment: Mapping[str, str] | None = None) -> int:
    """Wire exactly one independently authorized phase to the existing runtime.

    :param arguments: Explicit CLI selectors and existing nonsecret overrides.
    :param environment: Explicit keyed mapping or process environment at the CLI boundary.
    :returns: ADR-038 zero for complete required work, one for incomplete work.
    :raises ConfigurationError: Invalid explicit required configuration or selection.
    :raises ApplicationError: Unavailable runtime or inconsistent result.
    """
    source = os.environ if environment is None else environment
    try:
        command = arguments.command
        if command not in ("discover", "scan", "rescan"):
            raise ConfigurationError("unsupported independent phase")
        scope = PhaseScope(arguments.deployment_id, arguments.storage_id, arguments.registry_id,
                           arguments.run_id, "discovery" if command == "discover" else "scan",
                           arguments.header_sha256)
        if command == "discover" and arguments.new_run != (scope.header_sha256 is None):
            raise ConfigurationError("explicit discovery run selection required")
        _digest(arguments.authority_sha256)
        authority = _root_path(arguments.authority)
        evidence = _root_path(arguments.evidence_directory)
        supervision = _root_path(arguments.supervision_directory) if command in ("scan", "rescan") else None
        validate = _validator(arguments.implementation)
        overrides = _runtime(arguments)
    except (ApplicationError, TypeError, ValueError, AttributeError):
        raise ConfigurationError("invalid independent phase selection") from None

    loader = JsonDeploymentLoader(validate_plugin_settings=validate)
    selected = loader.load(arguments.config)

    def loaded():
        """Reread the same explicit original configuration location."""
        current = loader.load(arguments.config)
        if current.source != selected.source or current.settings["deployment_id"] != scope.deployment_id:
            raise ConfigurationError("current configuration selection differs")
        return current

    def current():
        """Resolve actual current deployment with governed explicit overrides."""
        return resolve_configuration(loaded().settings, environment=source, runtime=overrides).settings

    deployment = current()
    identity = _observe_storage(argparse.Namespace(storage_root=deployment["storage"]["root"],
        deployment_id=scope.deployment_id, storage_id=scope.storage_id))

    def current_project(record):
        """Resolve actual UUID settings from raw deployment and all current layers."""
        project = load_project_settings(identity, record)
        return resolve_configuration(loaded().settings, project=project, expected_project_id=record.project_id,
                                     environment=source, runtime=overrides)

    options = dict(scope=scope, authority_path=authority, authority_sha256=arguments.authority_sha256,
                   evidence_directory=evidence, identity=identity, current_deployment=current,
                   current_project=current_project, validate_plugin_settings=validate,
                   environment=source, clock=_now)
    store = CheckpointStore(identity, validate_plugin_settings=validate)
    if command == "discover":
        result = DiscoveryRuntime(base_directory=selected.base_directory, **options).execute()
        header, view = _discovery_view(result, scope, store)
        document = dict(schema_version=1, phase="discovery", run_id=scope.run_id, header_sha256=header, **view)
    elif command == "rescan":
        runtime = RescanRuntime(base_directory=selected.base_directory,
                                supervision=ProtectedScanSupervisor(supervision), **options)
        result = runtime.execute()
        header = RunStore(identity, validate_plugin_settings=validate).load(
            scope.run_id, expected_sha256=scope.header_sha256)
        document = _rescan_view(result, scope, header)
    else:
        result = ScanRuntime(supervision=ProtectedScanSupervisor(supervision), **options).execute()
        document = _scan_view(result, scope, store)
    return emit_operational_result(OperationalStatus(document["status"]),
                                   _render(document, arguments.format),
                                   boundary="rescan" if command == "rescan" else "phase")
