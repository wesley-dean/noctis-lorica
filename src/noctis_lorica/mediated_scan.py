"""Restrict one independently selected ADR-175 scanner attempt.

This foundation has no listener, daemon selection, observation publisher
or privileged entry point. The future supervisor must independently pin
the exact request, establish actual durable intent and stable sources,
and enforce a deadline even when this synchronous dispatcher is blocked.
"""

import math
import stat
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from noctis_lorica.adapters import megalinter_intelligence as offline
from noctis_lorica.adapters.megalinter_configuration import parse_megalinter_settings
from noctis_lorica.adapters.megalinter_identity import _FORMAT, parse_image_observation
from noctis_lorica.adapters.megalinter_scanner import CLEANUP_SECONDS, ScanPlan, _SETTINGS
from noctis_lorica.consumer_evidence import _now, _time
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.errors import ApplicationError
from noctis_lorica.local_supervision import (
    _command, _document, _hex, _remaining, _result, _root_identity, _root_read, parse_request, parse_session,
)
from noctis_lorica.observation_protocol import parse_observation_request
from noctis_lorica.offline_scan_handoff import OfflineScanHandoff
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.scanner_execution_identity import parse_execution_identity
from noctis_lorica.storage_preflight import _root_path


class MediatedScanError(ApplicationError):
    """Indicate a denied or unresolved mediated scanner operation."""


def _reject():
    """Reject without disclosing candidate input or privileged command output."""
    raise MediatedScanError("restricted scanner operation denied or unresolved")


def _path(value):
    """Validate an exact absolute path for lexical role checks only."""
    if type(value) is not str:
        _reject()
    return _root_path(value)


def _overlap(left, right):
    """Check lexical overlap; independent stable-source protection is required."""
    return left.is_relative_to(right) or right.is_relative_to(left)


@dataclass(frozen=True, slots=True, repr=False)
class MediatedAttempt:
    """Retain the separately selected exact request and fixed launch roles.

    The request and its pin come from the independent supervisor's
    protected selection, never from a socket client's path or digest.
    The durable started checkpoint and installed deployment are checked
    by the mandatory independent control collaborator at admission and
    every operation; this value is not itself an execution grant.
    """

    session: bytes
    document: bytes
    request_path: Path
    binding: bytes
    plan: ScanPlan
    analyzers: tuple[str, ...]
    stage: Path
    authority: OfflineScanHandoff

    @property
    def name(self):
        """Derive the only permitted container name from actual selected intent."""
        return "noctis-scan-" + _document(self.binding)["generation"]["generation_id"]

    @property
    def mounts(self):
        """Return immutable fixed source/destination/write roles, not fencing."""
        return tuple(offline._mount_roles(self.plan, self.analyzers, self.stage))

    def current(self, *, clock):
        """Corroborate retained exact bytes and current administrative authority."""
        parse_session(self.session, clock=clock)
        return _root_read(self.request_path) == self.document and self.authority.current() is True


def load_mediated_attempt(session, request_path, request_sha256, *, clock=_now):
    """Load the root-selected request and corroborate the existing phase pin.

    The supervisor selects the request path and exact digest independently
    after reconstructing the authorized started intent. Never use a
    candidate-supplied path here. The same raw request digest travels in
    ADR-176 messages. This parser performs no workspace reads as root.
    The existing handoff reads only the independently selected authority
    and evidence paths from the protected request. Actual installed
    deployment, checkpoint and workspace ownership remain mandatory
    independent controls.

    :param session: Exact independently selected canonical session bytes.
    :param request_path: Independently selected protected request file.
    :param request_sha256: Independently retained exact raw request digest.
    :param clock: Current UTC clock collaborator.
    :returns: Immutable checked attempt, not authority to execute.
    """
    try:
        selected = parse_session(session, clock=clock)
        path = _root_path(request_path)
        _hex(request_sha256)
        document = _root_read(path)
        if _hash(document) != request_sha256:
            _reject()
        request = parse_observation_request(document)
        config, params = request["configuration"], request["parameters"]
        handoff = config["offline_handoff"]
        if (request["operation"] != "scan" or set(config) != _SETTINGS | {"offline_handoff"}
                or handoff["scope"] != selected["scope"]
                or handoff["authority_sha256"] != selected["authority_sha256"]
                or handoff["supervision_directory"] != selected["record_directory"]
                or request["instance_id"] != selected["scanner_instance_id"]):
            _reject()
        policy = parse_megalinter_settings(config["policy"])
        identity = parse_execution_identity(selected["execution_identity"])
        if (policy.execution_identity != identity or policy.prepared_intelligence is None
                or policy.image + "@" + config["repository_digest"] != selected["image_reference"]
                or config["local_image_id"] != selected["local_image_id"]
                or (policy.digest is not None and policy.digest != config["repository_digest"])):
            _reject()
        source, output = _path(params["source_workspace"]), _path(params["output_root"])
        storage, workspace = _path(config["storage_root"]), _path(config["workspace_root"])
        yaml = _path(policy.config_path)
        stage = source.parent / offline._STAGE
        if (source.parent != output.parent or _overlap(source, output)
                or source.parent == workspace or not source.parent.is_relative_to(workspace)
                or _overlap(storage, workspace) or _overlap(yaml, workspace)
                or _overlap(yaml, storage) or _overlap(stage, source) or _overlap(stage, output)):
            _reject()
        runtime = config["runtime"]
        if type(runtime) is not dict or set(runtime) != {"executable", "socket", "config_directory"}:
            _reject()
        endpoints = tuple(_path(runtime[key]) for key in ("executable", "socket", "config_directory"))
        excluded = config["excluded_roots"]
        if type(excluded) is not list or len(excluded) > 1024:
            _reject()
        exclusions = tuple(str(_path(item)) for item in excluded)
        if any(_overlap(endpoint, root) for endpoint in endpoints for root in (storage, workspace)):
            _reject()
        timeout = config["timeout_seconds"]
        if type(timeout) is not int or not 1 <= timeout <= 86400:
            _reject()
        analyzers = tuple(params["expected_analyzers"])
        if (not analyzers or len(set(analyzers)) != len(analyzers)
                or any(item not in offline._VERSIONS for item in analyzers)):
            _reject()
        generation = GenerationIdentity(selected["scope"]["deployment_id"], selected["scope"]["run_id"],
                                        params["project_id"], request["instance_id"], params["generation_id"])
        binding = {"generation": asdict(generation), "attempt_id": handoff["attempt_id"],
                   "workspace": str(source.parent), "request_sha256": request_sha256}
        _command("create", {"attempt": binding, "container_id": None}, selected)
        plan = ScanPlan(policy, config["repository_digest"], config["local_image_id"],
                        config["declared_version"], source, output, storage, workspace,
                        exclusions, *endpoints, timeout)
        # The root-selected file is the trusted source of all authority paths.
        # The existing child validator checks exact administrative inputs.
        _root_identity(_path(handoff["authority_path"]), stat.S_ISREG)
        _root_identity(_path(handoff["evidence_directory"]), stat.S_ISDIR)
        _root_identity(_path(handoff["supervision_directory"]), stat.S_ISDIR)
        authority = OfflineScanHandoff(document, clock=clock)
        if (authority.current() is not True
                or authority._query("offline_prepare", None, None)["supervisor_id"] != selected["supervisor_id"]):
            _reject()
        # Reject invalid mount-option syntax before any effect.
        offline._fixed_offline_vector(plan, "noctis-scan-" + generation.generation_id, analyzers, stage)
        return MediatedAttempt(session, document, path, _canonical(binding), plan, analyzers, stage, authority)
    except (ApplicationError, OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError):
        _reject()


class RestrictedScan:
    """Serial effect state machine for one independently admitted attempt.

    The daemon collaborator is selected only by trusted supervisor
    composition, not by wire parameters. It receives fixed argument
    vectors and an absolute deadline. The required control collaborator
    independently verifies the actual started intent and claim-specific
    conditions, including stable mount sources, on each call. Returning
    true without establishing those facts is a contract violation.

    No production control implementation is supplied here. The future
    supervisor must independently enforce the whole-session deadline
    and stop even while a client or daemon command is blocked.
    """

    def __init__(self, attempt, *, daemon, control, deadline, clock=_now):
        """Select one attempt and mandatory independently controlled ports.

        :param attempt: Independently loaded immutable MediatedAttempt.
        :param daemon: Trusted fixed-command collaborator.
        :param control: Independent claim validator receiving claim, attempt,
            container ID, mount digest and absolute deadline.
        :param deadline: Independently imposed absolute monotonic deadline.
        :param clock: Current UTC clock collaborator.
        """
        if (type(attempt) is not MediatedAttempt or not callable(daemon)
                or not callable(control) or not callable(clock)
                or type(deadline) not in (int, float) or not math.isfinite(deadline)):
            _reject()
        _remaining(deadline)
        self.attempt = attempt
        self._daemon, self._control, self._clock = daemon, control, clock
        self._deadline = min(deadline, time.monotonic() + attempt.plan.timeout_seconds)
        self._lock = threading.Lock()
        self._seen = set()
        self._state = "selected"
        self._container = None
        self._mounts_sha256 = None
        self._identity_verified = False
        self._image_verified = False
        self._volumes_verified = False
        self._prepared = False
        self._launch = False
        self._failed = False
        self._cleanup_attempted = False

    @property
    def state(self):
        """Expose conservative lifecycle state for independent reconciliation."""
        return self._state

    @property
    def container_id(self):
        """Return only the positively identified full daemon-returned ID."""
        return self._container

    def _budget(self, deadline):
        """Bound each normal operation by attempt, session and authority expiry."""
        if type(deadline) not in (int, float) or not math.isfinite(deadline):
            _reject()
        selection = parse_session(self.attempt.session, clock=self._clock)
        end = min(_time(selection["expires_at"]), self.attempt.authority.valid_until)
        bounded = min(deadline, self._deadline,
                      time.monotonic() + (end - self._clock()).total_seconds())
        _remaining(bounded)
        return bounded

    def _establish(self, claim, deadline):
        """Require actual independent controls before a normal effect or observation."""
        _remaining(deadline)
        if (self._failed or self.attempt.current(clock=self._clock) is not True
                or self._control(claim, self.attempt, self._container, self._mounts_sha256,
                                 deadline) is not True):
            _reject()
        _remaining(deadline)

    def _invoke(self, arguments, deadline):
        """Execute a trusted fixed operation and accept only bounded raw bytes."""
        _remaining(deadline)
        result = self._daemon(arguments, deadline)
        _remaining(deadline)
        if type(result) is not bytes or len(result) > 1024 * 1024:
            _reject()
        return result

    def _image(self, deadline):
        """Verify actual selected image identity and declared label."""
        plan = self.attempt.plan
        reference = plan.policy.image + "@" + plan.repository_digest
        raw = self._invoke(("image", "inspect", "--format", _FORMAT, "--", reference), deadline)
        actual = parse_image_observation(raw)
        if (actual.image_id != plan.local_image_id or reference not in actual.digests
                or actual.declared_version != plan.declared_version):
            _reject()
        self._image_verified = True
        return _document(_canonical({"Id": actual.image_id, "RepoTags": list(actual.tags),
                                     "RepoDigests": list(actual.digests), "Version": actual.declared_version}))

    def _volumes(self, deadline):
        """Inspect actual selected image volumes and reject every declared volume."""
        plan = self.attempt.plan
        reference = plan.policy.image + "@" + plan.repository_digest
        raw = self._invoke(("image", "inspect", "--format", offline.IMAGE_VOLUMES_FORMAT,
                            "--", reference), deadline)
        offline.verify_image_volumes(raw)
        self._volumes_verified = True
        return _decode(raw)

    def _inspect_identity(self, deadline):
        """Corroborate configured image and exact numeric user before launch."""
        raw = self._invoke(("container", "inspect", "--format", "{{.Image}}\t{{.Config.User}}",
                            "--", self._container), deadline)
        actual = raw.decode("ascii").strip().split("\t")
        plan = self.attempt.plan
        if actual != [plan.local_image_id, plan.policy.execution_identity.docker_user]:
            _reject()
        self._identity_verified = True
        return {"image_id": actual[0], "user": actual[1]}

    def _inspect_mounts(self, deadline):
        """Check actual mount projection against the independently fixed roles."""
        raw = self._invoke(("container", "inspect", "--format", offline.CONTAINER_MOUNTS_FORMAT,
                            "--", self._container), deadline)
        offline._verify_mount_projection(raw, self.attempt.mounts)
        value = _decode(raw)
        digest = _hash(_canonical(value))
        if self._mounts_sha256 is not None and digest != self._mounts_sha256:
            _reject()
        self._mounts_sha256 = digest
        return value

    def _cleanup_locked(self, deadline):
        """Perform one bounded exact-ID cleanup without granting new work.

        The cleanup control independently establishes the retained actual
        container identity and authority to remove that resource even
        after normal admission is withdrawn. No blind cleanup or retry.
        """
        if self._container is None or self._cleanup_attempted:
            _reject()
        if type(deadline) not in (int, float) or not math.isfinite(deadline):
            _reject()
        bounded = min(deadline, time.monotonic() + CLEANUP_SECONDS)
        _remaining(bounded)
        if self._control("cleanup", self.attempt, self._container, self._mounts_sha256, bounded) is not True:
            _reject()
        self._cleanup_attempted = True
        self._state = "unresolved"
        result = self._invoke(("container", "rm", "--force", "--volumes", "--", self._container), bounded)
        # Docker returns the removed full ID for the full-ID selector.
        if result.decode("ascii").strip() != self._container:
            _reject()
        self._state = "removed"
        return self._container

    def cleanup(self, deadline):
        """Allow independent exact-ID cleanup after ordinary authority loss.

        A busy dispatcher is not a stop mechanism. The privileged session
        must enforce cancellation independently and reconcile uncertain
        effects before calling cleanup; it must never wait indefinitely.
        """
        if not self._lock.acquire(blocking=False):
            _reject()
        try:
            return self._cleanup_locked(deadline)
        except (ApplicationError, OSError, ValueError, TypeError, RuntimeError):
            _reject()
        finally:
            self._lock.release()

    def _observe(self, query, deadline):
        """Gate exact child stage observations without issuing any record."""
        claim = query["claim"]
        if claim == "offline_prepare":
            if self._state != "selected" or not self._volumes_verified:
                _reject()
            expected = self.attempt.authority._query(claim, None, None)
        elif claim == "offline_launch":
            if self._state != "created" or not self._identity_verified or self._mounts_sha256 is None:
                _reject()
            expected = self.attempt.authority._query(claim, self._container, self._mounts_sha256)
        elif claim == "offline_quiescent":
            if self._state != "removed" or not self._launch or self._mounts_sha256 is None:
                _reject()
            expected = self.attempt.authority._query(claim, self._container, self._mounts_sha256)
        else:
            _reject()
        if _canonical(query) != _canonical(expected):
            _reject()
        self._establish(claim, deadline)
        if claim == "offline_prepare":
            self._prepared = True
        elif claim == "offline_launch":
            self._launch = True
        # The independently controlled producer must publish the exact
        # current record before acknowledging. None is not a wire result.
        return None

    def _execute(self, operation, deadline):
        """Dispatch only the eight independently selected fixed operations."""
        if operation == "image_identity":
            return self._image(deadline)
        if operation == "image_volumes" and self._state == "selected" and self._image_verified:
            return self._volumes(deadline)
        if operation == "create" and self._state == "selected" and self._prepared:
            self._image(deadline)
            self._volumes(deadline)
            self._establish("create", deadline)
            vector = offline._fixed_offline_vector(self.attempt.plan, self.attempt.name,
                                                   self.attempt.analyzers, self.attempt.stage)
            self._state = "unresolved"
            identifier = self._invoke(vector, deadline).decode("ascii").strip()
            _hex(identifier)
            self._container = identifier
            self._state = "created"
            return identifier
        if operation == "inspect_identity" and self._state == "created":
            return self._inspect_identity(deadline)
        if operation == "inspect_mounts" and self._state == "created":
            return self._inspect_mounts(deadline)
        if operation == "start" and self._state == "created" and self._launch:
            self._inspect_identity(deadline)
            self._inspect_mounts(deadline)
            self._establish("offline_launch", deadline)
            self._establish("start", deadline)
            self._state = "unresolved"
            result = self._invoke(("container", "start", "--", self._container), deadline)
            if result.decode("ascii").strip() != self._container:
                _reject()
            self._state = "started"
            return self._container
        if operation == "wait" and self._state == "started":
            raw = self._invoke(("container", "wait", "--", self._container), deadline)
            value = raw.decode("ascii").strip()
            if value not in {str(code) for code in range(256)}:
                _reject()
            self._state = "exited"
            return int(value)
        _reject()

    def dispatch(self, raw, deadline):
        """Validate one exact wire request and admit at most one operation.

        The session server must authenticate peers, provide bounded framing,
        validate and publish observations, and preserve the independent
        deadline. Parent non-stage claims are handled by that supervisor,
        not this restricted scanner dispatcher.
        """
        if not self._lock.acquire(blocking=False):
            _reject()
        try:
            request = parse_request(raw, self.attempt.session, clock=self._clock)
            operation, parameters = request["operation"], request["parameters"]
            identifier = request["request_id"]
            if identifier in self._seen or len(self._seen) >= 100000:
                _reject()
            self._seen.add(identifier)
            if operation != "observe":
                bound = parameters["attempt"]
                if bound is None:
                    if operation != "image_identity":
                        _reject()
                elif _canonical(bound) != self.attempt.binding:
                    _reject()
                if parameters["container_id"] is not None and parameters["container_id"] != self._container:
                    _reject()
            if operation == "remove":
                return self._cleanup_locked(deadline)
            bounded = self._budget(deadline)
            try:
                if operation == "observe":
                    return self._observe(parameters, bounded)
                self._establish(operation, bounded)
                result = self._execute(operation, bounded)
                selection = parse_session(self.attempt.session, clock=self._clock)
                _result(operation, result, parameters, selection)
                self._establish("after_" + operation, bounded)
                return result
            except (ApplicationError, OSError, ValueError, TypeError, RuntimeError, KeyError):
                self._failed = True
                _reject()
        except (ApplicationError, OSError, ValueError, TypeError, RuntimeError, KeyError):
            _reject()
        finally:
            self._lock.release()
