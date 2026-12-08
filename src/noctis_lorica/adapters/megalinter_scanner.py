"""Execute an explicitly authorized, locally pinned MegaLinter container.

ADR-097 records raw process evidence; ADR-106 interprets bounded native evidence
only after the raw execution and cleanup checks pass.
The caller owns trusted deployment policy, exact checkout, workspace
allocation, daemon authority, and independent reconciliation of uncertain
container cleanup. This executable is not a sandbox or publisher.
"""

import json
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import MegaLinterSettings, parse_megalinter_settings
from noctis_lorica.adapters.megalinter_coverage import classify_reports
from noctis_lorica.adapters.megalinter_identity import (
    DockerImageInspector, _FORMAT, _digest, parse_image_observation,
)
from noctis_lorica.central_yaml import checksum_central_yaml, observe_central_yaml
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.intelligence_selection import check_intelligence_scope
from noctis_lorica.observation_protocol import (
    _path, parse_observation_request, parse_observation_response,
)
from noctis_lorica.plugin_protocol import MAX_REQUEST_BYTES
from noctis_lorica.plugin_runner import InvocationTimeout, _cleanup, _exchange, _remaining
from noctis_lorica.scanner_execution_identity import (
    ScannerExecutionIdentity, parse_execution_identity as _parse_execution_identity,
)

RAW_EVIDENCE_NAME = "raw-execution.json"
REPORT_NAME = "megalinter-reports"
CLEANUP_SECONDS = 15
MAX_COMMAND_BYTES = 1024 * 1024
_CONTAINER_ID = r"[0-9a-f]{64}"
_SETTINGS = {"policy", "repository_digest", "local_image_id", "declared_version",
             "runtime", "storage_root", "workspace_root", "excluded_roots", "timeout_seconds"}


class ScannerExecutionError(ApplicationError):
    """Indicate invalid scanner preparation or unavailable runtime evidence."""


def parse_execution_identity(value: object) -> ScannerExecutionIdentity:
    """Validate the closed numeric identity using the adapter error contract.

    :param value: Independently selected decoded candidate object.
    :returns: Immutable candidate identity, not an authorization grant.
    :raises ScannerExecutionError: Missing, extra or invalid fields.
    """
    try:
        return _parse_execution_identity(value)
    except ApplicationError:
        raise ScannerExecutionError("invalid scanner execution identity") from None


def verify_configured_user(identity: ScannerExecutionIdentity, observed: object) -> None:
    """Compare the created container's configured user to the exact selection.

    This checks Docker configuration metadata only. It does not establish
    effective kernel credentials, supplementary groups or host ID mapping.

    :param identity: Independently selected numeric identity.
    :param observed: Decoded Config.User string from the exact created container.
    :raises ScannerExecutionError: Missing or mismatched configured identity.
    """
    if (type(identity) is not ScannerExecutionIdentity or type(observed) is not str
            or observed != identity.docker_user):
        raise ScannerExecutionError("created scanner user mismatch")


class DockerScanRuntime:
    """Execute fixed Docker CLI operations against the explicitly selected daemon.

    Reuse ADR-096 local CLI selection checks. The subprocess receives only
    fixed nonsecret variables and no ambient context or credentials. The
    caller must trust the daemon and ensure it sees the same host paths.
    CLI process termination alone cannot establish container termination.
    """

    def __init__(self, executable: Path, socket: Path, config_directory: Path) -> None:
        """Validate explicit local runtime endpoints before using them.

        :param executable: Trusted canonical Docker CLI.
        :param socket: Trusted canonical local Unix daemon socket.
        :param config_directory: Protected empty Docker configuration directory.
        """
        DockerImageInspector(executable, socket, config_directory)
        self._executable = executable
        self._socket = socket
        self._config = config_directory

    def command(self, arguments: tuple[str, ...], deadline: float) -> bytes:
        """Execute one bounded direct command with fixed environment and no shell.

        :param arguments: Trusted adapter-owned command arguments.
        :param deadline: Absolute monotonic CLI execution deadline.
        :returns: Bounded raw stdout on CLI exit zero.
        :raises ApplicationError: Timeout, transport, cleanup or CLI failure.
        """
        _remaining(deadline)
        try:
            process = subprocess.Popen(
                [str(self._executable), "--host", "unix://" + str(self._socket),
                 "--config", str(self._config), *arguments],
                cwd=self._config, env={"PATH": "/usr/bin:/bin", "HOME": str(self._config),
                                      "LANG": "C", "LC_ALL": "C"},
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                shell=False, close_fds=True, start_new_session=True, bufsize=0,
            )
            try:
                output = _exchange(process, b"", deadline, MAX_COMMAND_BYTES, 65536)
            finally:
                status = _cleanup(process)
            if status != 0:
                raise ScannerExecutionError("runtime command failed")
            return output
        except (OSError, ValueError, subprocess.SubprocessError):
            raise ScannerExecutionError("runtime command unavailable") from None


@dataclass(frozen=True, slots=True, repr=False)
class ScanPlan:
    """Retain independently authorized and checked adapter launch inputs."""

    policy: MegaLinterSettings
    repository_digest: str
    local_image_id: str
    declared_version: str | None
    source: Path
    output: Path
    storage_root: Path
    workspace_root: Path
    excluded_roots: tuple[str, ...]
    executable: Path
    socket: Path
    config_directory: Path
    timeout_seconds: int

    @property
    def reports(self) -> Path:
        """Return the only writable host directory mounted into the scanner."""
        return self.output / REPORT_NAME

    def yaml_roots(self) -> dict:
        """Return the central YAML observation roots, not a new deployment policy."""
        return {"storage": {"root": str(self.storage_root), "workspace_root": str(self.workspace_root)},
                "plugins": {"excluded_roots": list(self.excluded_roots)}}


def _absolute(value: object) -> Path:
    """Validate an absolute literal path without following or normalizing it."""
    return Path(_path(value, absolute=True))


def _overlap(left: Path, right: Path) -> bool:
    """Check lexical overlap after canonical-path verification."""
    return left.is_relative_to(right) or right.is_relative_to(left)


def _directory(value: object) -> Path:
    """Require an existing canonical absolute directory under trusted ancestry."""
    path = _absolute(value)
    if path.resolve(strict=True) != path or not stat.S_ISDIR(path.lstat().st_mode):
        raise ScannerExecutionError("invalid scanner root")
    return path


def _mount(path: Path, destination: str, *, readonly: bool) -> str:
    """Encode one literal bind mount with submount inclusion disabled.

    Docker parses mount options as CSV. Reject delimiters and quotes rather
    than allow a path to introduce another mount option.
    """
    text = str(path)
    if any(char in text for char in (",", '"', "\r", "\n")):
        raise ScannerExecutionError("unsupported scanner mount path")
    return ("type=bind,src=" + text + ",dst=" + destination
            + ",bind-recursive=disabled,bind-propagation=rprivate"
            + (",readonly" if readonly else ""))


def prepare_scan(request: dict) -> ScanPlan:
    """Validate the trusted launch envelope and private attempt workspace.

    The integration-specific wire configuration is a derived launch
    envelope, not the editable ADR-095 deployment configuration. The
    caller independently supplies original resolved identity and roots.
    The adapter never selects an image tag at execution time.

    :param request: Validated correlated scan request.
    :returns: Checked immutable launch plan.
    :raises ScannerExecutionError: Invalid or unsafe preparation.
    """
    try:
        config, params = request["configuration"], request["parameters"]
        if set(config) not in (_SETTINGS, _SETTINGS | {"offline_handoff"}) or type(config["runtime"]) is not dict or set(config["runtime"]) != {
                "executable", "socket", "config_directory"}:
            raise ScannerExecutionError("invalid scanner launch fields")
        policy = parse_megalinter_settings(config["policy"])
        if "offline_handoff" in config and policy.prepared_intelligence is None:
            raise ScannerExecutionError("offline handoff requires prepared intelligence")
        digest, local_id = _digest(config["repository_digest"]), _digest(config["local_image_id"])
        if policy.digest is not None and policy.digest != digest:
            raise ScannerExecutionError("configured scanner digest changed")
        version = config["declared_version"]
        if version is not None and (type(version) is not str or not 1 <= len(version) <= 128
                                    or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", version) is None):
            raise ScannerExecutionError("invalid scanner image label")
        timeout = config["timeout_seconds"]
        if type(timeout) is not int or not 1 <= timeout <= 86400:
            raise ScannerExecutionError("invalid scanner timeout")
        storage, workspace = _directory(config["storage_root"]), _directory(config["workspace_root"])
        source, output = _absolute(params["source_workspace"]), _absolute(params["output_root"])
        if (_overlap(storage, workspace) or source.parent != output.parent
                or source.parent == workspace or not source.parent.is_relative_to(workspace)
                or _overlap(source, output)):
            raise ScannerExecutionError("invalid isolated attempt layout")
        for path in (source.parent, source, output):
            private_directory(path)
        with os.scandir(output) as entries:
            if next(entries, None) is not None:
                raise ScannerExecutionError("scanner output root is not empty")
        excluded = config["excluded_roots"]
        if type(excluded) is not list or len(excluded) > 1024:
            raise ScannerExecutionError("invalid excluded roots")
        excluded = tuple(str(_absolute(item)) for item in excluded)
        runtime = config["runtime"]
        executable, socket, directory = (_absolute(runtime[key])
                                          for key in ("executable", "socket", "config_directory"))
        if any(_overlap(path, root) for path in (executable, socket, directory)
               for root in (storage, workspace)):
            raise ScannerExecutionError("runtime selection overlaps scanner workspace or storage")
        plan = ScanPlan(policy, digest, local_id, version, source, output, storage, workspace,
                        excluded, executable, socket, directory, timeout)
        if policy.prepared_intelligence is not None:
            check_intelligence_scope(
                policy.prepared_intelligence, expected_analyzers=params["expected_analyzers"],
                local_image_id=local_id, excluded_roots=(storage, workspace, policy.config_path,
                                                        executable, socket, directory, *excluded))
        identity = policy.execution_identity
        if identity is None:
            raise ScannerExecutionError("scanner execution identity unavailable")
        # Check fixed syntax before the report child exists; local ownership is
        # reverified immediately before the actual corrected-profile create.
        _create_arguments(plan, "noctis-scan-" + params["generation_id"], identity)
        _verify_yaml(plan, params["configuration_digest"])
        return plan
    except (ApplicationError, OSError, RuntimeError, ValueError, TypeError, KeyError):
        raise ScannerExecutionError("scanner preparation unavailable or invalid") from None


def _verify_yaml(plan: ScanPlan, expected: str) -> None:
    """Require the exact independently resolved central configuration digest."""
    _, actual = checksum_central_yaml(plan.policy.config_path, plan.yaml_roots())
    if actual != expected:
        raise ScannerExecutionError("central scanner configuration changed")


def verify_local_execution_identity(plan: ScanPlan, identity: ScannerExecutionIdentity) -> None:
    """Corroborate the selected identity against private local mount metadata.

    The report child must already exist. Require the same numeric identity
    as the trusted local executor and all private attempt directories.
    Check central YAML readability using only the selected UID and primary
    GID, not ambient supplementary groups. Do not change any ownership or
    mode. Trusted ancestry and stable mounts remain caller responsibilities.
    These local checks cannot establish daemon mapping, ACL behavior inside
    the container, effective credentials or independent authorization.

    :param plan: Checked launch plan with its freshly allocated report child.
    :param identity: Explicit independently selected numeric identity.
    :raises ScannerExecutionError: Incompatible or unavailable local metadata.
    """
    try:
        if (type(plan) is not ScanPlan or type(identity) is not ScannerExecutionIdentity
                or (identity.uid, identity.gid) != (os.geteuid(), os.getegid())):
            raise ScannerExecutionError("scanner execution identity differs from executor")
        for path in (plan.source.parent, plan.source, plan.output, plan.reports):
            private_directory(path)
            info = path.lstat()
            if ((info.st_uid, info.st_gid) != (identity.uid, identity.gid)
                    or stat.S_IMODE(info.st_mode) != 0o700):
                raise ScannerExecutionError("scanner execution directory identity differs")
        path = observe_central_yaml(plan.policy.config_path, plan.yaml_roots())
        info = path.lstat()
        if info.st_uid == identity.uid:
            readable = info.st_mode & stat.S_IRUSR
        elif info.st_gid == identity.gid:
            readable = info.st_mode & stat.S_IRGRP
        else:
            readable = info.st_mode & stat.S_IROTH
        if not readable:
            raise ScannerExecutionError("central scanner YAML not readable by selected identity")
    except (ApplicationError, OSError, RuntimeError, TypeError, ValueError):
        raise ScannerExecutionError("local scanner execution identity unavailable or incompatible") from None


def create_offline_arguments(plan: ScanPlan, name: str,
                             identity: ScannerExecutionIdentity) -> tuple[str, ...]:
    """Build the ADR-171 candidate vector with no implicit identity fallback.

    This local foundation does not dispatch a container. Task #462 must
    bind the identity to the original authority and durable intent and
    independently qualify actual daemon mapping, image paths and effective
    credentials before this vector is admitted in the managed runtime.
    Never substitute the legacy vector if candidate validation fails.

    :param plan: Checked launch plan with its freshly allocated report child.
    :param name: Deterministic generation-specific container name.
    :param identity: Explicit independently selected numeric identity.
    :returns: Fixed candidate Docker create arguments.
    :raises ScannerExecutionError: Invalid or incompatible candidate identity.
    """
    verify_local_execution_identity(plan, identity)
    return _create_arguments(plan, name, identity)


def create_arguments(plan: ScanPlan, name: str) -> tuple[str, ...]:
    """Build the fixed direct Docker create vector for one pinned scanner.

    No shell, caller-controlled extra arguments, host network, privileged
    flag, daemon socket mount, unrelated workspace or persistent storage
    mount is permitted. Image-defined user and writable root filesystem
    remain part of the unqualified trusted runtime/image policy.

    :param plan: Checked adapter plan.
    :param name: Deterministic generation-specific container name.
    :returns: Fixed Docker container-create argument vector.
    """
    return _create_arguments(plan, name, None)


def _create_arguments(plan: ScanPlan, name: str,
                      identity: ScannerExecutionIdentity | None) -> tuple[str, ...]:
    """Assemble shared fixed selectors for the legacy or checked candidate vector.

    Only the legacy wrapper selects None. The corrected-profile wrapper
    requires an explicit checked identity; it cannot fall back to legacy.

    :param plan: Checked launch plan.
    :param name: Deterministic container name.
    :param identity: Checked candidate identity or legacy-only None.
    :returns: Fixed Docker create vector without arbitrary argument injection.
    """
    resources = plan.policy.resources
    user = () if identity is None else ("--user", identity.docker_user)
    home = () if identity is None else ("--env", "HOME=/tmp", "--env", "XDG_CACHE_HOME=/tmp/noctis-cache")
    return (
        "container", "create", "--name", name, *user, "--pull=never", "--restart=no",
        "--network=none", "--ipc=private", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--log-driver=none", "--cpus", str(resources.cpu_count),
        "--memory", str(resources.memory_mib) + "m", "--memory-swap", str(resources.memory_mib) + "m",
        "--pids-limit", str(resources.pids_limit),
        "--mount", _mount(plan.source, "/tmp/lint", readonly=True),
        "--mount", _mount(Path(plan.policy.config_path), "/etc/noctis/central.yml", readonly=True),
        "--mount", _mount(plan.reports, "/tmp/noctis-reports", readonly=False),
        "--workdir", "/tmp/lint", *home,
        "--env", "DEFAULT_WORKSPACE=/tmp/lint",
        "--env", "MEGALINTER_CONFIG=/etc/noctis/central.yml",
        "--env", "REPORT_OUTPUT_FOLDER=/tmp/noctis-reports",
        "--env", "APPLY_FIXES=none",
        "--env", "CLEAR_REPORT_FOLDER=false",
        "--", plan.local_image_id,
    )


@dataclass(frozen=True, slots=True, repr=False)
class RawScanEvidence:
    """Record raw runtime observations, not scanner success or analyzer coverage."""

    stage: str
    exit_code: int | None
    timed_out: bool
    cleanup: str
    container_name: str
    container_id: str | None
    report_state: str
    configuration_unchanged: bool | None


def _report_state(path: Path) -> str:
    """Observe only whether the expected report root has entries after cleanup."""
    try:
        if path.resolve(strict=True) != path or not stat.S_ISDIR(path.lstat().st_mode):
            return "unavailable"
        with os.scandir(path) as entries:
            return "present" if next(entries, None) is not None else "empty"
    except (OSError, RuntimeError):
        return "unavailable"


def execute_raw(plan: ScanPlan, request: dict, runtime: DockerScanRuntime) -> RawScanEvidence:
    """Create, verify, start, wait and remove one container without classifying results.

    Inspect the pinned reference again and require the original local ID.
    Verify the created container's image before starting. Keep cleanup
    independent of the expired execution budget. Never remove by an
    unverified name after an uncertain create; the operator must reconcile.
    If the outer process is killed, missing evidence is not cleanup proof.

    :param plan: Checked independently authorized launch plan.
    :param request: Original correlated scan request.
    :param runtime: Trusted direct-command runtime collaborator.
    :returns: Raw process evidence including explicit cleanup uncertainty.
    """
    if plan.policy.prepared_intelligence is not None:
        raise ScannerExecutionError("prepared intelligence execution is not enabled")
    params = request["parameters"]
    name = "noctis-scan-" + params["generation_id"]
    deadline = time.monotonic() + plan.timeout_seconds
    stage, cleanup = "prepare", "not_attempted"
    container_id, exit_code, unchanged = None, None, None
    timed_out = False
    plan.reports.mkdir(mode=0o700)
    try:
        stage = "inspect_image"
        reference = plan.policy.image + "@" + plan.repository_digest
        pinned = parse_image_observation(runtime.command(
            ("image", "inspect", "--format", _FORMAT, "--", reference), deadline))
        if (pinned.image_id != plan.local_image_id or reference not in pinned.digests
                or pinned.declared_version != plan.declared_version):
            raise ScannerExecutionError("scanner image metadata changed")
        _verify_yaml(plan, params["configuration_digest"])
        stage, cleanup = "create", "uncertain"
        identity = plan.policy.execution_identity
        if identity is None:
            raise ScannerExecutionError("scanner execution identity unavailable")
        identifier = runtime.command(
            create_offline_arguments(plan, name, identity), deadline
        ).decode("ascii").strip()
        if re.fullmatch(_CONTAINER_ID, identifier) is None or not identifier.strip("0"):
            raise ScannerExecutionError("invalid created container identity")
        container_id = identifier
        stage = "verify_container"
        observed = runtime.command((
            "container", "inspect", "--format", "{{.Image}}\t{{.Config.User}}",
            "--", container_id,
        ), deadline).decode("ascii").strip().split("\t")
        if len(observed) != 2 or observed[0] != plan.local_image_id:
            raise ScannerExecutionError("created container image mismatch")
        verify_configured_user(identity, observed[1])
        _verify_yaml(plan, params["configuration_digest"])
        stage = "start"
        runtime.command(("container", "start", "--", container_id), deadline)
        stage = "wait"
        status = runtime.command(("container", "wait", "--", container_id), deadline).decode("ascii").strip()
        if re.fullmatch(r"0|[1-9][0-9]{0,2}", status) is None or int(status) > 255:
            raise ScannerExecutionError("invalid raw container exit evidence")
        exit_code, stage = int(status), "exited"
    except InvocationTimeout:
        timed_out = True
    except (ApplicationError, OSError, ValueError, TypeError):
        pass
    finally:
        if container_id is not None:
            try:
                runtime.command(("container", "rm", "--force", "--volumes", "--", container_id),
                                time.monotonic() + CLEANUP_SECONDS)
                cleanup = "confirmed"
            except (ApplicationError, OSError, ValueError, TypeError):
                cleanup = "uncertain"
    if cleanup in ("confirmed", "not_attempted"):
        try:
            _verify_yaml(plan, params["configuration_digest"])
            unchanged = True
        except (ApplicationError, OSError, ValueError, TypeError):
            unchanged = False
    reports = _report_state(plan.reports) if cleanup in ("confirmed", "not_attempted") else "unobserved"
    return RawScanEvidence(stage, exit_code, timed_out, cleanup, name, container_id, reports, unchanged)


def _write_evidence(plan: ScanPlan, request: dict, evidence: RawScanEvidence, *,
                    intelligence: dict | None = None) -> None:
    """Write one protected raw record outside the scanner-mounted report tree.

    The caller owns exclusive stable output-root ancestry. Exclusive
    no-follow creation prevents replacing a prior record. Interruption may
    leave an incomplete record; the reader must validate before trusting it.
    This is transient workspace evidence, not a durable generation manifest.
    The separately supervised profile adds version-two selected/observed
    intelligence and exact independent observation records; legacy raw
    evidence retains its original closed version-one representation.
    """
    private_directory(plan.output)
    record = {"schema_version": 1,
              "request_id": request["request_id"], "instance_id": request["instance_id"],
              "identity": {key: request["parameters"][key] for key in
                           ("project_id", "generation_id", "revision", "configuration_digest")},
              "repository_digest": plan.repository_digest, "local_image_id": plan.local_image_id,
              "declared_version": plan.declared_version,
              "execution_identity": asdict(plan.policy.execution_identity),
              "report_path": REPORT_NAME,
              "process": asdict(evidence)}
    if intelligence is not None:
        record.update(schema_version=2, offline_intelligence=intelligence)
    guard_nonsecret_json(record)
    data = json.dumps(record, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    descriptor = os.open(plan.output / RAW_EVIDENCE_NAME,
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def execute_request(document: bytes, environment: Mapping[str, str], *,
                    runtime_factory: Callable = DockerScanRuntime, clock=None) -> tuple[bytes, int]:
    """Execute one validated scan and return a conservative correlated response.

    Retain raw evidence separately before attempting ADR-106 classification.
    Only after an observed exit, confirmed removal and unchanged central
    configuration may the classifier inspect native report files. Preserve
    failure/null when required metadata or safe evidence is unavailable.

    :param document: Complete bounded request bytes.
    :param environment: Explicit plugin environment; scanner credential is prohibited.
    :param runtime_factory: Trusted local-runtime construction collaborator.
    :param clock: Optional trusted UTC clock for offline fixture verification.
    :returns: Validated correlated response and outcome-consistent exit status.
    """
    request = parse_observation_request(document)
    shared = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    code = "invalid_request"
    outcome, result = "failure", None
    try:
        guard_nonsecret_json(request)
        if request["operation"] == "scan":
            if "NOCTIS_CREDENTIAL" in environment:
                code = "unauthorized"
            else:
                code = "invalid_configuration"
                plan = prepare_scan(request)
                runtime = runtime_factory(plan.executable, plan.socket, plan.config_directory)
                code = "operation_failed"
                intelligence = None
                if "offline_handoff" in request["configuration"]:
                    from noctis_lorica.adapters.megalinter_supervised import execute_supervised_raw
                    from noctis_lorica.consumer_evidence import _now
                    evidence, intelligence = execute_supervised_raw(
                        plan, request, document, runtime, clock=_now if clock is None else clock)
                else:
                    evidence = execute_raw(plan, request, runtime)
                _write_evidence(plan, request, evidence, intelligence=intelligence)
                if (evidence.stage == "exited" and evidence.cleanup == "confirmed"
                        and not evidence.timed_out and evidence.configuration_unchanged is True):
                    code = "incomplete"
                    if evidence.report_state == "present":
                        params = request["parameters"]
                        coverage = classify_reports(plan.reports, params["expected_analyzers"])
                        execution = ("completed" if evidence.exit_code == 0 and coverage.summary_completed
                                     else "failed")
                        candidate = {key: params[key] for key in ("project_id", "generation_id", "revision",
                                                                  "output_root", "configuration_digest")}
                        candidate.update(
                            tool={"name": "MegaLinter", "version": coverage.version,
                                  "image_digest": plan.repository_digest.removeprefix("sha256:")},
                            execution=execution, analyzers=list(coverage.analyzers),
                            artifacts=list(coverage.artifacts),
                        )
                        complete = execution == "completed" and all(
                            item["status"] == "complete" for item in coverage.analyzers)
                        outcome, result = ("success" if complete else "partial"), candidate
    except (ApplicationError, OSError, ValueError, TypeError):
        pass
    response = dict(shared, outcome=outcome, result=result,
                    errors=[] if outcome == "success" else [{"code": code, "retryable": False}])
    guard_nonsecret_json(response)
    data = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    parse_observation_response(data, request=document)
    return data, 0 if outcome == "success" else 1


def main() -> int:
    """Read one bounded request and emit only the correlated protocol response."""
    try:
        document = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        response, status = execute_request(document, os.environ)
        sys.stdout.buffer.write(response)
        return status
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
