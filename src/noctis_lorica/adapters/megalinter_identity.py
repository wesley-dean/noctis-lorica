"""Resolve local container image and central YAML identity under ADR-096.

The trusted runtime inspector is a read-only boundary. Registry digest
association and local image ID are distinct. Neither proves publisher
authenticity, actual scanner version, or future runtime selection.
"""

import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.adapters.megalinter_configuration import (
    ResolvedMegaLinter, resolve_megalinter_settings,
)
from noctis_lorica.central_yaml import checksum_central_yaml
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_runner import _cleanup, _exchange

MAX_INSPECT_BYTES = 1024 * 1024
_DIGEST = r"sha256:[0-9a-f]{64}"
_FORMAT = ('{"Id":{{json .Id}},"RepoTags":{{json .RepoTags}},'
           '"RepoDigests":{{json .RepoDigests}},'
           '"Version":{{if .Config.Labels}}{{json (index .Config.Labels '
           '"org.opencontainers.image.version")}}{{else}}null{{end}}}')


class ImageIdentityError(ApplicationError):
    """Indicate unavailable, mismatched or unsafe scanner provenance."""


def _digest(value: object) -> str:
    """Require one exact nonzero SHA-256 identifier."""
    if (type(value) is not str or re.fullmatch(_DIGEST, value) is None
            or value == "sha256:" + "0" * 64):
        raise ImageIdentityError("invalid runtime image identity")
    return value


def _references(value: object) -> tuple[str, ...]:
    """Accept bounded literal reference metadata from the trusted runtime."""
    if value is None:
        return ()
    if (type(value) is not list or len(value) > 4096
            or any(type(item) is not str or not 1 <= len(item) <= 512
                   or any(not 33 <= ord(c) <= 126 for c in item) for item in value)
            or len(set(value)) != len(value)):
        raise ImageIdentityError("invalid runtime image references")
    return tuple(value)


@dataclass(frozen=True, slots=True, repr=False)
class ImageObservation:
    """Record exact runtime-inspected local identity and repository associations."""

    image_id: str
    tags: tuple[str, ...]
    digests: tuple[str, ...]
    declared_version: str | None


def parse_image_observation(document: bytes) -> ImageObservation:
    """Validate only the projected Docker image-inspect JSON object.

    OCI version label is declared metadata, not verified tool version.
    Unknown/empty label remains None. No raw inspect output is persisted.

    :param document: Bounded projected response from the trusted runtime.
    :returns: Validated immutable observation.
    :raises ImageIdentityError: Invalid response or identity.
    """
    try:
        if type(document) is not bytes or not 1 <= len(document) <= MAX_INSPECT_BYTES:
            raise ImageIdentityError("invalid image observation length")
        value = _decode(document)
        if type(value) is not dict or set(value) != {"Id", "RepoTags", "RepoDigests", "Version"}:
            raise ImageIdentityError("invalid image observation fields")
        guard_nonsecret_json(value)
        version = value["Version"]
        if version == "":
            version = None
        if version is not None and (type(version) is not str or not 1 <= len(version) <= 128
                                    or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", version) is None):
            raise ImageIdentityError("invalid image version label")
        return ImageObservation(_digest(value["Id"]), _references(value["RepoTags"]),
                                _references(value["RepoDigests"]), version)
    except (ApplicationError, ValueError, TypeError, KeyError):
        raise ImageIdentityError("invalid runtime image observation") from None


class DockerImageInspector:
    """Inspect one already-present image through an explicitly selected local daemon.

    The operator supplies a trusted absolute CLI, Unix socket, empty protected
    Docker configuration directory and working directory. The caller owns
    filesystem trust and daemon authority. No ambient Docker context, login
    credentials, PATH lookup, pull, container launch or shell is used.
    """

    def __init__(self, executable: Path, socket: Path, config_directory: Path, *,
                 timeout_seconds: int = 30) -> None:
        """Retain explicit trusted local Docker connection settings.

        :param executable: Independently selected trusted absolute Docker CLI.
        :param socket: Independently selected absolute Unix daemon socket.
        :param config_directory: Protected empty CLI configuration directory.
        :param timeout_seconds: Per-inspect wall-clock budget (1-300 seconds).
        :raises ImageIdentityError: Invalid local inspector selection.
        """
        try:
            for path in (executable, socket, config_directory):
                if (not isinstance(path, Path) or not path.is_absolute()
                        or path.resolve(strict=True) != path
                        or any(ord(c) < 32 or ord(c) == 127 for c in str(path))):
                    raise ImageIdentityError("invalid local runtime path")
            import os
            import stat
            cli, sock, config = executable.stat(), socket.stat(), config_directory.stat()
            if (not stat.S_ISREG(cli.st_mode) or cli.st_mode & 0o022
                    or not os.access(executable, os.X_OK, effective_ids=True)
                    or not stat.S_ISSOCK(sock.st_mode) or not stat.S_ISDIR(config.st_mode)
                    or config.st_mode & 0o077 or any(config_directory.iterdir())
                    or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300):
                raise ImageIdentityError("invalid local runtime selection")
        except (OSError, RuntimeError, ValueError, TypeError, ApplicationError):
            raise ImageIdentityError("invalid local runtime selection") from None
        self._executable = executable
        self._socket = socket
        self._config = config_directory
        self._timeout = timeout_seconds

    def __call__(self, reference: str) -> bytes:
        """Perform exactly one bounded, nonmutating local image inspection.

        :param reference: Validated literal image selector.
        :returns: Complete bounded projected JSON bytes.
        :raises ImageIdentityError: Runtime unavailable, invalid or incomplete.
        """
        if (type(reference) is not str or not 1 <= len(reference) <= 512
                or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@-]*", reference) is None):
            raise ImageIdentityError("invalid runtime image selector")
        try:
            deadline = time.monotonic() + self._timeout
            process = subprocess.Popen(
                [str(self._executable), "--host", "unix://" + str(self._socket),
                 "--config", str(self._config), "image", "inspect", "--format", _FORMAT, "--", reference],
                cwd=self._config, env={"PATH": "/usr/bin:/bin", "HOME": str(self._config),
                                      "LANG": "C", "LC_ALL": "C"},
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                shell=False, close_fds=True, start_new_session=True, bufsize=0,
            )
            try:
                output = _exchange(process, b"", deadline, MAX_INSPECT_BYTES, 65536)
            finally:
                status = _cleanup(process)
            if status != 0:
                raise ImageIdentityError("local image inspection failed")
            return output
        except (ApplicationError, OSError, ValueError, subprocess.SubprocessError):
            raise ImageIdentityError("local image inspection unavailable or incomplete") from None


@dataclass(frozen=True, slots=True, repr=False)
class ScannerIdentity:
    """Preserve selected policy, verified local image association and YAML checksum."""

    selected: ResolvedMegaLinter
    repository_digest: str
    local_image_id: str
    declared_version: str | None
    configuration_sha256: str

    @property
    def pinned_reference(self) -> str:
        """Return the exact repository digest selector, never the mutable tag."""
        return self.selected.settings.image + "@" + self.repository_digest

    @property
    def manifest_image_digest(self) -> str:
        """Return the repository digest in ADR-090 hexadecimal representation."""
        return self.repository_digest.removeprefix("sha256:")


def _inspect(inspector: Callable[[str], bytes], reference: str) -> ImageObservation:
    """Obtain one checked observation without reflecting runtime errors."""
    try:
        return parse_image_observation(inspector(reference))
    except Exception:
        raise ImageIdentityError("selected runtime image unavailable or invalid") from None


def _verify_pin(inspector: Callable[[str], bytes], image: str,
                digest: str, image_id: str) -> ImageObservation:
    """Independently confirm that the digest resolves to the same local image ID."""
    pinned = image + "@" + digest
    observed = _inspect(inspector, pinned)
    if observed.image_id != image_id or pinned not in observed.digests:
        raise ImageIdentityError("pinned runtime image identity mismatch")
    return observed


def resolve_scanner_identity(
    effective: EffectiveConfiguration, *, instance_id: str, plugin_id: str,
    inspect: Callable[[str], bytes],
) -> ScannerIdentity:
    """Resolve the exact selected image and hash the protected central YAML.

    Tag selection requires the exact observed tag and one unambiguous digest
    for the exact configured repository spelling. Digest selection must match
    the configured digest. Inspect the pinned reference separately and require
    the same local ID. No pull or scanner invocation is performed.

    :param effective: Already resolved trusted effective deployment/project policy.
    :param instance_id: Independently selected scanner instance.
    :param plugin_id: Independently selected trusted implementation.
    :param inspect: Trusted read-only inspector for the same local daemon.
    :returns: Original immutable provenance candidate for later execution.
    :raises ImageIdentityError: Unavailable or inconsistent identity.
    """
    try:
        selected = resolve_megalinter_settings(effective, instance_id=instance_id, plugin_id=plugin_id)
        policy = selected.settings
        observed = _inspect(inspect, policy.image_reference)
        prefix = policy.image + "@"
        if policy.tag is not None:
            if policy.image_reference not in observed.tags:
                raise ImageIdentityError("runtime image tag mismatch")
            choices = {_digest(item[len(prefix):]) for item in observed.digests if item.startswith(prefix)}
            if len(choices) != 1:
                raise ImageIdentityError("runtime repository digest missing or ambiguous")
            digest = next(iter(choices))
        else:
            digest = _digest(policy.digest)
            if prefix + digest not in observed.digests:
                raise ImageIdentityError("configured image digest mismatch")
        pinned = _verify_pin(inspect, policy.image, digest, observed.image_id)
        if pinned.declared_version != observed.declared_version:
            raise ImageIdentityError("runtime image metadata changed")
        _, checksum = checksum_central_yaml(selected.central_yaml, effective.settings)
        return ScannerIdentity(selected, digest, observed.image_id, pinned.declared_version, checksum)
    except (ApplicationError, OSError, ValueError, TypeError, KeyError):
        raise ImageIdentityError("scanner identity unavailable or inconsistent") from None


def verify_scanner_identity(identity: ScannerIdentity, effective: EffectiveConfiguration, *,
                            inspect: Callable[[str], bytes]) -> None:
    """Recheck original selected policy, pinned image and YAML before execution.

    Do not resolve the mutable tag again. A caller must execute the verified
    local image ID with no pull, under the same trusted daemon, and preserve
    exact central configuration bytes through mounting. This observation
    does not close the time-of-check/time-of-use gap.

    :param identity: Original independently retained scanner identity.
    :param effective: Current independently resolved expected policy.
    :param inspect: Trusted read-only inspector for the same local daemon.
    :raises ImageIdentityError: Changed or unavailable provenance.
    """
    try:
        if type(identity) is not ScannerIdentity:
            raise ImageIdentityError("invalid original scanner identity")
        selected = resolve_megalinter_settings(effective, instance_id=identity.selected.instance_id,
                                               plugin_id=identity.selected.plugin_id)
        if selected != identity.selected:
            raise ImageIdentityError("selected scanner policy changed")
        observed = _verify_pin(inspect, selected.settings.image, _digest(identity.repository_digest),
                               _digest(identity.local_image_id))
        if (selected.settings.digest is not None and selected.settings.digest != identity.repository_digest
                or observed.declared_version != identity.declared_version):
            raise ImageIdentityError("original runtime image metadata changed")
        _, checksum = checksum_central_yaml(selected.central_yaml, effective.settings)
        if checksum != identity.configuration_sha256:
            raise ImageIdentityError("central scanner YAML checksum changed")
    except (ApplicationError, OSError, ValueError, TypeError, KeyError):
        raise ImageIdentityError("original scanner identity unavailable or changed") from None
