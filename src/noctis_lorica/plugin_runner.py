"""Execute one trusted plugin attempt under the bounded Linux process contract.

The caller owns current authorization, trusted executable discovery, nonsecret
settings and workspace allocation.  This adapter checks request/context and
registry compatibility and recorded file identity, not remote authorization.
"""

import json
import os
import selectors
import signal
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

from noctis_lorica.credentials import (
    CREDENTIAL_ENVIRONMENT_NAME, CredentialGrant, CredentialProvider, OperationContext, build_child_environment,
)
from noctis_lorica.disclosure_guard import CredentialDisclosureError, guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_protocol import parse_forge_request, parse_forge_response
from noctis_lorica.page_coverage import PAGE_EVIDENCE_CAPABILITY
from noctis_lorica.observation_protocol import parse_observation_request, parse_observation_response
from noctis_lorica.plugin_protocol import (
    MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES, MAX_STDERR_BYTES, MAX_TIMEOUT_SECONDS,
    ProtocolCompatibilityError, ProtocolValidationError,
)
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.plugin_identity import PluginIdentityError, RunPluginIdentity


class InvocationError(ApplicationError):
    """Indicate an invalid or unsuccessful process transport attempt."""


class InvocationTimeout(InvocationError):
    """Indicate expiration of the process deadline."""


class InvocationOutputLimit(InvocationError):
    """Indicate an independently bounded output stream overflow."""


class InvocationCleanupError(InvocationError):
    """Indicate that process termination or reaping could not be established."""


class InvocationExitError(InvocationError):
    """Indicate abnormal exit or exit/outcome mismatch."""


class InvalidPluginResponseError(ProtocolValidationError):
    """Indicate malformed or inconsistent response evidence."""


class IncompatiblePluginResponseError(ProtocolCompatibilityError):
    """Indicate an unsupported response contract version."""


def _remaining(deadline: float) -> float:
    """Return the remaining monotonic process budget or fail.

    :param deadline: Absolute monotonic deadline.
    :returns: Remaining positive seconds.
    :raises InvocationTimeout: Deadline expired.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise InvocationTimeout("plugin process deadline exceeded")
    return remaining


def _exchange(process: subprocess.Popen, request: bytes, deadline: float,
              stdout_limit: int, stderr_limit: int) -> bytes:
    """Exchange bounded bytes concurrently without retaining stderr content.

    :param process: Direct child with three unbuffered pipes.
    :param request: Validated serialized request.
    :param deadline: Monotonic deadline for I/O and normal exit.
    :param stdout_limit: Maximum response bytes.
    :param stderr_limit: Maximum diagnostic bytes.
    :returns: Complete response after all three pipes close.
    :raises InvocationError: Pipe failure, timeout or overflow.
    """
    output = bytearray()
    stderr_count = offset = 0
    with selectors.DefaultSelector() as selector:
        for stream, event, label in ((process.stdin, selectors.EVENT_WRITE, "stdin"),
                                     (process.stdout, selectors.EVENT_READ, "stdout"),
                                     (process.stderr, selectors.EVENT_READ, "stderr")):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, event, label)
        while selector.get_map():
            for key, _ in selector.select(_remaining(deadline)):
                _remaining(deadline)
                stream, label = key.fileobj, key.data
                try:
                    if label == "stdin":
                        offset += os.write(key.fd, request[offset:offset + 65536])
                        finished = offset == len(request)
                    else:
                        used, limit = (len(output), stdout_limit) if label == "stdout" else (stderr_count, stderr_limit)
                        chunk = os.read(key.fd, min(65536, limit - used + 1))
                        if used + len(chunk) > limit:
                            raise InvocationOutputLimit("plugin output limit exceeded")
                        if label == "stdout":
                            output.extend(chunk)
                        else:
                            stderr_count += len(chunk)
                        finished = not chunk
                except BlockingIOError:
                    continue
                except OSError:
                    raise InvocationError("plugin pipe transport failed") from None
                if finished:
                    selector.unregister(stream)
                    stream.close()
    # Do not reap the leader yet: its PID must remain reserved while cleaning
    # up the process group, even if descendants closed their inherited pipes.
    while os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
        time.sleep(min(0.01, _remaining(deadline)))
    _remaining(deadline)
    return bytes(output)


def _cleanup(process: subprocess.Popen) -> int:
    """Kill the original process group and reap its direct child.

    The caller must reserve child reaping to this adapter (normal SIGCHLD
    disposition, no competing waiters).  Verify ownership before signaling
    the group.  Descendants which escape the group cannot be guaranteed
    terminated; this is not a sandbox.

    :param process: Owned direct child, with a dedicated session.
    :returns: Direct child's exit status.
    :raises InvocationCleanupError: Group signaling or reaping failed.
    """
    failed = False
    try:
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except OSError:
        # Lost ownership: do not signal a possibly reused process group.
        failed = True
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            failed = True
            try:
                process.kill()
            except OSError:
                pass
    for stream in (process.stdin, process.stdout, process.stderr):
        try:
            stream.close()
        except OSError:
            failed = True
    try:
        status = process.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        raise InvocationCleanupError("plugin child cleanup failed") from None
    if failed:
        raise InvocationCleanupError("plugin child cleanup failed")
    return status


def _check_context(request: dict, context: OperationContext) -> None:
    """Require request identity to match the already authorized operation scope.

    :param request: Validated operation-specific request.
    :param context: Trusted application authorization context.
    :raises InvocationError: Scope mismatch.
    """
    if any(request[key] != getattr(context, key) for key in ("instance_id", "operation", "request_id")):
        raise InvocationError("plugin request context mismatch")
    params = request["parameters"]
    if context.kind == "forge":
        fields = {**params["scope"], "native_id": params.get("native_id")}
    else:
        fields = {key: params[key] for key in ("project_id", "generation_id")}
        if context.kind == "consumer":
            fields.update({key: params[key] for key in ("scanner_instance_id", "analyzer_id")})
    if any(value != getattr(context, key) for key, value in fields.items()):
        raise InvocationError("plugin request scope mismatch")


def invoke_plugin(
    registry: PluginRegistry, context: OperationContext, request: dict, *,
    run_identity: RunPluginIdentity, working_directory: Path, nonsecret: Mapping[str, str], timeout_seconds: int,
    stdout_limit: int = MAX_RESPONSE_BYTES, stderr_limit: int = MAX_STDERR_BYTES,
    credential_id: str | None = None, grant: CredentialGrant | None = None,
    provider: CredentialProvider | None = None,
) -> dict[str, object]:
    """Execute the selected capability directly and validate its response.

    The trusted caller authorizes the entire request, including fields not in
    the scope record, and supplies a trusted registry and working directory.
    No process is launched before request, selection and environment checks.
    Reserve direct-child reaping to this adapter; concurrent external waits
    or automatic SIGCHLD reaping are unsupported.
    Reject recognized credential-shaped metadata before launch and before
    returning a response; compare the selected current credential as well.
    Return validated but sensitive response data, not proof of remote effects.
    A valid partial or failure response remains an unsuccessful operation.

    :param registry: Deployment's trusted validated registry snapshot.
    :param context: Current independently authorized attempt context.
    :param request: Nonsecret JSON request object.
    :param run_identity: Previously resolved or verified resumed run identity.
    :param working_directory: Explicit trusted absolute control-plane directory.
    :param nonsecret: Explicit permitted nonsecret environment values.
    :param timeout_seconds: Positive process wall-clock budget within protocol ceiling.
    :param stdout_limit: Positive response byte ceiling within protocol maximum.
    :param stderr_limit: Positive diagnostic byte ceiling within protocol maximum.
    :param credential_id: Configured reference for authenticated work.
    :param grant: Matching independently authorized credential grant.
    :param provider: Trusted injected credential resolver.
    :returns: Correlated operation-validated response, including declared outcome.
    :raises InvocationError: Invalid limits, scope, transport, exit or cleanup.
    :raises ApplicationError: Invalid protocol, selection or credential boundary.
    """
    if type(context) is not OperationContext or context.operation == "provision":
        raise InvocationError("invalid plugin invocation context")
    for value, maximum in ((timeout_seconds, MAX_TIMEOUT_SECONDS),
                           (stdout_limit, MAX_RESPONSE_BYTES), (stderr_limit, MAX_STDERR_BYTES)):
        if type(value) is not int or not 1 <= value <= maximum:
            raise InvocationError("invalid plugin invocation limit")
    if (not isinstance(working_directory, Path) or working_directory.anchor != "/"
            or working_directory == Path("/") or ".." in working_directory.parts
            or "\x00" in str(working_directory)):
        raise InvocationError("invalid plugin working directory")
    try:
        raw = json.dumps(request, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError):
        raise ProtocolValidationError("invalid plugin request serialization") from None
    if len(raw) > MAX_REQUEST_BYTES:
        raise ProtocolValidationError("plugin request size exceeded")
    request_parser, response_parser = ((parse_forge_request, parse_forge_response)
                                       if context.kind == "forge" else
                                       (parse_observation_request, parse_observation_response))
    decoded = request_parser(raw)
    _check_context(decoded, context)
    try:
        guard_nonsecret_json(decoded)
    except CredentialDisclosureError:
        raise ProtocolValidationError("plugin request credential disclosure guard rejected data") from None
    capabilities = (context.operation,)
    if context.kind == "forge" and "coverage_detail" in decoded["parameters"]:
        capabilities += (PAGE_EVIDENCE_CAPABILITY,)
    selected = registry.select(context.instance_id, kind=context.kind,
                               required_capabilities=capabilities)
    executable = selected.registration.executable_path
    if (not isinstance(executable, Path) or executable.anchor != "/"
            or ".." in executable.parts or "\x00" in str(executable)):
        raise InvocationError("invalid selected executable path")
    if type(run_identity) is not RunPluginIdentity:
        raise PluginIdentityError("missing resolved run plugin identity")
    run_identity.verify(selected, deployment_id=context.deployment_id)
    environment = build_child_environment(context, nonsecret=nonsecret,
                                          credential_id=credential_id, grant=grant, provider=provider)
    known = ()
    if context.kind != "scanner":
        known = (environment[CREDENTIAL_ENVIRONMENT_NAME],)
        try:
            guard_nonsecret_json(decoded, known_credentials=known)
        except CredentialDisclosureError:
            raise ProtocolValidationError("plugin request credential disclosure guard rejected data") from None
        run_identity.verify(selected, deployment_id=context.deployment_id)
    deadline = time.monotonic() + timeout_seconds
    try:
        process = subprocess.Popen([str(executable)], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   cwd=working_directory, env=environment, shell=False,
                                   bufsize=0, close_fds=True, start_new_session=True)
    except (OSError, ValueError):
        raise InvocationError("plugin process launch failed") from None
    try:
        try:
            output = _exchange(process, raw, deadline, stdout_limit, stderr_limit)
        except OSError:
            raise InvocationError("plugin process transport failed") from None
    finally:
        status = _cleanup(process)
    if status not in (0, 1):
        raise InvocationExitError("unexpected plugin exit status")
    try:
        response = response_parser(output, request=raw)
        guard_nonsecret_json(response, known_credentials=known)
    except ProtocolCompatibilityError:
        raise IncompatiblePluginResponseError("incompatible plugin response") from None
    except (ProtocolValidationError, CredentialDisclosureError):
        raise InvalidPluginResponseError("invalid plugin response") from None
    if status != (0 if response["outcome"] == "success" else 1):
        raise InvocationExitError("plugin exit outcome mismatch")
    return response
