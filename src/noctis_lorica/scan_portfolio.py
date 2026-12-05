"""Integrate a bounded single-scanner portfolio with durable scan outcomes.

ADR-123 uses an independently verified finite original plan and the
existing worker, managed scan and aggregation boundaries. This module
does not discover work, authorize itself, reconcile uncertain effects,
or implement distributed resource coordination.
"""

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from noctis_lorica.adapters.megalinter_configuration import ResolvedMegaLinter
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.errors import ApplicationError
from noctis_lorica.managed_scan import ManagedScanOutcome, execute_managed_scan
from noctis_lorica.observation_protocol import _digest, _text
from noctis_lorica.outcome_aggregation import (
    AggregationResult, ExpectedWork, UnresolvedOutcome, WorkHistory, WorkKey, aggregate_outcomes,
)
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_manifest import MAX_ANALYZERS, _uuid
from noctis_lorica.scan_workers import AttemptWorkspace, ScanJob, ScanWorkerPool
from noctis_lorica.storage_preflight import StorageIdentity

MAX_PORTFOLIO_PROJECTS = 10_000


class ScanPortfolioError(ApplicationError):
    """Indicate invalid or unverified portfolio selection before admission."""


@dataclass(frozen=True, slots=True, repr=False)
class PlannedScan:
    """Bind one exact original generation and independently selected checkpoint."""

    job: ScanJob
    expected_checkpoint_sha256: str | None
    expected_analyzers: tuple[str, ...]


@dataclass(frozen=True, slots=True, repr=False)
class ProjectScanResult:
    """Retain exact references, not a second copy of durable evidence.

    A checkpoint digest identifies the last independently reread record,
    not a guarantee that it remains current. Missing results are explicit.
    """

    project_id: str
    generation_id: str
    workspace: AttemptWorkspace | None
    checkpoint_key: CheckpointKey | None
    checkpoint_sha256: str | None
    outcome: ProcessingOutcome
    diagnostic_code: str


@dataclass(frozen=True, slots=True, repr=False)
class ScanPortfolioResult:
    """Preserve expected ordering, observed results and aggregate invocation status."""

    aggregation: AggregationResult
    projects: tuple[ProjectScanResult, ...] = field(repr=False)
    stopped: bool


def _history(record) -> tuple:
    """Project validated durable history without inventing coverage.

    :param record: Independently reread version-two managed checkpoint.
    :returns: Ordered ADR-101 event classifications.
    """
    events = []
    for row in record.document()["history"]:
        state = row["state"]
        if state in ("pending", "running", "indeterminate"):
            events.append(UnresolvedOutcome(state))
        elif state == "success":
            events.append(ProcessingOutcome.COMPLETE)
        elif state == "skipped":
            events.append(ProcessingOutcome.EXPECTED_EXCLUSION)
        else:
            events.append(ProcessingOutcome.LOCAL_PARTIAL if row["scan_evidence"]["outcome"] == "partial"
                          else ProcessingOutcome.LOCAL_FAILURE)
    return tuple(events)


def execute_scan_portfolio(
    identity: StorageIdentity, *, run_id: str, header_sha256: str,
    workspace_root: Path, baseline: ResolvedMegaLinter, workers: int,
    expected_projects: tuple[str, ...], scans: tuple[PlannedScan, ...],
    verify_plan: Callable, authorize: Callable[[ScanJob], bool],
    integrity_verified: Callable[[], bool],
    independent: Callable[[ScanJob, ScanJob], bool],
    quiescent: Callable[[ScanJob, AttemptWorkspace], bool],
    attempt_options: Callable[[ScanJob, AttemptWorkspace], dict],
    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
    known_credentials: tuple[str, ...] = (),
) -> ScanPortfolioResult:
    """Dispatch required project scans through one bounded local scanner pool.

    The caller independently verifies original inventory and complete
    required project coverage, selected effective policy and resource
    budget. verify_plan receives the original header, expected project IDs,
    exact job selections, baseline, workers and workspace root. It must
    validate the inventory identity/digest and eligible mapping; the
    portfolio does not infer them from returned jobs. A missing planned
    job remains missing required work. Only one scanner instance and run
    are admitted; caller must serialize pools sharing a budget.

    attempt_options binds the trusted ADR-122 collaborators for the exact
    job/workspace, including the ADR-120 execution port, provenance,
    timestamp, containment and no-effect proof, optional explicit retry
    authority and intelligence. It cannot override independently selected
    header, checkpoint, analyzer, storage, or portfolio guard inputs.
    Callbacks must be thread-safe, bounded where coordinated, and protect
    operation ownership/retention throughout lock gaps. Current authority,
    integrity and independence are rechecked before consequential work.
    Unknown integrity stops subsequent waves; submitted work drains.

    :param identity: Independently observed persistent storage.
    :param run_id: Original selected run UUID.
    :param header_sha256: Independently retained original header digest.
    :param workspace_root: Existing protected worker scratch root.
    :param baseline: Independently resolved scanner instance baseline.
    :param workers: Independently resolved deployment-wide worker ceiling.
    :param expected_projects: Complete ordered required project UUIDs.
    :param scans: Exact selected attempts, at most one per expected project.
    :param verify_plan: Independent original inventory and policy verifier.
    :param authorize: Current exact job authority verifier.
    :param integrity_verified: Current shared and local integrity verifier.
    :param independent: Candidate independence from earlier failed job.
    :param quiescent: Independent former-writer verifier per workspace.
    :param attempt_options: Trusted per-job managed scan collaborator binder.
    :param validate_plugin_settings: Original header schema validator.
    :param known_credentials: Explicit known disclosure values.
    :returns: Aggregate status and ordered compact observed project references.
    :raises ScanPortfolioError: Invalid selection or unverified original plan.
    """
    try:
        if (type(identity) is not StorageIdentity or type(baseline) is not ResolvedMegaLinter
                or type(expected_projects) is not tuple or type(scans) is not tuple
                or len(expected_projects) > MAX_PORTFOLIO_PROJECTS
                or len(scans) > len(expected_projects)
                or len({_uuid(project) for project in expected_projects}) != len(expected_projects)
                or not all(callable(item) for item in
                           (verify_plan, authorize, integrity_verified, independent, quiescent, attempt_options))):
            raise ScanPortfolioError("invalid scan portfolio inputs")
        _uuid(run_id)
        _digest(header_sha256)
        header = RunStore(identity, validate_plugin_settings=validate_plugin_settings).load(
            run_id, expected_sha256=header_sha256, known_credentials=known_credentials)
        if "scan" not in header.document()["phases"]:
            raise ScanPortfolioError("scan phase outside original run")
        plugin = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                      if row["instance_id"] == baseline.instance_id)
        if plugin["kind"] != "scanner" or plugin["plugin_id"] != baseline.plugin_id:
            raise ScanPortfolioError("scanner outside original run")
        pool = ScanWorkerPool(workspace_root, deployment_id=identity.deployment_id,
                              baseline=baseline, workers=workers)
        selections, generations = {}, set()
        expected_set = set(expected_projects)
        for selection in scans:
            if type(selection) is not PlannedScan:
                raise ScanPortfolioError("invalid planned scan")
            job = selection.job
            pool._validate(job)
            generation = job.generation
            if (generation.run_id != run_id or generation.project_id not in expected_set
                    or generation.project_id in selections or generation.generation_id in generations
                    or type(selection.expected_analyzers) is not tuple
                    or not 1 <= len(selection.expected_analyzers) <= MAX_ANALYZERS
                    or len({_text(item) for item in selection.expected_analyzers}) != len(selection.expected_analyzers)):
                raise ScanPortfolioError("duplicate or out-of-scope planned scan")
            if selection.expected_checkpoint_sha256 is not None:
                _digest(selection.expected_checkpoint_sha256)
            selections[generation.project_id] = selection
            generations.add(generation.generation_id)
        if verify_plan(header, expected_projects, scans, baseline, workers, workspace_root) is not True:
            raise ScanPortfolioError("original portfolio coverage unverified")
    except Exception:
        raise ScanPortfolioError("scan portfolio selection rejected or unverified") from None

    store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
    failed_jobs = []
    observed = {}
    histories = {}
    stopped = False
    integrity_lost = Event()

    def shared() -> bool:
        """Latch a failed shared-integrity observation across all worker threads."""
        if integrity_lost.is_set():
            return False
        try:
            if integrity_verified() is not True:
                integrity_lost.set()
        except Exception:
            integrity_lost.set()
        return not integrity_lost.is_set()

    def key_for(project: str) -> WorkKey:
        """Map the single-scanner expected project to a stable original unit."""
        return WorkKey(identity.deployment_id, run_id, "scan", project)

    def permitted(job: ScanJob) -> bool:
        """Require current authority, integrity and independence from prior failed work."""
        return (shared() and authorize(job) is True
                and all(independent(job, failed) is True for failed in failed_jobs))

    def admission(wave: tuple[ScanJob, ...]) -> bool:
        """Check after prior wave drain, including any already selected lookahead."""
        return not stopped and shared()

    def operation(job: ScanJob, workspace: AttemptWorkspace) -> ManagedScanOutcome | None:
        """Bind and invoke the existing managed boundary only for authorized work."""
        if not shared():
            raise ScanPortfolioError("shared scan integrity unavailable")
        if not permitted(job):
            return None
        selection = selections[job.generation.project_id]
        options = attempt_options(job, workspace)
        if type(options) is not dict:
            raise ScanPortfolioError("invalid managed scan collaborators")
        return execute_managed_scan(
            identity, job, workspace, header_sha256=header_sha256,
            expected_checkpoint_sha256=selection.expected_checkpoint_sha256,
            expected_analyzers=selection.expected_analyzers,
            authorized=lambda: permitted(job), integrity_verified=shared,
            quiescent=lambda: quiescent(job, workspace), known_credentials=known_credentials,
            validate_plugin_settings=validate_plugin_settings, **options)

    # The pool owns submission/drain; the coordinator alone mutates histories
    # and failed_jobs. Publish a new immutable failure snapshot only between
    # waves by using the completed earlier-wave outcomes in the admission gate.
    prior_failures = []

    def wave_admission(wave: tuple[ScanJob, ...]) -> bool:
        """Freeze preceding-wave failure dependencies before any new submission."""
        failed_jobs[:] = prior_failures
        return admission(wave)

    jobs = (selections[project].job for project in expected_projects if project in selections)
    try:
        with closing(pool.run(jobs, operation=operation, quiescent=quiescent,
                                                    admit_wave=wave_admission)) as stream:
            for worker in stream:
                job = worker.job
                project = job.generation.project_id
                result = worker.response
                outcome, code = ProcessingOutcome.UNKNOWN_INTEGRITY, "worker_unresolved"
                record_key, digest, history = None, None, ()
                try:
                    if (worker.status == "returned"
                            and type(result) is ManagedScanOutcome and result.job == job
                            and result.workspace == worker.workspace):
                        outcome, code = result.decision.outcome, result.diagnostic_code
                        record = result.checkpoint
                        if record is not None:
                            key = CheckpointKey(identity.deployment_id, run_id, "scan", "scan",
                                                project_id=project, instance_id=baseline.instance_id)
                            actual = store.load(key, known_credentials=known_credentials)
                            if (actual != record or actual.schema_version != 2
                                    or actual.header_sha256 != header_sha256
                                    or actual.current["generation"] is None
                                    or actual.current["generation"]["generation_id"] != job.generation.generation_id):
                                raise ScanPortfolioError("managed checkpoint evidence differs")
                            record_key, digest, history = key, actual.sha256, _history(actual)
                        if result.decision.independent_eligible and (
                                record_key is None or actual.state not in ("success", "failed")
                                or (outcome is ProcessingOutcome.COMPLETE) != (actual.state == "success")):
                            raise ScanPortfolioError("terminal managed evidence missing")
                    elif worker.status == "returned" and worker.quiescent and result is None:
                        if shared():
                            outcome, code = ProcessingOutcome.AUTHORIZATION_DENIED, "admission_denied"
                    if not worker.quiescent:
                        outcome, code = ProcessingOutcome.UNKNOWN_INTEGRITY, "worker_quiescence_unverified"
                    if not shared():
                        outcome, code = ProcessingOutcome.UNKNOWN_INTEGRITY, "shared_integrity_unverified"
                except Exception:
                    outcome, code = ProcessingOutcome.UNKNOWN_INTEGRITY, "checkpoint_unverified"
                if outcome in (ProcessingOutcome.UNKNOWN_INTEGRITY, ProcessingOutcome.REGISTRY_FAILURE,
                               ProcessingOutcome.STORAGE_FAILURE, ProcessingOutcome.COORDINATION_FAILURE):
                    stopped = True
                elif outcome is not ProcessingOutcome.COMPLETE:
                    prior_failures.append(job)
                if not history or history[-1] != outcome:
                    history = (*history, outcome)
                histories[project] = WorkHistory(key_for(project), history)
                observed[project] = ProjectScanResult(project, job.generation.generation_id,
                                                       worker.workspace, record_key, digest, outcome, code)
    except Exception:
        stopped = True
    if not shared():
        stopped = True
    # Explicit phase-level integrity obligation catches a stop even when
    # every individual result happened to have been recorded as complete.
    phase = WorkKey(identity.deployment_id, run_id, "scan", "portfolio-integrity")
    expected = tuple(ExpectedWork(key_for(project), WorkScope.PROJECT, True)
                     for project in expected_projects) + (ExpectedWork(phase, WorkScope.DEPLOYMENT, True),)
    phase_history = WorkHistory(phase, (ProcessingOutcome.UNKNOWN_INTEGRITY if stopped
                                        else ProcessingOutcome.COMPLETE,))
    aggregation = aggregate_outcomes(deployment_id=identity.deployment_id, run_id=run_id,
                                    expected=expected, histories=(*histories.values(), phase_history),
                                    plan_verified=True)
    return ScanPortfolioResult(aggregation, tuple(observed[project] for project in expected_projects
                                                  if project in observed), stopped)
