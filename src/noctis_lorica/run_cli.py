"""Expose complete new-run and explicit single-phase original resume selection."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from datetime import timedelta

from noctis_lorica.configuration_cli import _runtime, add_runtime_options
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_cli import add_consume_command
from noctis_lorica.consumer_evidence import _interval, _now
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.phase_cli import _validator, add_phase_commands
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.registry_cli import _observe_storage
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.run_orchestration import (
    ConsumerSelection, PhaseSelection, RunOrchestrator, RunResult,
)
from noctis_lorica.run_summary import RunSummary
from noctis_lorica.scan_runtime import ProtectedScanSupervisor
from noctis_lorica.storage_preflight import _root_path

MAX_PRESENTATION_BYTES = 64 * 1024 * 1024


class RunCliError(ApplicationError):
    """Indicate unavailable complete-run control or invalid safe result."""


def add_run_commands(commands: argparse._SubParsersAction) -> None:
    """Register complete new execution and explicit original phase selection.

    :param commands: Root CLI subcommand collection.
    """
    parser = commands.add_parser("run", help="execute one independently selected new run",
                                 allow_abbrev=False)
    for name, metavar in (
        ("config", "PATH"), ("deployment-id", "ID"), ("storage-id", "UUID"),
        ("registry-id", "UUID"), ("run-id", "UUID"), ("scanner", "ID"),
        ("consumer", "ID"), ("authority", "PATH"), ("authority-sha256", "SHA256"),
        ("evidence-directory", "PATH"), ("control-directory", "PATH"),
        ("controller-id", "ID"), ("supervision-directory", "PATH"),
    ):
        parser.add_argument("--" + name, required=True, metavar=metavar)
    parser.add_argument("--implementation", action="append", default=[], metavar="PLUGIN=SCHEMA")
    parser.add_argument("--format", choices=("text", "json"), default="json")
    add_runtime_options(parser)
    resume = commands.add_parser("resume", help="select one exact original processing phase",
                                 allow_abbrev=False)
    phases = resume.add_subparsers(dest="resume_phase", required=True)
    add_phase_commands(phases, resume=True)
    add_consume_command(phases)


def _overlap(left, right):
    """Reject control metadata within or containing a runtime root."""
    return left.is_relative_to(right) or right.is_relative_to(left)


def _object(value, fields):
    """Require a closed exact control record."""
    if type(value) is not dict or set(value) != set(fields):
        raise RunCliError("invalid independent run control record")
    return value


class ProtectedRunControl:
    """Observe current independently issued exact handoff and read-control records.

    The operator independently authenticates the controller, selects its
    protected directory and excludes application producer access. The
    records describe actual externally enforced controls; reading them
    does not establish fencing or issuer identity. No polling occurs.
    """

    def __init__(self, directory, *, scope, scanner, consumer, controller, discovery_digest,
                 runtime_roots, clock=_now):
        """Select canonical protected independent control metadata."""
        self._reader = ProtectedScanSupervisor(directory)
        if any(_overlap(self._reader.directory, root) for root in runtime_roots):
            raise ConfigurationError("run control directory overlaps runtime roots")
        _identifier(controller)
        self._scope = scope
        self._base = {"scope": asdict(scope), "scanner": scanner, "consumer": consumer,
                      "controller_id": controller, "discovery_authority_sha256": discovery_digest}
        self._clock = clock
        self._selected = {}

    def _read(self, claim, detail):
        """Observe exact current query and independently issued selection."""
        query = dict(self._base, claim=claim, detail=detail)
        record = self._reader(query)
        guard_nonsecret_json(record)
        _object(record, ("schema_version", "query", "record_id", "observed_at", "expires_at",
                         "established", "selection"))
        if (type(record["schema_version"]) is not int or record["schema_version"] != 1
                or _canonical(record["query"]) != _canonical(query)
                or record["established"] is not True):
            raise RunCliError("independent run control differs")
        _identifier(record["record_id"])
        start, end = _interval(record["observed_at"], record["expires_at"], self._clock())
        if end - start > timedelta(minutes=5):
            raise RunCliError("run control observation too long")
        return record["selection"]

    def _affirm(self, claim, detail):
        """Return true only for a current exact non-selection observation."""
        try:
            return self._read(claim, detail) is None
        except Exception:
            return False

    def protected(self):
        """Observe current independently enforced integrity and writer protection."""
        return self._affirm("protection", None)

    def _header(self, header):
        """Reject another run, storage or deployment before any read claim."""
        if ((header.deployment_id, header.storage_id, header.run_id)
                != (self._scope.deployment_id, self._scope.storage_id, self._scope.run_id)):
            raise RunCliError("original run scope differs")
        return header.sha256

    def authorize_run(self, header):
        """Observe an exact original header read claim."""
        try:
            return self._affirm("read_run", {"header_sha256": self._header(header)})
        except Exception:
            return False

    def authorize_inventory(self, header, attempt):
        """Observe an exact original inventory attempt read claim."""
        try:
            _uuid(attempt)
            return self._affirm("read_inventory", {"header_sha256": self._header(header),
                                                   "attempt_id": attempt})
        except Exception:
            return False

    def authorize_generation(self, header, generation):
        """Observe exact original generation read authority."""
        try:
            if generation.run_id != header.run_id or generation.deployment_id != header.deployment_id:
                return False
            return self._affirm("read_generation", {"header_sha256": self._header(header),
                                                    "generation": asdict(generation)})
        except Exception:
            return False

    def _evidence(self, evidence):
        """Project exact original references, without source metadata or paths."""
        if evidence is None:
            return None
        return {"header_sha256": self._header(evidence.header),
                "inventory_sha256": None if evidence.inventory is None else evidence.inventory.sha256,
                "checkpoints": sorted(row.sha256 for row in evidence.checkpoints),
                "manifests": sorted(row.sha256 for row in evidence.manifests)}

    def _detail(self, phase, evidence, offers):
        """Bind a handoff to the complete original reference set and exact offer digest."""
        return {"phase": phase, "evidence": self._evidence(evidence),
                "offers_sha256": _hash(_canonical([asdict(item) for item in offers]))}

    def handoff(self, phase, evidence, offers):
        """Check admission and pin selected downstream authority across repeated checks."""
        try:
            detail = self._detail(phase, evidence, offers)
            value = self._read("handoff", detail)
            if phase in ("discovery", "summary"):
                return value is None
            if phase not in ("scan", "consume") or type(value) is not dict:
                return False
            key = _hash(_canonical(detail))
            return self._selected.setdefault(key, _canonical(value)) == _canonical(value)
        except Exception:
            return False

    @staticmethod
    def _phase(value):
        """Parse an exact independently issued authority selection."""
        _object(value, ("authority_path", "authority_sha256", "evidence_directory"))
        _digest(value["authority_sha256"])
        return PhaseSelection(_root_path(value["authority_path"]), value["authority_sha256"],
                              _root_path(value["evidence_directory"]))

    def _selection(self, phase, evidence, offers):
        """Return only a still-current selection already admitted at the handoff."""
        detail = self._detail(phase, evidence, offers)
        value = self._read("handoff", detail)
        if self._selected.get(_hash(_canonical(detail))) != _canonical(value):
            raise RunCliError("independent downstream selection changed")
        return value

    def select_scan(self, scope, evidence):
        """Return independently selected exact scan authority."""
        if scope.header_sha256 != self._header(evidence.header):
            raise RunCliError("scan handoff header differs")
        return self._phase(self._selection("scan", evidence, ()))

    def select_consumer(self, scope, offers, evidence):
        """Return separately selected named-consumer plan and authority."""
        if scope.header_sha256 != self._header(evidence.header):
            raise RunCliError("consumer handoff header differs")
        value = _object(self._selection("consume", evidence, offers),
                        ("plan_path", "plan_sha256", "authority"))
        _digest(value["plan_sha256"])
        return ConsumerSelection(_root_path(value["plan_path"]), value["plan_sha256"],
                                 self._phase(value["authority"]))

    def verify_plan(self, evidence, expectations):
        """Observe independently established complete exact historical obligations."""
        return self._affirm("coverage", {"evidence": self._evidence(evidence),
                     "expected_sha256": _hash(_canonical([asdict(item) for item in expectations]))})


def _render(result, scope, output_format):
    """Render fixed guarded results without raw phase objects or paths."""
    if (type(result) is not RunResult or result.run_id != scope.run_id
            or type(result.status) is not OperationalStatus or type(result.stopped) is not bool
            or any(state not in ("not_started", "success", "failure") for state in
                   (result.discovery_status, result.scan_status, result.consumer_status))):
        raise RunCliError("invalid complete run result")
    if result.header_sha256 is not None:
        _digest(result.header_sha256)
    if result.summary is not None and type(result.summary) is not RunSummary:
        raise RunCliError("invalid complete run summary")
    summary = None if result.summary is None else result.summary.document()
    if summary is not None and (summary["run_id"], summary["header_sha256"]) != (
            scope.run_id, result.header_sha256):
        raise RunCliError("complete run summary scope differs")
    if result.status is OperationalStatus.SUCCESS and (result.stopped or summary is None
            or summary["status"] != "success" or any(state != "success" for state in
                (result.discovery_status, result.scan_status, result.consumer_status))):
        raise RunCliError("inconsistent complete run success")
    document = {"schema_version": 1, "run_id": result.run_id,
                "header_sha256": result.header_sha256, "status": str(result.status),
                "discovery_status": result.discovery_status, "scan_status": result.scan_status,
                "consumer_status": result.consumer_status, "stopped": result.stopped, "summary": summary}
    guard_nonsecret_json(document)
    if output_format == "json":
        output = json.dumps(document, indent=2, ensure_ascii=True)
    else:
        output = "\n".join(key + ": " + json.dumps(value, ensure_ascii=True, sort_keys=True)
                           for key, value in document.items())
    if len(output.encode("ascii")) > MAX_PRESENTATION_BYTES:
        raise RunCliError("complete run presentation limit exceeded")
    return output


def execute_run(arguments: argparse.Namespace) -> int:
    """Wire the actual complete new-run application boundary and independent controls.

    :param arguments: Explicit CLI scope and trusted independent selections.
    :returns: Zero for complete required work, one for incomplete execution.
    :raises ConfigurationError: Invalid required configuration or selection.
    :raises ApplicationError: Unavailable or inconsistent result.
    """
    try:
        scope = PhaseScope(arguments.deployment_id, arguments.storage_id, arguments.registry_id,
                           arguments.run_id, "discovery", None)
        _identifier(arguments.scanner)
        _identifier(arguments.consumer)
        _identifier(arguments.controller_id)
        _digest(arguments.authority_sha256)
        discovery = PhaseSelection(_root_path(arguments.authority), arguments.authority_sha256,
                                   _root_path(arguments.evidence_directory))
        control_path = _root_path(arguments.control_directory)
        supervision_path = _root_path(arguments.supervision_directory)
        validate = _validator(arguments.implementation)
        overrides = _runtime(arguments)
    except Exception:
        raise ConfigurationError("invalid complete run selection") from None
    loader = JsonDeploymentLoader(validate_plugin_settings=validate)
    selected = loader.load(arguments.config)

    def loaded():
        """Read the same actual deployment source throughout the invocation."""
        value = loader.load(arguments.config)
        if value.source != selected.source or value.settings["deployment_id"] != scope.deployment_id:
            raise ConfigurationError("current deployment selection differs")
        return value

    def current():
        """Resolve current nonsecret deployment layers."""
        return resolve_configuration(loaded().settings, environment=os.environ, runtime=overrides).settings

    deployment = current()
    identity = _observe_storage(argparse.Namespace(storage_root=deployment["storage"]["root"],
        deployment_id=scope.deployment_id, storage_id=scope.storage_id))
    roots = (identity.root, _root_path(deployment["storage"]["workspace_root"]))
    try:
        if any(_overlap(supervision_path, root) for root in roots):
            raise ConfigurationError("scan supervision overlaps runtime roots")
        control = ProtectedRunControl(control_path, scope=scope, scanner=arguments.scanner,
            consumer=arguments.consumer, controller=arguments.controller_id,
            discovery_digest=arguments.authority_sha256, runtime_roots=roots, clock=_now)
        supervision = ProtectedScanSupervisor(supervision_path)
    except Exception:
        raise ConfigurationError("invalid independent run control selection") from None

    def current_project(record):
        """Resolve actual UUID settings with the original raw deployment layers."""
        project = load_project_settings(identity, record)
        return resolve_configuration(loaded().settings, project=project, expected_project_id=record.project_id,
                                     environment=os.environ, runtime=overrides)

    runtime = RunOrchestrator(scope=scope, discovery=discovery, scanner_instance_id=arguments.scanner,
        consumer_instance_id=arguments.consumer, identity=identity, current_deployment=current,
        current_project=current_project, base_directory=selected.base_directory,
        validate_plugin_settings=validate, environment=os.environ, supervision=supervision,
        select_scan=control.select_scan, select_consumer=control.select_consumer,
        authorize_run=control.authorize_run, authorize_inventory=control.authorize_inventory,
        authorize_generation=control.authorize_generation, integrity_verified=control.protected,
        quiescent=control.protected, authorize_handoff=control.handoff, verify_plan=control.verify_plan,
        clock=_now)
    result = runtime.execute()
    print(_render(result, scope, arguments.format))
    if result.status is not OperationalStatus.SUCCESS:
        print("noctis: complete run incomplete; inspect result and durable state", file=sys.stderr)
        return 1
    return 0
