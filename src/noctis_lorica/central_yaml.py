"""Observe a protected operator-selected central scanner configuration path.

This boundary performs local metadata and open checks only. The caller
must maintain trusted ancestors and stable publication through execution.
It does not parse YAML, hash content, or establish container isolation.
"""

import hashlib
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from noctis_lorica.errors import ConfigurationError


def validate_yaml_path(value: object) -> str:
    """Require a literal absolute YAML path without lexical normalization.

    :param value: Decoded operator-owned path string.
    :returns: Original path, without normalization or environment expansion.
    :raises ConfigurationError: Invalid path syntax.
    """
    if (type(value) is not str or not 1 <= len(value) <= 4096
            or not value.startswith("/")
            or any(part in ("", ".", "..") for part in value[1:].split("/"))
            or any(ord(char) < 32 or ord(char) == 127 or char == "\\" for char in value)
            or Path(value).suffix.lower() not in (".yaml", ".yml")):
        raise ConfigurationError("invalid central scanner YAML path")
    return value


def _stamp(info: os.stat_result) -> tuple:
    """Return local identity and change-detection metadata."""
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


@contextmanager
def _open_central_yaml(value: str | Path, settings: dict):
    """Open the selected path with trusted root and identity checks.

    Reject symlinked paths, hard links, nonregular, empty, unreadable and
    group/other-writable files. Open without following the final link,
    compare local identity, and close without reading YAML contents.
    This is an observation, not protection against concurrent replacement.

    :param value: Trusted adapter-selected central configuration path.
    :param settings: Independently validated effective deployment settings.
    :yields: Observed absolute path, open descriptor and initial file metadata.
    :raises ConfigurationError: Unsafe, unavailable or changed configuration.
    """
    try:
        if not isinstance(value, (str, Path)):
            raise ConfigurationError("invalid central scanner YAML path")
        path = Path(validate_yaml_path(str(value)))
        roots = [Path(settings["storage"][key]) for key in ("root", "workspace_root")]
        roots.extend(Path(root) for root in settings["plugins"]["excluded_roots"])
        if (path.resolve(strict=True) != path
                or any(path.is_relative_to(root.resolve(strict=False)) for root in roots)):
            raise ConfigurationError("central scanner YAML outside trusted scope")
        before = path.lstat()
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_size <= 0 or before.st_mode & 0o7022
                or not before.st_mode & 0o444
                or not os.access(path, os.R_OK, effective_ids=True)):
            raise ConfigurationError("unsafe central scanner YAML")
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if (_stamp(os.fstat(descriptor)) != _stamp(before)
                    or _stamp(path.lstat()) != _stamp(before)
                    or path.resolve(strict=True) != path):
                raise ConfigurationError("central scanner YAML changed")
            yield path, descriptor, before
            if (_stamp(os.fstat(descriptor)) != _stamp(before)
                    or _stamp(path.lstat()) != _stamp(before)
                    or path.resolve(strict=True) != path):
                raise ConfigurationError("central scanner YAML changed")
        finally:
            os.close(descriptor)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, ConfigurationError):
        raise ConfigurationError("central scanner YAML unavailable or unsafe") from None

MAX_YAML_BYTES = 16 * 1024 * 1024


def observe_central_yaml(value: str | Path, settings: dict) -> Path:
    """Observe the central path without reading or interpreting its contents.

    :param value: Trusted selected configuration path.
    :param settings: Independently validated deployment settings.
    :returns: Observed canonical absolute path.
    :raises ConfigurationError: Unsafe or changed configuration.
    """
    with _open_central_yaml(value, settings) as (path, _, _info):
        return path


def checksum_central_yaml(value: str | Path, settings: dict) -> tuple[Path, str]:
    """Hash exact bounded YAML bytes with the same protected open checks.

    No parsing, normalization, raw content retention or secret lookup occurs.
    The caller must maintain stable trusted publication through use.

    :param value: Trusted selected configuration path.
    :param settings: Independently validated deployment settings.
    :returns: Canonical path and lowercase SHA-256 of observed bytes.
    :raises ConfigurationError: Unsafe, oversized or changed configuration.
    """
    with _open_central_yaml(value, settings) as (path, descriptor, info):
        if info.st_size > MAX_YAML_BYTES:
            raise ConfigurationError("central scanner YAML exceeds byte limit")
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(descriptor, min(65536, MAX_YAML_BYTES + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_YAML_BYTES:
                raise ConfigurationError("central scanner YAML exceeds byte limit")
            digest.update(chunk)
        if total != info.st_size:
            raise ConfigurationError("central scanner YAML changed")
        return path, digest.hexdigest()
