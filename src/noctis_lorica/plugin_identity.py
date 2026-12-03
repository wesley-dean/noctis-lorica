"""Capture and verify trusted run-scoped plugin installation identities.

Content identity is not code signing, provenance authentication or a race-free
execution mechanism.  The operator must keep installation roots protected
and prevent concurrent changes throughout the run.
"""

import hashlib
import json
import os
import re
import stat
from dataclasses import asdict, dataclass
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_discovery import _absolute, _check_executable, _directory, _regular
from noctis_lorica.plugin_manifest import MAX_MANIFEST_BYTES, parse_manifest
from noctis_lorica.plugin_registry import PluginRegistry, RegisteredInstance

MAX_EXECUTABLE_BYTES = 128 * 1024 * 1024


class PluginIdentityError(ApplicationError):
    """Indicate missing, invalid, changed or unverifiable run plugin identity."""


def _stamp(info: os.stat_result) -> tuple:
    """Describe one file observation for detecting changes during a read.

    :param info: Observed filesystem metadata.
    :returns: Transient file metadata; not durable content identity.
    """
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _fingerprint(directory: int, name: str, limit: int, *, retain: bool = False) -> tuple[str, int, bytes]:
    """Hash a protected file through a bounded no-follow descriptor read.

    :param directory: Trusted parent directory descriptor.
    :param name: Relative single-component file name.
    :param limit: Maximum number of bytes.
    :param retain: Whether to retain bytes for manifest parsing.
    :returns: SHA-256 hex digest, mode and optional retained bytes.
    :raises ApplicationError: Unsafe or changing file or exceeded limit.
    :raises OSError: Filesystem inspection failed.
    """
    before = os.stat(name, dir_fd=directory, follow_symlinks=False)
    _regular(before)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    descriptor = os.open(name, flags, dir_fd=directory)
    digest, total, data = hashlib.sha256(), 0, bytearray()
    with os.fdopen(descriptor, "rb") as stream:
        actual = os.fstat(stream.fileno())
        _regular(actual)
        if _stamp(before) != _stamp(actual) or actual.st_size > limit:
            raise PluginIdentityError("plugin identity read rejected")
        while chunk := stream.read(min(65536, limit - total + 1)):
            total += len(chunk)
            if total > limit:
                raise PluginIdentityError("plugin identity size limit exceeded")
            digest.update(chunk)
            if retain:
                data.extend(chunk)
        if (total != actual.st_size or _stamp(actual) != _stamp(os.fstat(stream.fileno()))
                or _stamp(actual) != _stamp(os.stat(name, dir_fd=directory, follow_symlinks=False))):
            raise PluginIdentityError("plugin identity changed during read")
    return digest.hexdigest(), stat.S_IMODE(actual.st_mode), bytes(data)


@dataclass(frozen=True, slots=True)
class InstanceIdentity:
    """Record the exact configured implementation and protected file contents."""

    instance_id: str
    plugin_id: str
    kind: str
    version: str
    contract_version: int
    required_capabilities: tuple[str, ...]
    manifest_path: str
    entrypoint: str
    manifest_sha256: str
    executable_sha256: str
    manifest_mode: int
    executable_mode: int


def _observe(selected: RegisteredInstance) -> InstanceIdentity:
    """Observe one selected installation and compare its manifest to the registry.

    :param selected: Validated configured registry instance.
    :returns: Fresh identity observation.
    :raises PluginIdentityError: Observation cannot be established safely.
    """
    registration, binding = selected.registration, selected.binding
    manifest = registration.manifest
    try:
        path = _absolute(registration.manifest_path)
        if (path.name != "plugin.json" or path.parent.parent == Path("/")
                or registration.executable_path != path.parent / manifest.entrypoint):
            raise PluginIdentityError("invalid plugin identity path")
        with _directory(path.parent.parent) as root:
            with _directory(Path(path.parent.name), root) as installation:
                manifest_hash, manifest_mode, document = _fingerprint(
                    installation, "plugin.json", MAX_MANIFEST_BYTES, retain=True)
                if parse_manifest(document) != manifest:
                    raise PluginIdentityError("plugin manifest differs from registration")
                _check_executable(installation, manifest.entrypoint)
                entrypoint = Path(manifest.entrypoint)
                with _directory(entrypoint.parent, installation) as parent:
                    executable_hash, executable_mode, _ = _fingerprint(
                        parent, entrypoint.name, MAX_EXECUTABLE_BYTES)
                if not executable_mode & 0o111:
                    raise PluginIdentityError("plugin entry point is not executable")
    except (ApplicationError, OSError, ValueError, RuntimeError):
        raise PluginIdentityError("plugin installation identity unavailable or changed") from None
    return InstanceIdentity(binding.instance_id, manifest.plugin_id, manifest.kind, manifest.version,
                            manifest.contract_version, binding.required_capabilities, str(path),
                            manifest.entrypoint, manifest_hash, executable_hash, manifest_mode,
                            executable_mode)


@dataclass(frozen=True, slots=True)
class RunPluginIdentity:
    """Represent the resolved configured instances for one deployment run.

    Store only in the trusted run-provenance boundary.  Paths and identifiers
    are administrative metadata, not general-purpose safe diagnostics.
    """

    deployment_id: str
    run_id: str
    instances: tuple[InstanceIdentity, ...]

    def record(self) -> bytes:
        """Produce the canonical version-one noncredential identity record.

        :returns: Canonical UTF-8 JSON bytes for protected run metadata.
        """
        return json.dumps({"schema_version": 1, "deployment_id": self.deployment_id,
                           "run_id": self.run_id, "instances": [asdict(item) for item in self.instances]},
                          sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")

    def verify(self, selected: RegisteredInstance, *, deployment_id: str) -> None:
        """Reject an absent, different or unverifiable selected installation.

        :param selected: Instance selected for this operation.
        :param deployment_id: Independently authorized deployment identifier.
        :raises PluginIdentityError: Missing scope or changed identity.
        """
        if deployment_id != self.deployment_id:
            raise PluginIdentityError("plugin identity deployment mismatch")
        expected = next((item for item in self.instances if item.instance_id == selected.binding.instance_id), None)
        if expected is None or _observe(selected) != expected:
            raise PluginIdentityError("plugin identity differs from resolved run")


def capture_run_identity(registry: PluginRegistry, *, deployment_id: str, run_id: str) -> RunPluginIdentity:
    """Resolve a new run once from the trusted configured registry snapshot.

    Capture immediately after discovery and registration, before any execution.
    Do not recapture silently for an existing run or resume.

    :param registry: Trusted validated configured registry.
    :param deployment_id: Stable administrative deployment identifier.
    :param run_id: Caller-assigned run identifier.
    :returns: Immutable run-scoped identity snapshot.
    :raises PluginIdentityError: Invalid scope or unverifiable identity.
    """
    for value in (deployment_id, run_id):
        if (type(value) is not str or len(value) > 128
                or re.fullmatch(r"[a-z0-9]+(?:[-._][a-z0-9]+)*", value) is None):
            raise PluginIdentityError("invalid plugin identity scope")
    instances = tuple(sorted((_observe(item) for item in registry.instances()), key=lambda item: item.instance_id))
    if len({item.instance_id for item in instances}) != len(instances):
        raise PluginIdentityError("duplicate run plugin instance")
    return RunPluginIdentity(deployment_id, run_id, instances)


def resume_run_identity(registry: PluginRegistry, *, deployment_id: str, run_id: str,
                        recorded: bytes) -> RunPluginIdentity:
    """Revalidate the exact original canonical identity record before resuming.

    The caller obtains the original record from trusted run storage.  An exact
    comparison avoids accepting altered types, extra fields or missing bindings.
    Never replace the recorded identity with newly observed values on mismatch.

    :param registry: Newly validated configured registry for the existing run.
    :param deployment_id: Original deployment identifier.
    :param run_id: Original run identifier.
    :param recorded: Original canonical record bytes from protected storage.
    :returns: Current snapshot only if identical to the recorded identity.
    :raises PluginIdentityError: Invalid or changed recorded identity.
    """
    if type(recorded) is not bytes:
        raise PluginIdentityError("invalid recorded plugin identity")
    current = capture_run_identity(registry, deployment_id=deployment_id, run_id=run_id)
    if current.record() != recorded:
        raise PluginIdentityError("plugin identity differs from recorded run")
    return current
