"""Bound local scanner admission and isolate each attempt under ADR-099.

The trusted caller owns eligibility, exact revision checkout, durable
attempt identity, authorization, and independent daemon quiescence.
This module does not establish a distributed scheduler or a sandbox.
"""

import os
from collections.abc import Callable, Iterable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import (
    ResolvedMegaLinter, parse_megalinter_settings,
)
from noctis_lorica.adapters.megalinter_scanner import CLEANUP_SECONDS
from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.plugin_protocol import MAX_TIMEOUT_SECONDS
from noctis_lorica.plugin_runner import InvocationTimeout, invoke_plugin
from noctis_lorica.record_publication import _directory_identity
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.storage_preflight import _DIRECTORY_FLAGS, _open_root, _root_path

MAX_WORKERS = 256
SUPERVISOR_RESERVE_SECONDS = CLEANUP_SECONDS + 15


class ScanWorkerError(ApplicationError):
    """Indicate rejected worker policy or unsafe continuation."""


@dataclass(frozen=True, slots=True, repr=False)
class ScanJob:
    """Bind one independently selected scan generation to effective policy."""

    generation: GenerationIdentity
    selected: ResolvedMegaLinter

    def __post_init__(self) -> None:
        """Reject mismatched or invalid effective scanner selection."""
        if (type(self.generation) is not GenerationIdentity
                or type(self.selected) is not ResolvedMegaLinter
                or self.generation.scanner_instance_id != self.selected.instance_id
                or type(self.selected.workers) is not int
                or not 1 <= self.selected.workers <= MAX_WORKERS
                or type(self.selected.timeout_seconds) is not int
                or not 1 <= self.selected.timeout_seconds <= MAX_TIMEOUT_SECONDS - SUPERVISOR_RESERVE_SECONDS):
            raise ScanWorkerError("invalid scan job or insufficient supervisor budget")

    @property
    def supervisor_timeout(self) -> int:
        """Return the bounded plugin timeout including the cleanup allowance."""
        return self.selected.timeout_seconds + SUPERVISOR_RESERVE_SECONDS


@dataclass(frozen=True, slots=True, repr=False)
class AttemptWorkspace:
    """Identify fresh private sibling source and output directories."""

    root: Path
    directory: Path

    @property
    def source(self) -> Path:
        """Return the reserved empty source directory."""
        return self.directory / "source"

    @property
    def output(self) -> Path:
        """Return the reserved empty scanner output directory."""
        return self.directory / "output"


@dataclass(frozen=True, slots=True, repr=False)
class WorkerOutcome:
    """Report local execution disposition without classifying scanner coverage.

    A returned response is not necessarily a successful observation.
    The workspace and opaque response remain sensitive caller-owned data.
    """

    job: ScanJob
    workspace: AttemptWorkspace | None
    status: str
    quiescent: bool
    response: object = field(default=None, repr=False)


def allocate_workspace(root: Path) -> AttemptWorkspace:
    """Reserve a fresh private attempt and empty siblings under protected ancestry.

    The caller independently selects the existing workspace root and owns
    its stable ancestry. Never clean or reuse partial allocation; it may
    need reviewed reconciliation. No persistent report storage is created.

    :param root: Independently selected canonical existing workspace root.
    :returns: Fresh private attempt workspace.
    :raises ScanWorkerError: Unsafe or failed allocation.
    """
    try:
        root = _root_path(root)
        with _open_root(root) as parent:
            info = os.fstat(parent)
            original = _directory_identity(parent, info.st_dev)
            name = "scan-" + uuid4().hex
            os.mkdir(name, 0o700, dir_fd=parent)
            directory = os.open(name, _DIRECTORY_FLAGS, dir_fd=parent)
            try:
                os.fchmod(directory, 0o700)
                allocated = _directory_identity(directory, info.st_dev)
                for child in ("source", "output"):
                    os.mkdir(child, 0o700, dir_fd=directory)
                    descriptor = os.open(child, _DIRECTORY_FLAGS, dir_fd=directory)
                    try:
                        _directory_identity(descriptor, info.st_dev)
                        os.fchmod(descriptor, 0o700)
                    finally:
                        os.close(descriptor)
                with _open_root(root) as reopened:
                    if _directory_identity(reopened, info.st_dev) != original:
                        raise ScanWorkerError("workspace root changed")
                    current = os.open(name, _DIRECTORY_FLAGS, dir_fd=reopened)
                    try:
                        if _directory_identity(current, info.st_dev) != allocated:
                            raise ScanWorkerError("attempt workspace changed")
                    finally:
                        os.close(current)
            finally:
                os.close(directory)
        attempt = AttemptWorkspace(root, root / name)
        for path in (attempt.directory, attempt.source, attempt.output):
            private_directory(path)
        return attempt
    except (ApplicationError, OSError, ValueError, TypeError, RuntimeError):
        raise ScanWorkerError("attempt workspace allocation unavailable or incomplete") from None


def invoke_reference_scan(registry, context: OperationContext, request: dict, *,
                          job: ScanJob, workspace: AttemptWorkspace, run_identity,
                          working_directory: Path, nonsecret: Mapping[str, str]) -> dict:
    """Invoke the selected reference scanner with exact job policy and bounded supervision.

    The caller independently authorizes the full request, verifies checkout
    and run identity, and supplies trusted runtime paths. This adapter
    deliberately passes no credential reference, grant or provider.
    The plugin runner owns process timeout and cleanup; daemon quiescence
    must be independently established after every attempt.

    :param registry: Trusted validated plugin registry.
    :param context: Current authorized scanner operation context.
    :param request: Independently derived reference launch envelope.
    :param job: Admitted job and resolved scanner policy.
    :param workspace: Exclusively allocated private workspace.
    :param run_identity: Independently captured original plugin identity.
    :param working_directory: Trusted control-plane execution directory.
    :param nonsecret: Explicit allowed nonsecret child environment.
    :returns: Correlated plugin response, not proof of coverage or quiescence.
    :raises ApplicationError: Invalid or unsuccessful invocation boundary.
    """
    try:
        generation = job.generation
        config, params = request["configuration"], request["parameters"]
        if (type(context) is not OperationContext or context.kind != "scanner" or context.operation != "scan"
                or context.deployment_id != generation.deployment_id
                or context.instance_id != generation.scanner_instance_id
                or context.project_id != generation.project_id or context.generation_id != generation.generation_id
                or run_identity.run_id != generation.run_id
                or parse_megalinter_settings(config["policy"]) != job.selected.settings
                or config["timeout_seconds"] != job.selected.timeout_seconds
                or type(config["timeout_seconds"]) is not int
                or config["workspace_root"] != str(workspace.root)
                or params["source_workspace"] != str(workspace.source)
                or params["output_root"] != str(workspace.output)):
            raise ScanWorkerError("scanner invocation differs from admitted job")
        for path in (workspace.directory, workspace.source, workspace.output):
            private_directory(path)
        if (not isinstance(working_directory, Path)
                or working_directory.resolve(strict=True) != working_directory
                or working_directory.is_relative_to(workspace.root)):
            raise ScanWorkerError("invalid scanner control-plane directory")
    except (ApplicationError, OSError, TypeError, ValueError, KeyError, AttributeError, RuntimeError):
        raise ScanWorkerError("scanner invocation differs from admitted job") from None
    return invoke_plugin(registry, context, request, run_identity=run_identity,
                         working_directory=working_directory, nonsecret=nonsecret,
                         timeout_seconds=job.supervisor_timeout)


class ScanWorkerPool:
    """Admit bounded waves for one independently selected scanner instance.

    At most one lookahead job is consumed beyond the current wave. No
    unbounded executor queue or result collection is used. A wave drains
    before the next wave starts. An uncertain outcome stops subsequent
    admission rather than treating a released thread as a freed container.
    The caller must not operate overlapping pools for the same resource
    budget; cross-runner coordination belongs to Feature 9.
    """

    def __init__(self, workspace_root: Path, *, deployment_id: str,
                 baseline: ResolvedMegaLinter, workers: int) -> None:
        """Set a local deployment and scanner admission ceiling.

        :param workspace_root: Independently selected protected workspace root.
        :param deployment_id: Independently selected deployment ID.
        :param baseline: Resolved deployment-level scanner policy.
        :param workers: Resolved deployment-wide worker ceiling (1-256).
        :raises ScanWorkerError: Invalid local resource policy.
        """
        if (type(baseline) is not ResolvedMegaLinter or type(workers) is not int
                or not 1 <= workers <= MAX_WORKERS or type(baseline.workers) is not int
                or not 1 <= baseline.workers <= MAX_WORKERS):
            raise ScanWorkerError("invalid local worker ceiling")
        self._root = _root_path(workspace_root)
        self._deployment = deployment_id
        self._baseline = baseline
        self._workers = min(workers, baseline.workers)
        self._active = Lock()

    def _validate(self, job: ScanJob) -> None:
        """Require one original scanner scope and unchanged integration policy."""
        if (type(job) is not ScanJob or job.generation.deployment_id != self._deployment
                or job.selected.instance_id != self._baseline.instance_id
                or job.selected.plugin_id != self._baseline.plugin_id
                or job.selected.settings != self._baseline.settings
                or job.selected.central_yaml != self._baseline.central_yaml):
            raise ScanWorkerError("job outside worker scope")

    def _execute(self, job: ScanJob, operation: Callable, quiescent: Callable) -> WorkerOutcome:
        """Run one trusted collaborator and independently check former writer inactivity."""
        try:
            workspace = allocate_workspace(self._root)
        except ScanWorkerError:
            return WorkerOutcome(job, None, "blocked", False)
        response = None
        try:
            response = operation(job, workspace)
            status = "returned"
        except InvocationTimeout:
            status = "timed_out"
        except Exception:
            status = "failed"
        try:
            inactive = quiescent(job, workspace) is True
        except Exception:
            inactive = False
        return WorkerOutcome(job, workspace, status, inactive, response)

    def run(self, jobs: Iterable[ScanJob], *,
            operation: Callable[[ScanJob, AttemptWorkspace], object],
            quiescent: Callable[[ScanJob, AttemptWorkspace], bool],
            admit_wave: Callable[[tuple[ScanJob, ...]], bool] | None = None) -> Iterator[WorkerOutcome]:
        """Stream outcomes from bounded waves, with conservative stop on uncertainty.

        The caller supplies an already authorized, lazily produced job
        iterable and independently verifies quiescence even after exceptions.
        Operation must honor the job timeout using the governed process
        boundary; a thread is not forcibly cancellable. A returned outcome
        is not classified as a scan result here. Closing the iterator drains
        submitted work and does not admit more. Uncertain quiescence or
        allocation failure drains the wave, then raises before admitting
        further work. One lookahead job may have been consumed but not run.

        :param jobs: Lazy trusted job iterable for this scanner scope.
        :param operation: Trusted per-job execution collaborator.
        :param quiescent: Independent former writer inactivity verifier.
        :param admit_wave: Optional trusted last-mile wave admission gate,
            called after the preceding wave drains and before submission.
        :yields: Per-job local outcome, in completion order within a wave.
        :raises ScanWorkerError: Invalid scope, overlapping use or unsafe continuation.
        """
        if not self._active.acquire(blocking=False):
            raise ScanWorkerError("worker pool already active")
        try:
            iterator = iter(jobs)
            pending = None
            exhausted = False
            with ThreadPoolExecutor(max_workers=self._workers) as executor:
                while not exhausted or pending is not None:
                    wave = []
                    ceiling = self._workers
                    while len(wave) < ceiling:
                        if pending is None:
                            try:
                                pending = next(iterator)
                            except StopIteration:
                                exhausted = True
                                break
                        self._validate(pending)
                        proposed = min(ceiling, pending.selected.workers)
                        if len(wave) >= proposed:
                            break
                        ceiling = proposed
                        wave.append(pending)
                        pending = None
                    if not wave:
                        break
                    if admit_wave is not None and admit_wave(tuple(wave)) is not True:
                        raise ScanWorkerError("wave admission denied")
                    futures = [executor.submit(self._execute, job, operation, quiescent) for job in wave]
                    unsafe = False
                    for future in as_completed(futures):
                        outcome = future.result()
                        unsafe |= not outcome.quiescent
                        yield outcome
                    if unsafe:
                        raise ScanWorkerError("worker quiescence or allocation unverified; stop admission")
        finally:
            self._active.release()
