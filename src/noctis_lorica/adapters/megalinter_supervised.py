"""Execute the separately supervised ADR-171 prepared scanner profile.

Reuse fixed Docker commands and the dormant intelligence adapter. The
trusted caller pins current administrative authority and independent local
observations, and separately enforces the actual deadline, daemon, egress,
effective identity, isolation and former-writer controls. No proof is
created here. The managed scan composition remains disabled until #468.
"""

import json
import re
import time
from datetime import timedelta
from pathlib import Path

from noctis_lorica import prepared_intelligence as snapshot
from noctis_lorica.adapters import megalinter_intelligence as offline
from noctis_lorica.adapters.megalinter_identity import _FORMAT, parse_image_observation
from noctis_lorica.adapters.megalinter_scanner import (
    CLEANUP_SECONDS, RawScanEvidence, ScannerExecutionError, _CONTAINER_ID,
    _report_state, _verify_yaml, verify_configured_user,
)
from noctis_lorica.errors import ApplicationError
from noctis_lorica.intelligence_selection import read_pinned_record
from noctis_lorica.offline_scan_handoff import OfflineScanHandoff
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.run_header import _canonical, _hash


def _record_deadline(records, handoff, clock, deadline):
    """Bound execution by current authority, upstream age and explicit expiry."""
    expiry = handoff.valid_until
    for record in records:
        for value in record.document()["inputs"].values():
            expiry = min(expiry, snapshot._utc(value["built_at"]) +
                         timedelta(seconds=value["max_age_seconds"]))
            if value["expires_at"] is not None:
                expiry = min(expiry, snapshot._utc(value["expires_at"]))
    remaining = (expiry - clock()).total_seconds()
    if remaining <= 0:
        raise ScannerExecutionError("offline execution validity unavailable")
    return min(deadline, time.monotonic() + remaining)


def execute_supervised_raw(plan, request, document, runtime, *, clock):
    """Execute the exact independently observed prepared intelligence attempt.

    Reread independently selected protected authority before preparation,
    exact launch and after removal. Local metadata is corroboration, not
    effective kernel enforcement. Confirmed removal is not quiescence;
    reject native report observation until the independent exact claim and
    trusted input recheck succeed. Do not poll or synthesize observations.

    :param plan: Checked actual scanner launch plan.
    :param request: Validated correlated request.
    :param document: Exact original bounded wire bytes.
    :param runtime: Trusted explicit local command collaborator.
    :param clock: Independently maintained current UTC clock.
    :returns: Raw process evidence and separate selected/observed intelligence.
    :raises ApplicationError: Invalid initial selection before execution.
    """
    handoff = OfflineScanHandoff(document, clock=clock)
    params = request["parameters"]
    name = "noctis-scan-" + params["generation_id"]
    profile = json.loads(plan.policy.prepared_intelligence)
    analyzers = tuple(params["expected_analyzers"])
    selections = []
    observations = {"selected_sha256": {key: row["sha256"]
                    for key, row in profile["analyzers"].items()},
                    "request_sha256": _hash(document),
                    "prepare": None, "mounts_sha256": None, "mounts": None,
                    "launch": None, "quiescent": None, "final": None}
    stage, cleanup = "prepare", "not_attempted"
    container_id, exit_code, unchanged = None, None, None
    timed_out = False
    deadline = time.monotonic() + plan.timeout_seconds
    prepared = None
    mounts_sha256 = None
    try:
        observations["prepare"] = handoff.observe("offline_prepare")
        records = []
        for analyzer in analyzers:
            row = profile["analyzers"][analyzer]
            record = read_pinned_record(row)
            records.append(record)
            selections.append(offline.IntelligenceSelection(
                Path(row["root"]), record.record, row["sha256"], _canonical(row["expected"])))
        deadline = _record_deadline(records, handoff, clock, deadline)

        def retained():
            """Corroborate the independently retained record files at each stage."""
            for analyzer, original in zip(analyzers, records, strict=True):
                if read_pinned_record(profile["analyzers"][analyzer]) != original:
                    raise ScannerExecutionError("retained intelligence metadata changed")

        def prepare_protected():
            """Reobserve current independent attempt preparation protection."""
            handoff.observe("offline_prepare")
            return True

        stage = "inspect_image"
        reference = plan.policy.image + "@" + plan.repository_digest
        pinned = parse_image_observation(runtime.command(
            ("image", "inspect", "--format", _FORMAT, "--", reference), deadline))
        if (pinned.image_id != plan.local_image_id or reference not in pinned.digests
                or pinned.declared_version != plan.declared_version):
            raise ScannerExecutionError("scanner image metadata changed")
        _verify_yaml(plan, params["configuration_digest"])
        volumes = runtime.command(("image", "inspect", "--format",
                                   offline.IMAGE_VOLUMES_FORMAT, "--", reference), deadline)
        offline.verify_image_volumes(volumes)
        stage = "prepare"
        plan.reports.mkdir(mode=0o700)
        prepared = offline.prepare_offline_intelligence(
            plan, tuple(selections), analyzers, now=clock,
            protected=prepare_protected, deadline=deadline,
            minimum_free_bytes=profile["minimum_free_bytes"])
        arguments = offline.offline_create_arguments(
            prepared, name, image_volumes=volumes, now=clock,
            protected=prepare_protected, deadline=deadline)
        retained()
        observations["prepare"] = handoff.observe("offline_prepare")
        stage, cleanup = "create", "uncertain"
        identifier = runtime.command(arguments, deadline).decode("ascii").strip()
        if re.fullmatch(_CONTAINER_ID, identifier) is None or not identifier.strip("0"):
            raise ScannerExecutionError("invalid created container identity")
        container_id = identifier
        stage = "verify_container"
        observed = runtime.command(("container", "inspect", "--format",
            "{{.Image}}\t{{.Config.User}}", "--", container_id), deadline
        ).decode("ascii").strip().split("\t")
        if len(observed) != 2 or observed[0] != plan.local_image_id:
            raise ScannerExecutionError("created container image mismatch")
        verify_configured_user(plan.policy.execution_identity, observed[1])
        raw_mounts = runtime.command(("container", "inspect", "--format",
                                     offline.CONTAINER_MOUNTS_FORMAT, "--", container_id), deadline)
        if not 1 <= len(raw_mounts) <= 65536:
            raise ScannerExecutionError("invalid mount evidence")
        mounts_sha256 = _hash(_canonical(json.loads(raw_mounts.decode("utf-8"),
                                                    object_pairs_hook=snapshot._members)))

        def launch_protected():
            """Reobserve current independently established effective launch controls."""
            handoff.observe("offline_launch", container_id=container_id,
                            mounts_sha256=mounts_sha256)
            return True

        observations["mounts"] = offline.observe_offline_mounts(
            prepared, raw_mounts, now=clock, protected=launch_protected, deadline=deadline)
        observations["mounts_sha256"] = mounts_sha256
        _verify_yaml(plan, params["configuration_digest"])
        retained()
        observations["launch"] = handoff.observe("offline_launch", container_id=container_id,
                                                mounts_sha256=mounts_sha256)
        stage = "start"
        runtime.command(("container", "start", "--", container_id), deadline)
        stage = "wait"
        status = runtime.command(("container", "wait", "--", container_id), deadline).decode("ascii").strip()
        if re.fullmatch(r"0|[1-9][0-9]{0,2}", status) is None or int(status) > 255:
            raise ScannerExecutionError("invalid raw container exit evidence")
        exit_code, stage = int(status), "exited"
    except InvocationTimeout:
        timed_out = True
    except (ApplicationError, OSError, ValueError, TypeError, RuntimeError, KeyError):
        pass
    finally:
        if container_id is not None:
            try:
                runtime.command(("container", "rm", "--force", "--volumes", "--", container_id),
                                time.monotonic() + CLEANUP_SECONDS)
                cleanup = "confirmed"
            except (ApplicationError, OSError, ValueError, TypeError, RuntimeError):
                cleanup = "uncertain"
    reports = "unobserved"
    if (cleanup == "confirmed" and prepared is not None and observations["launch"] is not None
            and mounts_sha256 is not None):
        try:
            def quiescent():
                """Require actual independently observed former-writer absence."""
                handoff.observe("offline_quiescent", container_id=container_id,
                                mounts_sha256=mounts_sha256)
                return True

            observations["quiescent"] = handoff.observe(
                "offline_quiescent", container_id=container_id, mounts_sha256=mounts_sha256)
            observations["final"] = offline.observe_offline_after_quiescence(
                prepared, now=clock, protected=quiescent, quiescent=quiescent, deadline=deadline)
            _verify_yaml(plan, params["configuration_digest"])
            retained()
            observations["quiescent"] = handoff.observe(
                "offline_quiescent", container_id=container_id, mounts_sha256=mounts_sha256)
            unchanged = True
            reports = _report_state(plan.reports)
        except (ApplicationError, OSError, ValueError, TypeError, RuntimeError):
            unchanged = False
    return RawScanEvidence(stage, exit_code, timed_out, cleanup, name, container_id,
                           reports, unchanged), observations
