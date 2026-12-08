"""Compose exact checkout and one independently authorized reference scan.

ADR-120 joins current eligibility, worker-owned workspace, original run
plugin and scanner identity, and the governed process invocation boundary.
No consumer, durable checkpoint, publication, or automatic workspace
cleanup occurs here. Retain attempts for trusted preservation and require
independent former-writer quiescence before inspecting or removing output.
"""

import json
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import resolve_megalinter_settings
from noctis_lorica.adapters.megalinter_identity import (
    DockerImageInspector, ScannerIdentity, verify_scanner_identity,
)
from noctis_lorica.adapters.megalinter_scanner import prepare_scan
from noctis_lorica.checkout import checkout_workspace
from noctis_lorica.checkout_selection import CheckoutAccess
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.credentials import CredentialGrant, CredentialProvider, OperationContext
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.observation_protocol import parse_observation_request, parse_observation_response
from noctis_lorica.plugin_identity import RunPluginIdentity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.project_eligibility import (
    EligibilityDecision, EligibilityStatus, ProjectWork, run_guarded_work,
)
from noctis_lorica.project_registry import ProjectRecord
from noctis_lorica.registry_mutation import RegistryWriter
from noctis_lorica.scan_workers import AttemptWorkspace, ScanJob, invoke_reference_scan
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.storage_preflight import _root_path


class ExactScanError(ApplicationError):
    """Indicate an invalid attempt or a failed pre-invocation prerequisite."""


@dataclass(frozen=True, slots=True, repr=False)
class ScanAttempt:
    """Retain process-boundary evidence and the exact caller-owned workspace.

    A response is a validated declared outcome, not a publication or
    proof of quiescence. The private failure is retained only for trusted
    normalization/preservation; never serialize the object wholesale.
    Denied/excluded work has no request or response. No return establishes
    daemon inactivity or eligibility for delivery.
    """

    job: ScanJob
    workspace: AttemptWorkspace
    eligibility: EligibilityDecision
    request: bytes | None = field(default=None, repr=False)
    response: bytes | None = field(default=None, repr=False)
    failure: ApplicationError | None = field(default=None, repr=False)


def _encode(value: dict) -> bytes:
    """Encode using the same deterministic JSON serialization as the runner.

    :param value: Validated finite nonsecret protocol document.
    :returns: Complete protocol bytes.
    """
    return json.dumps(value, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def scan_exact_revision(
    writer: RegistryWriter, job: ScanJob, workspace: AttemptWorkspace,
    checkout_work: ProjectWork, scan_work: ProjectWork, source: ConsolidatedSource,
    access: CheckoutAccess, *, scanner_identity: ScannerIdentity,
    current_effective: Callable[[ProjectRecord], EffectiveConfiguration],
    current_observation: Callable[[ProjectRecord], tuple[OperationContext, SourceObservation]],
    authorize_checkout: Callable[..., CredentialGrant | None],
    authorize_scan: Callable[..., bool],
    validate_plugin_settings: Callable[[str, str, dict], None],
    registry: PluginRegistry, run_identity: RunPluginIdentity, provider: CredentialProvider,
    runtime: Mapping[str, str], expected_analyzers: tuple[str, ...],
    working_directory: Path, checkout_environment: Mapping[str, str],
    scanner_environment: Mapping[str, str],
    authorize_launch: Callable[..., bool] | None = None,
    offline_handoff: dict | None = None,
) -> ScanAttempt:
    """Attempt one exact revision using fresh checkout and scanner eligibility.

    The trusted caller owns the original run/job/identity selection,
    current source evidence, scope, protected root ancestry, daemon
    authority and resource isolation. Current effective settings are
    independently loaded under each guard, and the original resolved
    scanner policy must still agree. The scan authorizer receives the
    record, planned work, current forge context/observation, exact
    scanner context, job and a detached full request. Collaborators
    under registry coordination must be bounded and local.

    Checkout uses the worker's reserved source directly, not a copied
    or shared checkout. The checkout grant is scoped to that operation.
    After current scanner eligibility and normal lock release, recheck
    the original pinned image and central YAML against the explicit
    local daemon, validate the launch layout, then invoke once without
    any forge credential reference/provider/grant. No unchanged-SHA
    shortcut, retry, alternate instance or tag re-resolution exists.

    The worker/orchestrator independently verifies writer quiescence
    after every attempt (including failures) before preservation and
    owns cleanup. Prelaunch failures propagate; actual scanner invocation
    application failures retain the original request for the trusted
    diagnostic preservation boundary. Unexpected exceptions propagate.

    :param writer: Current coordinated project registry.
    :param job: Original admitted exact generation and scanner policy.
    :param workspace: Fresh exclusive worker-owned source/output siblings.
    :param checkout_work: Exact planned checkout authorization scope.
    :param scan_work: Exact planned scanner authorization scope.
    :param source: Admitted consolidated source with immutable revision.
    :param access: Independently selected exact forge access reference.
    :param scanner_identity: Original independently resolved image and YAML identity.
    :param current_effective: Trusted current project settings loader.
    :param current_observation: Independently current source evidence loader.
    :param authorize_checkout: Current exact checkout grant collaborator.
    :param authorize_scan: Current full scan request authorizer.
    :param validate_plugin_settings: Trusted integration schema validator.
    :param registry: Trusted runtime plugin registry.
    :param run_identity: Original captured or verified resumed plugin identity.
    :param provider: Current scoped checkout credential provider.
    :param runtime: Explicit local Docker executable/socket/configuration paths.
    :param expected_analyzers: Independently selected ordered analyzer inventory.
    :param working_directory: Trusted control-plane working directory.
    :param checkout_environment: Explicit checkout child environment.
    :param scanner_environment: Separate explicit scanner child environment.
    :param authorize_launch: Optional final full-request current authority after daemon inspection.
    :param offline_handoff: Exact independently selected actual attempt handoff for prepared policy.
    :returns: Denied/excluded scan or attempted process evidence; not publication.
    :raises ApplicationError: Invalid scope, checkout or prelaunch failure.
    :raises Exception: Unexpected execution or coordination failure.
    """
    if (type(job) is not ScanJob or type(workspace) is not AttemptWorkspace
            or type(scanner_identity) is not ScannerIdentity or scanner_identity.selected != job.selected
            or type(run_identity) is not RunPluginIdentity or type(source) is not ConsolidatedSource
            or type(checkout_work) is not ProjectWork or type(scan_work) is not ProjectWork
            or type(access) is not CheckoutAccess or type(expected_analyzers) is not tuple
            or not expected_analyzers):
        raise ExactScanError("invalid exact scan attempt")
    if (job.selected.settings.prepared_intelligence is None) != (offline_handoff is None):
        raise ExactScanError("prepared scanner handoff differs from selected profile")
    generation = job.generation
    if (run_identity.deployment_id != generation.deployment_id or run_identity.run_id != generation.run_id
            or checkout_work.operation != "checkout" or scan_work.operation != "scan"
            or scan_work.instance_id != generation.scanner_instance_id
            or checkout_work.request_id == scan_work.request_id
            or any((work.deployment_id, work.project_id, work.source) !=
                   (generation.deployment_id, generation.project_id, source.source)
                   for work in (checkout_work, scan_work))
            or workspace.directory.parent != workspace.root):
        raise ExactScanError("exact scan scope mismatch")
    row = validate_repository_observation(source.observation(), namespace=source.metadata.namespace)
    if row["source_state"] != "resolved":
        raise ExactScanError("exact source revision unavailable")
    if set(runtime) != {"executable", "socket", "config_directory"}:
        raise ExactScanError("invalid explicit scanner runtime")
    runtime_paths = {key: str(_root_path(value)) for key, value in runtime.items()}
    for path in (workspace.directory, workspace.source, workspace.output):
        private_directory(path)
    if (set(workspace.directory.iterdir()) != {workspace.source, workspace.output}
            or any(workspace.source.iterdir()) or any(workspace.output.iterdir())):
        raise ExactScanError("scan workspace not fresh")
    state = {}

    def settings(record: ProjectRecord) -> ForgeConfiguration:
        """Load and validate a fresh exact project snapshot for each guard."""
        effective = current_effective(record)
        if (type(effective) is not EffectiveConfiguration or effective.project_id != generation.project_id
                or effective.settings["deployment_id"] != generation.deployment_id
                or _root_path(effective.settings["storage"]["workspace_root"]) != workspace.root):
            raise ExactScanError("current scan configuration scope mismatch")
        state["effective"] = effective
        return ForgeConfiguration(effective.settings, validate_plugin_settings=validate_plugin_settings)

    context = OperationContext(generation.deployment_id, generation.scanner_instance_id,
                               "scanner", "scan", scan_work.request_id,
                               project_id=generation.project_id, generation_id=generation.generation_id)

    def permitted(record, planned, observed_context, observed) -> bool:
        """Bind the exact current scanner selection, provenance and request."""
        if (observed != SourceObservation(source.source, source.metadata, source.clone_url,
                                          source.default_branch, source.fork, source.private)
                or observed_context not in (*source.access, access.context)):
            return False
        effective = state["effective"]
        if resolve_megalinter_settings(effective, instance_id=job.selected.instance_id,
                                       plugin_id=job.selected.plugin_id) != job.selected:
            return False
        instance = next(item for item in effective.settings["instances"]
                        if item["id"] == job.selected.instance_id)
        selected = registry.select(context.instance_id, kind="scanner",
                                   required_capabilities=tuple(instance["required_capabilities"]))
        if (selected.binding.plugin_id != job.selected.plugin_id
                or selected.registration.manifest.plugin_id != job.selected.plugin_id):
            return False
        run_identity.verify(selected, deployment_id=generation.deployment_id)
        request = {
            "contract_version": selected.registration.manifest.contract_version,
            "request_id": context.request_id, "instance_id": context.instance_id,
            "operation": "scan",
            "configuration": {
                "policy": deepcopy(instance["configuration"]),
                "repository_digest": scanner_identity.repository_digest,
                "local_image_id": scanner_identity.local_image_id,
                "declared_version": scanner_identity.declared_version,
                "runtime": runtime_paths.copy(),
                "storage_root": effective.settings["storage"]["root"],
                "workspace_root": str(workspace.root),
                "excluded_roots": list(effective.settings["plugins"]["excluded_roots"]),
                "timeout_seconds": job.selected.timeout_seconds,
            },
            "parameters": {
                "project_id": generation.project_id, "generation_id": generation.generation_id,
                "revision": row["revision"], "source_workspace": str(workspace.source),
                "output_root": str(workspace.output),
                "configuration_digest": scanner_identity.configuration_sha256,
                "expected_analyzers": list(expected_analyzers),
            },
        }
        # Preserve the complete compact original policy and independently
        # selected actual attempt handoff in the exact authorized wire bytes.
        if offline_handoff is not None:
            request["configuration"]["offline_handoff"] = deepcopy(offline_handoff)
        raw = _encode(request)
        parse_observation_request(raw)
        guard_nonsecret_json(request)
        if authorize_scan(record, planned, observed_context, observed, context, job,
                          deepcopy(request)) is not True:
            return False
        state.update(request=request, raw=raw)
        return True

    def execute(record, planned) -> tuple[bytes | None, ApplicationError | None]:
        """Recheck pinned runtime and invoke exactly once after guard release."""
        inspector = DockerImageInspector(*(Path(runtime_paths[key])
                                           for key in ("executable", "socket", "config_directory")))
        verify_scanner_identity(scanner_identity, state["effective"], inspect=inspector)
        prepare_scan(state["request"])
        if authorize_launch is not None and authorize_launch(
                record, planned, context, job, deepcopy(state["request"])) is not True:
            raise ExactScanError("scanner launch authority withdrawn")
        try:
            response = invoke_reference_scan(
                registry, context, state["request"], job=job, workspace=workspace,
                run_identity=run_identity, working_directory=working_directory,
                nonsecret=scanner_environment)
            raw = _encode(response)
            parse_observation_response(raw, request=state["raw"])
            return raw, None
        except ApplicationError as failure:
            return None, failure

    with checkout_workspace(
        writer, checkout_work, source, access, current_configuration=settings,
        current_observation=current_observation, authorize=authorize_checkout,
        registry=registry, run_identity=run_identity, provider=provider,
        scratch_root=workspace.root, working_directory=working_directory,
        nonsecret=checkout_environment, reserved_source=workspace.source,
    ) as checked:
        if checked != workspace.source:
            raise ExactScanError("checkout returned different source workspace")
        decision, result = run_guarded_work(
            writer, scan_work, current_configuration=settings,
            current_observation=current_observation, authorize=permitted, execute=execute)
    if decision.status is not EligibilityStatus.ALLOWED:
        return ScanAttempt(job, workspace, decision)
    response, failure = result
    return ScanAttempt(job, workspace, decision, state["raw"], response, failure)
