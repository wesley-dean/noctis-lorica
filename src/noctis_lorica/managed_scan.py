"""Compose one managed scan generation under ADR-122.

The caller binds the governed exact-revision use case and owns independently
verified original selection, current authority, integrity, operation ownership,
and former-writer protection. No portfolio scheduling or delivery occurs.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey, new_attempt_id
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.consumer_evidence import _now
from noctis_lorica.continuation import ContinuationDecision, ProcessingOutcome, WorkScope, decide_continuation
from noctis_lorica.diagnostic_preservation import PreservationState, _presence, preserve_incomplete_scan
from noctis_lorica.errors import ApplicationError
from noctis_lorica.exact_scan import ScanAttempt
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.intelligence_provenance import (
    original_intelligence, selected_pins, verify_manifest_intelligence, verify_offline_execution,
)
from noctis_lorica.observation_protocol import parse_observation_request, parse_observation_response
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.report_inventory import build_staged_manifest
from noctis_lorica.report_staging import REPORT_NAME, stage_report_tree
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_evidence import unresolved_evidence
from noctis_lorica.scan_manifest import ScanManifest
from noctis_lorica.scan_workers import AttemptWorkspace, ScanJob
from noctis_lorica.storage_preflight import StorageIdentity, _root_path


class ManagedScanError(ApplicationError):
    """Indicate rejected or unverifiable managed scan composition."""


@dataclass(frozen=True, slots=True, repr=False)
class ManagedScanOutcome:
    """Carry exact attempt identity and last positively observed checkpoint.

    An uncertain write can have changed persisted state since this observation.
    A continuation decision is conditional, not independent work authority.
    The workspace is retained on every path; no cleanup or retry is performed.
    """

    job: ScanJob
    workspace: AttemptWorkspace
    checkpoint: Checkpoint | None = field(repr=False)
    decision: ContinuationDecision
    diagnostic_code: str


def execute_managed_scan(
    identity: StorageIdentity, job: ScanJob, workspace: AttemptWorkspace, *,
    header_sha256: str, expected_checkpoint_sha256: str | None,
    expected_analyzers: tuple[str, ...], timestamp: Callable[[], str],
    execute: Callable[[ScanJob, AttemptWorkspace], ScanAttempt],
    provenance: Callable[[ScanAttempt], dict],
    authorized: Callable[[], bool], integrity_verified: Callable[[], bool],
    quiescent: Callable[[], bool], contained: Callable[[], bool],
    no_effect: Callable[[], bool], retry_authorized: Callable[[], bool] | None = None,
    intelligence: dict | None = None, known_credentials: tuple[str, ...] = (), clock=_now,
    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
) -> ManagedScanOutcome:
    """Execute exactly one admitted, independently authorized scan attempt.

    The trusted execute port binds scan_exact_revision and its current
    registry/credential/runtime collaborators, never an arbitrary plugin.
    The caller owns original run inventory and job selection, fresh workspace,
    protected existing report-run parent, initialized order ledger, exclusive
    operation ownership and retention exclusion throughout all lock gaps.
    No-effect independently establishes that publication never occurred or
    was retired. Containment separately verifies that local failure cannot
    compromise other work. No callback alone constitutes fencing.

    None expected checkpoint digest requests exclusive creation, not an
    implicit missing-state fallback. A supplied digest selects an existing
    exact pending or explicitly retry-authorized failed version-two record.
    No existing running, indeterminate, successful, skipped or legacy record
    permits execution. The new attempt UUID is also its private stage UUID.

    :param identity: Independently observed persistent storage.
    :param job: Independently selected exact admitted generation and policy.
    :param workspace: Fresh retained worker-owned source/output siblings.
    :param header_sha256: Independently retained original run header digest.
    :param expected_checkpoint_sha256: Exact prior CAS digest or explicit creation.
    :param expected_analyzers: Original independently selected analyzer inventory.
    :param timestamp: Trusted canonical UTC observation time supplier.
    :param execute: Bound exact-revision use case for this job and workspace.
    :param provenance: Independently established manifest provenance for attempt.
    :param authorized: Current exact local attempt/preservation authority.
    :param integrity_verified: Independent shared and local integrity verifier.
    :param quiescent: Independent former-writer and namespace protection verifier.
    :param contained: Independent local failure containment verifier.
    :param no_effect: Independent no-publication/no-retirement verifier.
    :param retry_authorized: Independent explicit fresh retry authorization.
    :param intelligence: Optional legacy independently observed analyzer metadata.
    :param clock: Trusted UTC clock for independently verified prepared intelligence.
    :param known_credentials: Explicit known disclosure values.
    :param validate_plugin_settings: Trusted original-header schema validator.
    :returns: Last positively observed checkpoint and conditional disposition.
    """
    current = None

    def result(outcome: ProcessingOutcome, code: str) -> ManagedScanOutcome:
        """Retain only fixed diagnostic codes and exact last observed state."""
        return ManagedScanOutcome(job, workspace, current,
                                  decide_continuation(outcome, WorkScope.PROJECT, required=True), code)

    def guard() -> bool:
        """Require current authority and shared integrity without inference."""
        return authorized() is True and integrity_verified() is True

    def protected() -> bool:
        """Require independent former-writer quiescence as well as integrity."""
        return guard() and quiescent() is True

    def local_failure(code: str, outcome: ProcessingOutcome) -> ManagedScanOutcome:
        """Resolve an independently contained absence, never by output inference alone."""
        nonlocal current
        if not protected() or contained() is not True:
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "containment_unverified")
        observed = _presence(workspace.output)
        if observed[0] is None or _presence(workspace.output) != observed:
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "unpreserved_output")
        current = store.finish_scan(
            key, expected_sha256=current.sha256, timestamp=timestamp(), publication="no_effect",
            authorized=guard, quiescent=protected,
            no_effect=lambda: contained() is True and no_effect() is True,
            known_credentials=known_credentials)
        return result(outcome, code)

    def prepare(manifest: ScanManifest) -> bool:
        """Durably anchor exact prepared bytes after report-run lock release."""
        nonlocal current
        document = manifest.document()
        verify_manifest_intelligence(header, manifest)
        if (not protected() or manifest.identity != generation
                or document["scope"]["expected_analyzers"] != list(expected_analyzers)
                or any(document["plugin"][name] != original_plugin[name] for name in document["plugin"])):
            raise ManagedScanError("prepared manifest scope mismatch")
        current = store.update(
            key, expected_sha256=current.sha256,
            event=dict(current.current, reason="prepared", timestamp=timestamp(),
                       scan_evidence=unresolved_evidence(list(expected_analyzers),
                                                        prepared_manifest_sha256=manifest.sha256)),
            known_credentials=known_credentials)
        return protected()

    try:
        if (type(identity) is not StorageIdentity or type(job) is not ScanJob
                or type(workspace) is not AttemptWorkspace
                or type(expected_analyzers) is not tuple or not expected_analyzers
                or not guard()):
            raise ManagedScanError("managed scan prerequisites unavailable")
        generation = job.generation
        if generation.deployment_id != identity.deployment_id:
            raise ManagedScanError("managed scan deployment mismatch")
        storage, root = _root_path(identity.root), _root_path(workspace.root)
        if root.is_relative_to(storage) or storage.is_relative_to(root):
            raise ManagedScanError("workspace overlaps persistent storage")
        from noctis_lorica.git_checkout import private_directory
        for path in (root, workspace.directory, workspace.source, workspace.output):
            private_directory(path)
        if (workspace.directory.parent != root
                or set(workspace.directory.iterdir()) != {workspace.source, workspace.output}
                or any(workspace.source.iterdir()) or any(workspace.output.iterdir())):
            raise ManagedScanError("managed scan workspace not fresh")
        header = RunStore(identity, validate_plugin_settings=validate_plugin_settings).load(
            generation.run_id, expected_sha256=header_sha256, known_credentials=known_credentials)
        original_plugin = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                               if row["instance_id"] == generation.scanner_instance_id)
        if ("scan" not in header.document()["phases"] or original_plugin["kind"] != "scanner"
                or original_plugin["plugin_id"] != job.selected.plugin_id):
            raise ManagedScanError("managed scan outside original intent")
        profile = original_intelligence(header, generation.scanner_instance_id)
        if (profile != job.selected.settings.prepared_intelligence
                or (profile is not None and (intelligence is not None
                    or set(selected_pins(profile)) != set(expected_analyzers)))):
            raise ManagedScanError("prepared intelligence differs from original intent")
        key = CheckpointKey(generation.deployment_id, generation.run_id, "scan", "scan",
                            project_id=generation.project_id, instance_id=generation.scanner_instance_id)
        store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings)
        publisher = GenerationPublisher(identity)
        if expected_checkpoint_sha256 is None:
            current = store.create(key, header_sha256=header.sha256, timestamp=timestamp(),
                                   schema_version=2, known_credentials=known_credentials)
        else:
            current = store.load(key, known_credentials=known_credentials)
            if current.sha256 != expected_checkpoint_sha256 or current.header_sha256 != header.sha256:
                raise ManagedScanError("managed scan checkpoint changed")
        if (current.schema_version != 2 or current.state not in ("pending", "failed")
                or (current.state == "failed" and
                    (not callable(retry_authorized) or retry_authorized() is not True))):
            raise ManagedScanError("managed scan cannot start from selected state")
        attempt_id = new_attempt_id()
        # The exact parent must already exist. Presence is a rejection, not recovery.
        namespace = publisher.reconcile(generation, staging_id=attempt_id,
                                        authorized=guard, quiescent=guard)
        if namespace.stage_present or namespace.generation_present or namespace.quarantine_present:
            raise ManagedScanError("managed scan namespace already occupied")
        if not guard():
            raise ManagedScanError("managed scan authority unavailable")
        current = store.update(
            key, expected_sha256=current.sha256,
            event=dict(current.current, state="running", reason="started", timestamp=timestamp(),
                       attempt_id=attempt_id, generation={
                           "run_id": generation.run_id, "generation_id": generation.generation_id,
                           "manifest_sha256": None, "artifact_path": None, "artifact_sha256": None},
                       scan_evidence=unresolved_evidence(list(expected_analyzers))),
            known_credentials=known_credentials)
        if not guard():
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "authority_changed")
        try:
            attempt = execute(job, workspace)
        except ApplicationError:
            # Prelaunch/checkout failure has no trustworthy scanner request.
            return local_failure("prelaunch_failure", ProcessingOutcome.LOCAL_FAILURE)
        if not protected():
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "quiescence_unverified")
        if type(attempt) is not ScanAttempt or attempt.job != job or attempt.workspace != workspace:
            raise ManagedScanError("returned attempt scope mismatch")
        if attempt.eligibility.status is not EligibilityStatus.ALLOWED:
            if (attempt.eligibility.status not in (EligibilityStatus.DENIED, EligibilityStatus.EXCLUDED)
                    or any(value is not None for value in (attempt.request, attempt.response, attempt.failure))):
                raise ManagedScanError("invalid denied scan evidence")
            return local_failure("scan_not_eligible", ProcessingOutcome.AUTHORIZATION_DENIED)
        request = parse_observation_request(attempt.request)
        params = request["parameters"]
        if (request["operation"] != "scan" or request["instance_id"] != key.instance_id
                or params["project_id"] != key.project_id or params["generation_id"] != generation.generation_id
                or params["source_workspace"] != str(workspace.source)
                or params["output_root"] != str(workspace.output)
                or params["expected_analyzers"] != list(expected_analyzers)):
            raise ManagedScanError("scan request differs from managed attempt")
        if attempt.response is None:
            if not isinstance(attempt.failure, ApplicationError):
                raise ManagedScanError("missing scan attempt evidence")
            outcome = "failure"
        else:
            if attempt.failure is not None:
                raise ManagedScanError("conflicting scan attempt evidence")
            outcome = parse_observation_response(attempt.response, request=attempt.request)["outcome"]
        if profile is not None:
            handoff = request["configuration"]["offline_handoff"]
            expected_scope = {"deployment_id": generation.deployment_id, "storage_id": identity.storage_id,
                "registry_id": handoff["scope"]["registry_id"], "run_id": generation.run_id,
                "phase": "scan", "header_sha256": header.sha256}
            if handoff["scope"] != expected_scope or handoff["attempt_id"] != attempt_id:
                raise ManagedScanError("prepared scanner handoff differs from started intent")
            intelligence = verify_offline_execution(profile, attempt.request, attempt.response,
                output=workspace.output, clock=clock, protected=protected, known_credentials=known_credentials)
        if outcome != "success" and contained() is not True:
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "containment_unverified")
        if outcome == "success":
            with publisher.lock(generation):
                if not protected():
                    raise ManagedScanError("scan preservation authority unavailable")
                staged = stage_report_tree(identity, generation, workspace.output / REPORT_NAME,
                                           staging_id=attempt_id, quiescent=protected)
                manifest = build_staged_manifest(
                    identity, staged, provenance=provenance(attempt), request=attempt.request,
                    response=attempt.response, quiescent=protected, intelligence=intelligence,
                    known_credentials=known_credentials)
                if not manifest.document()["inventory"]:
                    raise ManagedScanError("successful scan has empty report inventory")
            if not prepare(manifest):
                raise ManagedScanError("prepared checkpoint protection changed")
            publisher.publish(staged, document=manifest.record, expected_sha256=manifest.sha256,
                              authorized=guard, quiescent=protected, known_credentials=known_credentials)
        else:
            preservation = preserve_incomplete_scan(
                identity, generation, staging_id=attempt_id, provenance=provenance(attempt),
                request=attempt.request, response=attempt.response, failure=attempt.failure,
                authorized=guard, quiescent=protected, intelligence=intelligence,
                known_credentials=known_credentials, before_publish=prepare)
            if preservation.preservation in (PreservationState.NO_REPORT_ROOT, PreservationState.EMPTY_REPORT_ROOT):
                return local_failure(preservation.diagnostic_code, ProcessingOutcome.LOCAL_FAILURE)
            if preservation.preservation is not PreservationState.PUBLISHED:
                return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "preservation_unresolved")
        current = store.finish_scan(key, expected_sha256=current.sha256, timestamp=timestamp(),
                                    publication="published", authorized=guard, quiescent=protected,
                                    known_credentials=known_credentials)
        evidence = current.current["scan_evidence"]
        if current.state == "success":
            return result(ProcessingOutcome.COMPLETE, "confirmed")
        if not protected() or contained() is not True:
            return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "containment_unverified")
        return result(ProcessingOutcome.LOCAL_PARTIAL if evidence["outcome"] == "partial"
                      else ProcessingOutcome.LOCAL_FAILURE, "incomplete_scan")
    except Exception:
        # Never retry a possibly committed transition or rename; the last
        # observed running/prepared record remains a recovery barrier.
        return result(ProcessingOutcome.UNKNOWN_INTEGRITY, "managed_scan_unresolved")
