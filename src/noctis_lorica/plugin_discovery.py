"""Discover installed plugin metadata under the filesystem policy of ADR-040.

The caller supplies operator-authorized roots and all known untrusted source
and artifact roots.  This Linux adapter never searches ambient locations,
resolves tool requirements, or invokes a plugin.  Directory descriptors and
no-follow operations constrain discovery, but do not establish trust in a
malicious administrator or prove that a returned path will remain unchanged.
"""

import os
import stat
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_manifest import (
    MAX_MANIFEST_BYTES, PluginManifest, parse_manifest,
)

# Open only directories, without following the final component of each step.
_DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class PluginDiscoveryError(ApplicationError):
    """Indicate an unavailable or unsafe installation discovery boundary."""


class UnsafeInstallationError(PluginDiscoveryError):
    """Indicate that an installation violated an explicit trust-path check."""


class PluginUnavailableError(PluginDiscoveryError):
    """Indicate an absent required installation root or entry point."""


@dataclass(frozen=True, slots=True)
class DiscoveredPlugin:
    """Describe validated metadata and paths observed during discovery.

    Paths are absolute and are valid only as observations of the installation
    at discovery time.  They are not durable executable identities or evidence
    of authorization to invoke the plugin.  The registry owns duplicate-ID
    handling and instance selection.
    """

    manifest: PluginManifest
    manifest_path: Path
    executable_path: Path


def _absolute(path: Path) -> Path:
    """Require an absolute Linux path without parent traversal.

    :param path: Operator-supplied or excluded filesystem location.
    :returns: Original absolute path; no traversal normalization is applied.
    :raises PluginDiscoveryError: Path is relative, ambiguous, or contains NUL.
    """
    if (not isinstance(path, Path) or path.anchor != "/"
            or ".." in path.parts or "\x00" in str(path)):
        raise UnsafeInstallationError("invalid discovery path")
    return path


def _overlaps(left: Path, right: Path) -> bool:
    """Determine whether either path includes the other lexically.

    :param left: Absolute canonical or lexical path.
    :param right: Absolute canonical or lexical path.
    :returns: True for equality or an ancestor/descendant relationship.
    """
    return left.is_relative_to(right) or right.is_relative_to(left)


def _search_roots(
    search_paths: Sequence[Path], excluded_roots: Sequence[Path]
) -> tuple[Path, ...]:
    """Reject overlapping, broad, or excluded search locations before reading.

    Resolve exclusions as well as checking their lexical locations so a
    symlink alias for a known source or report tree cannot authorize search.
    Missing excluded paths are allowed for workspaces not yet created.

    :param search_paths: Ordered operator-authorized installation directories.
    :param excluded_roots: Known source and artifact directory boundaries.
    :returns: Ordered, nonoverlapping canonical search roots.
    :raises PluginDiscoveryError: Missing, unsafe, or overlapping locations.
    :raises OSError: A required filesystem inspection fails.
    """
    excluded = []
    for path in excluded_roots:
        path = _absolute(path)
        excluded.extend((path, path.resolve(strict=False)))
    roots: list[Path] = []
    for path in search_paths:
        path = _absolute(path)
        if path == Path("/") or path.resolve(strict=True) != path:
            raise UnsafeInstallationError("unsafe discovery root")
        if any(_overlaps(path, other) for other in (*excluded, *roots)):
            raise UnsafeInstallationError("overlapping discovery roots")
        roots.append(path)
    return tuple(roots)


def _protected(info: os.stat_result) -> None:
    """Reject group- or other-writable installation objects.

    Mode checks supplement, rather than replace, the operator's obligation
    to control ownership, ancestor replacement, ACLs, and mount aliases.

    :param info: Metadata of the object actually inspected.
    :raises PluginDiscoveryError: The object has group or other write bits.
    """
    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise UnsafeInstallationError("writable plugin installation object")


@contextmanager
def _directory(path: Path, parent: int | None = None) -> Iterator[int]:
    """Open a directory component by component without following symlinks.

    Keep only one traversal descriptor open at a time.  Ancestors of a
    configured root are walked without following links, but their ownership
    and write policy remain the operator's responsibility.  When a parent
    descriptor is supplied, every traversed component belongs to the protected
    installation and receives the mode check.

    :param path: Absolute root or validated relative directory path.
    :param parent: Open protected directory descriptor for a relative path.
    :yields: Owned descriptor, closed on exit even after validation failure.
    :raises OSError: A component cannot be opened as a directory.
    :raises PluginDiscoveryError: An installation directory is writable.
    """
    if parent is None:
        descriptor = os.open("/", _DIRECTORY_FLAGS)
        parts = path.parts[1:]
    else:
        descriptor = os.dup(parent)
        parts = path.parts
    try:
        for part in parts:
            child = os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
            if parent is not None:
                _protected(os.fstat(descriptor))
        _protected(os.fstat(descriptor))
        yield descriptor
    finally:
        os.close(descriptor)


def _regular(info: os.stat_result) -> None:
    """Require an unaliased regular file in the protected installation.

    Reject hard-linked files as well as symbolic links and special objects.
    A single link is not proof of trustworthy origin or mount isolation.

    :param info: No-follow or descriptor-based metadata of the object.
    :raises PluginDiscoveryError: Invalid file type, link count, or mode.
    """
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise UnsafeInstallationError("unsafe plugin installation file")
    _protected(info)


def _read_manifest(directory: int) -> PluginManifest | None:
    """Read a candidate's bounded manifest without following a final link.

    Absence alone denotes a non-plugin directory.  Check type before opening,
    verify the opened inode, and use a nonblocking descriptor so an unexpected
    FIFO replacement cannot hang the read.  Do not trust a pre-read file size.

    :param directory: Descriptor of the protected installation directory.
    :returns: Parsed manifest, or None if no manifest exists.
    :raises OSError: An existing manifest cannot be safely read.
    :raises PluginDiscoveryError: Unsafe file type, permissions, or replacement.
    :raises ManifestValidationError: Manifest content is invalid or incompatible.
    """
    try:
        before = os.stat("plugin.json", dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    _regular(before)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    descriptor = os.open("plugin.json", flags, dir_fd=directory)
    with os.fdopen(descriptor, "rb") as stream:
        actual = os.fstat(stream.fileno())
        _regular(actual)
        if (before.st_dev, before.st_ino) != (actual.st_dev, actual.st_ino):
            raise UnsafeInstallationError("manifest changed during discovery")
        document = stream.read(MAX_MANIFEST_BYTES + 1)
    return parse_manifest(document)


def _check_executable(directory: int, entrypoint: str) -> None:
    """Verify the declared entry point without reading or executing its code.

    The manifest grammar has already excluded absolute paths and traversal.
    Walk intermediate directories from the installation descriptor, rejecting
    links even when they would resolve within the installation.  Check actual
    executable access under the current effective identity.

    :param directory: Descriptor of the protected installation directory.
    :param entrypoint: Validated relative POSIX entry point from the manifest.
    :raises OSError: A required executable or directory is unavailable.
    :raises PluginDiscoveryError: Unsafe or non-executable installation file.
    """
    path = Path(entrypoint)
    with _directory(path.parent, directory) as parent:
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        _regular(info)
        if not (info.st_mode & 0o111) or not os.access(
            path.name, os.X_OK, dir_fd=parent, effective_ids=True,
            follow_symlinks=False,
        ):
            raise UnsafeInstallationError("plugin entry point is not executable")


def _discover_root(root: Path) -> Iterator[DiscoveredPlugin]:
    """Enumerate immediate installations in lexical directory-name order.

    Ignore ordinary unrelated files and directories without a manifest.
    Reject any symlink at the candidate level and misplaced root manifests
    rather than silently choosing a different installation interpretation.

    :param root: Validated absolute, nonoverlapping search root.
    :yields: Metadata and absolute paths of each validated installation.
    :raises OSError: A required filesystem operation fails.
    :raises PluginDiscoveryError: An unsafe candidate or entry point is found.
    :raises ManifestValidationError: Candidate metadata is invalid or incompatible.
    """
    with _directory(root) as descriptor:
        for name in sorted(os.listdir(descriptor)):
            info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            if name == "plugin.json" or stat.S_ISLNK(info.st_mode):
                raise UnsafeInstallationError("unsafe plugin search-root member")
            if not stat.S_ISDIR(info.st_mode):
                if not stat.S_ISREG(info.st_mode):
                    raise UnsafeInstallationError("unsafe plugin search-root member")
                continue
            with _directory(Path(name), descriptor) as installation:
                manifest = _read_manifest(installation)
                if manifest is None:
                    continue
                _check_executable(installation, manifest.entrypoint)
                yield DiscoveredPlugin(
                    manifest, root / name / "plugin.json",
                    root / name / manifest.entrypoint,
                )


def discover_plugins(
    search_paths: Sequence[Path], *, excluded_roots: Sequence[Path]
) -> tuple[DiscoveredPlugin, ...]:
    """Discover inert plugin metadata from explicit trusted Linux roots.

    An empty search list returns an empty inventory; no default or fallback
    locations are consulted.  The caller must supply every known untrusted
    source/artifact boundary and independently establish installation trust.
    No partial inventory is returned after a failure.  Duplicate plugin IDs
    are retained for rejection by the registry, not silently deduplicated.

    :param search_paths: Absolute operator-authorized installation roots.
    :param excluded_roots: Known source and artifact roots, including planned
        locations; an empty sequence explicitly means none are known.
    :returns: Immutable inventory in configured-root and lexical-child order.
    :raises PluginDiscoveryError: Unsafe or inaccessible installation boundary.
    :raises ManifestValidationError: Invalid or incompatible manifest contents.
    """
    try:
        roots = _search_roots(search_paths, excluded_roots)
        return tuple(plugin for root in roots for plugin in _discover_root(root))
    except FileNotFoundError:
        raise PluginUnavailableError("required plugin installation object missing") from None
    except (OSError, RuntimeError, ValueError, NotImplementedError):
        # Filesystem exceptions may include arbitrary paths and other data.
        raise PluginDiscoveryError("plugin discovery filesystem failure") from None
