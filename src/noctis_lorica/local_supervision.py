"""Unprivileged ADR-175 local session wire boundary.

This module neither issues authority nor implements a privileged server.
The caller selects an independently pinned session; the future mediator
must independently validate actual intent and enforce every operation.
Historical file-mode readers remain unchanged.
"""

import math
import os
import re
import socket
import stat
import struct
import time
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from noctis_lorica.adapters.megalinter_identity import parse_image_observation
from noctis_lorica.consumer_evidence import _interval, _now
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.intelligence_selection import REFERENCE_IMAGE
from noctis_lorica.phase_authority import PhaseScope
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.scanner_execution_identity import parse_execution_identity
from noctis_lorica.storage_preflight import _root_path

MAX_FRAME_BYTES = 1024 * 1024
MAX_RECORD_BYTES = 65536
OBSERVATION_SECONDS = 30
_SELECTION = {"schema_version", "session_id", "scope", "authority_sha256",
              "supervisor_id", "execution_identity", "socket_path", "record_directory",
              "image_reference", "local_image_id", "scanner_instance_id",
              "issued_at", "expires_at"}
_REQUEST = {"schema_version", "session_id", "selection_sha256", "request_id",
            "operation", "parameters"}
_RESPONSE = {"schema_version", "session_id", "selection_sha256", "request_id",
             "request_sha256", "outcome", "result"}
_PARENT = {"authority_sha256", "scope", "supervisor_id", "claim", "project_id",
           "generation", "attempt_id", "workspace", "related_generation", "execution_identity"}
_CHILD = {"authority_sha256", "scope", "supervisor_id", "claim", "generation",
          "attempt_id", "workspace", "request_sha256", "execution_identity",
          "intelligence_selection_sha256", "container_id", "mounts_sha256"}
_PARENT_CLAIMS = {"run_protection", "discovery_contained", "discovery_independence",
                  "candidate", "admission", "active", "quiescent", "contained",
                  "no_effect", "historical", "independent", "execution_identity",
                  "rescan_original"}
_CHILD_CLAIMS = {"offline_prepare", "offline_launch", "offline_quiescent"}
_COMMANDS = {"image_identity", "image_volumes", "create", "inspect_identity",
             "inspect_mounts", "start", "wait", "remove"}
_CONTAINER_OPERATIONS = _COMMANDS - {"image_identity", "image_volumes", "create"}


class LocalSupervisionError(ApplicationError):
    """Indicate an unavailable, denied or invalid local session exchange."""


def _reject():
    """Raise a fixed diagnostic without reflecting peer or request data."""
    raise LocalSupervisionError("local supervision exchange rejected")


def _object(value, fields):
    """Require the exact closed object members; reject coercion."""
    if type(value) is not dict or set(value) != fields:
        _reject()
    return value


def _version(value):
    """Require the integer version, never a Boolean or string."""
    if type(value) is not int or value != 1:
        _reject()


def _hex(value):
    """Validate a nonzero exact lowercase SHA-256 or full container ID."""
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None or not value.strip("0"):
        _reject()


def _image(value):
    """Require a complete Docker SHA-256 identifier."""
    if type(value) is not str or not value.startswith("sha256:"):
        _reject()
    _hex(value[7:])


def _document(raw, maximum=MAX_FRAME_BYTES):
    """Read one bounded canonical JSON document with the existing strict decoder.

    :param raw: Exact canonical ASCII JSON bytes, without framing.
    :param maximum: Maximum accepted document length.
    :returns: Strict decoded nonsecret JSON.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= maximum:
        _reject()
    value = _decode(raw)
    guard_nonsecret_json(value)
    if _canonical(value) != raw:
        _reject()
    return value


def parse_session(raw, *, clock=_now):
    """Validate the closed independently selected session document.

    This pure parser does not authenticate the source or the peer.
    The protected reader and runtime checks below remain mandatory.

    :param raw: Canonical session bytes.
    :param clock: Independently maintained UTC clock.
    :returns: Validated decoded session selection.
    """
    value = _object(_document(raw, MAX_RECORD_BYTES), _SELECTION)
    _version(value["schema_version"])
    _uuid(value["session_id"])
    _identifier(value["supervisor_id"])
    _identifier(value["scanner_instance_id"])
    _hex(value["authority_sha256"])
    scope = PhaseScope(**_object(value["scope"], {"deployment_id", "storage_id", "registry_id",
                                                  "run_id", "phase", "header_sha256"}))
    if scope.phase != "scan":
        _reject()
    parse_execution_identity(value["execution_identity"])
    reference = value["image_reference"]
    if type(reference) is not str or not reference.startswith(REFERENCE_IMAGE + "@"):
        _reject()
    _image(reference.split("@", 1)[1])
    _image(value["local_image_id"])
    endpoint = _root_path(value["socket_path"])
    records = _root_path(value["record_directory"])
    if (len(os.fsencode(endpoint)) > 107 or endpoint.is_relative_to(records)
            or records.is_relative_to(endpoint)):
        _reject()
    _interval(value["issued_at"], value["expires_at"], clock())
    return value


def _generation(value, selection, *, related=False):
    """Validate a generation against the selected deployment and scanner.

    Related original generations may belong to a different run for
    explicit rescan. The selected primary generation may not.
    """
    generation = GenerationIdentity(**_object(value, {"deployment_id", "run_id", "project_id",
                                                       "scanner_instance_id", "generation_id"}))
    scope = selection["scope"]
    if (generation.deployment_id != scope["deployment_id"]
            or generation.scanner_instance_id != selection["scanner_instance_id"]
            or (not related and generation.run_id != scope["run_id"])):
        _reject()
    return generation


def _query(query, selection):
    """Check exact existing parent or child query membership and selection.

    The privileged producer must still validate claim applicability and
    actual independently established conditions for the durable attempt.
    """
    if type(query) is not dict:
        _reject()
    fields = set(query)
    child = fields == _CHILD
    if not child and fields != _PARENT:
        _reject()
    claim = query["claim"]
    if (type(claim) is not str or claim not in (_CHILD_CLAIMS if child else _PARENT_CLAIMS)
            or query["authority_sha256"] != selection["authority_sha256"]
            or query["scope"] != selection["scope"]
            or query["supervisor_id"] != selection["supervisor_id"]):
        _reject()
    generation = None if query["generation"] is None else _generation(query["generation"], selection)
    if query["attempt_id"] is not None:
        _uuid(query["attempt_id"])
    if query["workspace"] is not None:
        _root_path(query["workspace"])
    identity = query["execution_identity"]
    if child or claim == "execution_identity":
        if identity != selection["execution_identity"]:
            _reject()
        parse_execution_identity(identity)
    elif identity is not None:
        _reject()
    if child:
        if generation is None or query["attempt_id"] is None or query["workspace"] is None:
            _reject()
        _hex(query["request_sha256"])
        _hex(query["intelligence_selection_sha256"])
        if claim == "offline_prepare":
            if query["container_id"] is not None or query["mounts_sha256"] is not None:
                _reject()
        else:
            _hex(query["container_id"])
            _hex(query["mounts_sha256"])
    else:
        if query["project_id"] is not None:
            _uuid(query["project_id"])
        if generation is not None and generation.project_id != query["project_id"]:
            _reject()
        if query["related_generation"] is not None:
            _generation(query["related_generation"], selection, related=True)


def _command(operation, parameters, selection):
    """Check typed operation inputs without accepting CLI arguments.

    Session policy selects the image. Only parent image inspection may
    omit an attempt binding; all child operations bind exact wire request,
    actual generation, attempt and workspace. The mediator must derive
    the actual fixed command from independently selected intent.
    """
    _object(parameters, {"attempt", "container_id"})
    attempt = parameters["attempt"]
    if attempt is None:
        if operation != "image_identity":
            _reject()
    else:
        _object(attempt, {"generation", "attempt_id", "workspace", "request_sha256"})
        _generation(attempt["generation"], selection)
        _uuid(attempt["attempt_id"])
        _root_path(attempt["workspace"])
        _hex(attempt["request_sha256"])
    if operation in _CONTAINER_OPERATIONS:
        _hex(parameters["container_id"])
    elif parameters["container_id"] is not None:
        _reject()


def parse_request(raw, selection_raw, *, clock=_now):
    """Validate one exact local wire request against selected session bytes.

    :param raw: Canonical unframed wire request.
    :param selection_raw: Independently selected canonical session document.
    :param clock: Current UTC clock collaborator.
    :returns: Validated request, not an authorization grant.
    """
    selection = parse_session(selection_raw, clock=clock)
    value = _object(_document(raw), _REQUEST)
    _version(value["schema_version"])
    _uuid(value["request_id"])
    if (value["session_id"] != selection["session_id"]
            or value["selection_sha256"] != _hash(selection_raw)):
        _reject()
    operation = value["operation"]
    if type(operation) is not str:
        _reject()
    if operation == "observe":
        _query(value["parameters"], selection)
    elif operation in _COMMANDS:
        _command(operation, value["parameters"], selection)
    else:
        _reject()
    return value


def _result(operation, result, parameters, selection):
    """Require operation-specific bounded results, not arbitrary stdout."""
    if operation == "observe":
        _object(result, {"record_sha256"})
        _hex(result["record_sha256"])
    elif operation == "image_identity":
        image = parse_image_observation(_canonical(result))
        if (image.image_id != selection["local_image_id"]
                or selection["image_reference"] not in image.digests):
            _reject()
    elif operation == "image_volumes":
        if result is not None and (type(result) is not dict or result):
            _reject()
    elif operation == "create":
        _hex(result)
    elif operation in {"start", "remove"}:
        if result != parameters["container_id"]:
            _reject()
    elif operation == "wait":
        if type(result) is not int or not 0 <= result <= 255:
            _reject()
    elif operation == "inspect_identity":
        _object(result, {"image_id", "user"})
        identity = parse_execution_identity(selection["execution_identity"])
        if result["image_id"] != selection["local_image_id"] or result["user"] != identity.docker_user:
            _reject()
    elif operation == "inspect_mounts":
        # Preserve exact canonical Docker Mounts projection for ADR-173.
        # Actual allowed mount roles are checked by the existing adapter
        # and independently by the future privileged mediator.
        if type(result) is not list or len(result) > 32 or len(_canonical(result)) > MAX_RECORD_BYTES:
            _reject()
        for row in result:
            if (type(row) is not dict or not {"Type", "Source", "Destination", "RW", "Propagation"} <= set(row)
                    or not set(row) <= {"Type", "Source", "Destination", "RW", "Propagation",
                                        "Mode", "Name", "Driver"}
                    or type(row["RW"]) is not bool
                    or any(type(v) is not str for k, v in row.items() if k != "RW")):
                _reject()


def parse_response(raw, request_raw, selection_raw, *, clock=_now):
    """Verify exact response correlation and typed result against a request.

    A denial has no result. A successful observation returns a digest
    only; the client independently reads the corresponding record.
    """
    request = parse_request(request_raw, selection_raw, clock=clock)
    selection = parse_session(selection_raw, clock=clock)
    value = _object(_document(raw), _RESPONSE)
    _version(value["schema_version"])
    if (any(value[key] != request[key] for key in ("session_id", "selection_sha256", "request_id"))
            or value["request_sha256"] != _hash(request_raw)):
        _reject()
    if value["outcome"] == "denied":
        if value["result"] is not None:
            _reject()
        return value
    if value["outcome"] != "success":
        _reject()
    _result(request["operation"], value["result"], request["parameters"], selection)
    return value


def _root_identity(path, kind):
    """Require root-owned nonwritable canonical ancestry and selected type.

    Root is trusted; this check is not a substitute for actual mount and
    ACL protection, independent daemon enforcement or privileged review.
    :returns: Selected device and inode, for replacement detection.
    """
    path = _root_path(path)
    for parent in reversed(path.parents):
        info = parent.lstat()
        if info.st_uid != 0 or info.st_mode & 0o022 or not stat.S_ISDIR(info.st_mode):
            _reject()
    info = path.lstat()
    if (info.st_uid != 0 or not kind(info.st_mode)
            or (not stat.S_ISSOCK(info.st_mode) and info.st_mode & 0o022)
            or (stat.S_ISSOCK(info.st_mode) and info.st_mode & 0o007)):
        _reject()
    return info.st_dev, info.st_ino


def _root_read(path):
    """Read bounded root-owned single-link data without following links."""
    before = _root_identity(path, stat.S_ISREG)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                or info.st_nlink != 1 or (info.st_dev, info.st_ino) != before
                or info.st_size > MAX_RECORD_BYTES):
            _reject()
        raw = stream.read(MAX_RECORD_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (len(raw) != info.st_size or len(raw) > MAX_RECORD_BYTES
                or (after.st_mtime_ns, after.st_ctime_ns, after.st_size)
                != (info.st_mtime_ns, info.st_ctime_ns, info.st_size)):
            _reject()
    if _root_identity(path, stat.S_ISREG) != before:
        _reject()
    return raw


def _remaining(deadline):
    """Return positive finite remaining monotonic time or fail closed."""
    remaining = deadline - time.monotonic()
    if not math.isfinite(remaining) or remaining <= 0:
        _reject()
    return remaining


def _receive(peer, size, deadline):
    """Read exactly the declared number of bytes under one absolute deadline."""
    data = bytearray()
    while len(data) < size:
        peer.settimeout(_remaining(deadline))
        chunk = peer.recv(size - len(data))
        if not chunk:
            _reject()
        data.extend(chunk)
    return bytes(data)


def exchange(endpoint, raw, deadline, *, peer_uid=0):
    """Exchange one framed message with an authenticated local Linux peer.

    The caller checks root-owned endpoint ancestry and independently
    selected session validity. Authenticate SO_PEERCRED before sending
    any request; one connection carries one request and one response,
    with EOF required after the response. Never reconnect or retry.

    :param endpoint: Selected filesystem Unix socket path.
    :param raw: Complete canonical request bytes.
    :param deadline: Absolute finite monotonic deadline.
    :param peer_uid: Expected peer UID; production client always uses root.
    :returns: Exact response bytes, still requiring schema validation.
    """
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_FRAME_BYTES:
        _reject()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(_remaining(deadline))
            peer.connect(str(endpoint))
            _, uid, _ = struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid != peer_uid:
                _reject()
            peer.settimeout(_remaining(deadline))
            peer.sendall(struct.pack("!I", len(raw)) + raw)
            peer.shutdown(socket.SHUT_WR)
            length, = struct.unpack("!I", _receive(peer, 4, deadline))
            if not 1 <= length <= MAX_FRAME_BYTES:
                _reject()
            response = _receive(peer, length, deadline)
            peer.settimeout(_remaining(deadline))
            if peer.recv(1):
                _reject()
            return response
    except (OSError, ValueError, OverflowError, struct.error):
        raise LocalSupervisionError("local supervision transport unavailable") from None


class LocalSessionClient:
    """Select a pinned independent local session without activating it.

    The executor is non-root and cannot publish session or observation
    records. Each exchange rereads the pinned selection and endpoint
    identity. The server independently enforces actual authority.
    """

    def __init__(self, selection_path, selection_sha256, *, clock=_now):
        """Read the exact protected session and verify local execution identity."""
        self._path = _root_path(selection_path)
        _hex(selection_sha256)
        self._pin = selection_sha256
        self._clock = clock
        try:
            self._raw = _root_read(self._path)
            if _hash(self._raw) != self._pin:
                _reject()
            value = parse_session(self._raw, clock=clock)
            identity = parse_execution_identity(value["execution_identity"])
            if (identity.uid, identity.gid) != (os.geteuid(), os.getegid()):
                _reject()
            self._endpoint = Path(value["socket_path"])
            self.directory = Path(value["record_directory"])
            self._socket_identity = _root_identity(self._endpoint, stat.S_ISSOCK)
            self._record_identity = _root_identity(self.directory, stat.S_ISDIR)
        except (ApplicationError, OSError, ValueError, TypeError, RuntimeError):
            _reject()

    def _current(self):
        """Check independent selection and protected root identities again."""
        if (_root_read(self._path) != self._raw
                or _root_identity(self._endpoint, stat.S_ISSOCK) != self._socket_identity
                or _root_identity(self.directory, stat.S_ISDIR) != self._record_identity):
            _reject()
        return parse_session(self._raw, clock=self._clock)

    def _call(self, operation, parameters, deadline):
        """Exchange a single correlated typed request within session validity."""
        try:
            value = self._current()
            _, end = _interval(value["issued_at"], value["expires_at"], self._clock())
            bounded = min(deadline, time.monotonic() + (end - self._clock()).total_seconds())
            _remaining(bounded)
            raw = _canonical({"schema_version": 1, "session_id": value["session_id"],
                              "selection_sha256": self._pin, "request_id": str(uuid4()),
                              "operation": operation, "parameters": parameters})
            parse_request(raw, self._raw, clock=self._clock)
            reply = exchange(self._endpoint, raw, bounded)
            response = parse_response(reply, raw, self._raw, clock=self._clock)
            self._current()
            _remaining(bounded)
            if response["outcome"] != "success":
                _reject()
            return response["result"]
        except (ApplicationError, OSError, ValueError, TypeError, KeyError, RuntimeError):
            _reject()

    def command(self, operation, *, attempt=None, container_id=None, deadline):
        """Request a fixed typed scanner operation, never arbitrary arguments."""
        if type(operation) is not str or operation not in _COMMANDS:
            _reject()
        return self._call(operation, {"attempt": attempt, "container_id": container_id}, deadline)

    def __call__(self, query):
        """Obtain a current exact independently published observation.

        The existing runtime must additionally validate claim-specific
        administrative authority and record applicability.
        """
        try:
            raw_query = _canonical(query)
            deadline = time.monotonic() + OBSERVATION_SECONDS
            ack = self._call("observe", _document(raw_query), deadline)
            record = self._record(raw_query, ack["record_sha256"], current=True)
            self._current()
            _remaining(deadline)
            return record
        except (ApplicationError, OSError, ValueError, TypeError, KeyError, RuntimeError):
            _reject()

    def _record(self, raw_query, digest, *, current):
        """Reread an exact protected record without contacting the producer."""
        query = _document(raw_query)
        selection = self._current()
        _query(query, selection)
        raw = _root_read(self.directory / (_hash(raw_query) + ".json"))
        if _hash(raw) != digest:
            _reject()
        value = _object(_document(raw, MAX_RECORD_BYTES),
                        {"schema_version", "query", "record_id", "observed_at", "expires_at", "established"})
        version = 2 if set(query) == _CHILD else 1
        if (type(value["schema_version"]) is not int or value["schema_version"] != version
                or value["established"] is not True or _canonical(value["query"]) != raw_query):
            _reject()
        _identifier(value["record_id"])
        if current:
            start, end = _interval(value["observed_at"], value["expires_at"], self._clock())
            _, session_end = _interval(selection["issued_at"], selection["expires_at"], self._clock())
            if end - start > timedelta(minutes=5) or end > session_end:
                _reject()
        self._current()
        return value

    def corroborate(self, query, proof, *, current):
        """Reread the exact retained record, never ask for a replacement.

        Historical-stage expiry and administrative authority are checked
        by the existing ADR-174 verifier; this method adds exact protected
        record correlation for the selected live session.
        """
        try:
            return self._record(_canonical(query), _hash(_canonical(proof)), current=current)
        except (ApplicationError, OSError, ValueError, TypeError, KeyError, RuntimeError):
            _reject()
