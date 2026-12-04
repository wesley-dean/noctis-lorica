"""Compose inert installation and executable availability checks under ADR-059."""

import os
import shutil
import stat
from collections.abc import Mapping
from functools import partial
from pathlib import Path

from noctis_lorica.deployment_configuration import DeploymentConfigurationLoader, DeploymentSettings
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.local_preflight import (
    PHASE_REQUIREMENTS, LocalCheck, LocalPreflightReport, run_local_preflight,
)
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding


def _search_path(paths: tuple[Path, ...]) -> str:
    """Validate explicit trusted executable search directories without ambient PATH.

    :param paths: Canonical absolute operator-managed directories.
    :returns: Explicit POSIX search path; empty means no dependency is available.
    :raises ConfigurationError: Invalid or unsuitable search directory.
    """
    if type(paths) is not tuple:
        raise ConfigurationError("invalid executable search directories")
    for path in paths:
        try:
            if (not isinstance(path, Path) or path.anchor != "/" or path == Path("/")
                    or os.pathsep in str(path) or path.resolve(strict=True) != path
                    or not path.is_dir() or path.stat().st_mode & 0o022):
                raise ConfigurationError("invalid executable search directory")
        except (OSError, RuntimeError, ValueError):
            raise ConfigurationError("invalid executable search directory") from None
    return os.pathsep.join(str(path) for path in paths)


def _available(name: str, search: str) -> bool:
    """Check a manifest tool name without executing it or consulting ambient PATH.

    :param name: Validated manifest executable token.
    :param search: Explicit validated search path.
    :returns: Whether a regular executable is observed locally.
    """
    if not search:
        return False
    try:
        found = shutil.which(name, path=search)
        return found is not None and stat.S_ISREG(Path(found).stat().st_mode)
    except (OSError, ValueError):
        return False


def check_local_plugins(settings: DeploymentSettings, phase: str, *,
                        executable_paths: tuple[Path, ...]) -> tuple[LocalCheck, ...]:
    """Check trusted installation discovery and enabled relevant instance contracts.

    Global discovery still validates every installation for trust and ambiguity.
    Only selected enabled instances need bindings and external tool availability.
    No plugin executable, dependency, provider or remote endpoint is invoked.

    :param settings: Validated effective deployment settings.
    :param phase: Validated selected phase.
    :param executable_paths: Explicit trusted dependency search directories.
    :returns: Ordered installation and per-instance local check records.
    """
    try:
        search = _search_path(executable_paths)
    except ConfigurationError:
        return (LocalCheck("executable_paths", False, "check explicit trusted executable search directories"),)
    roots = [Path(path) for path in settings["plugins"]["search_paths"]]
    excluded = [Path(path) for path in settings["plugins"]["excluded_roots"]]
    excluded.extend(Path(settings["storage"][key]) for key in ("root", "workspace_root"))
    try:
        observations = discover_plugins(roots, excluded_roots=excluded)
        InMemoryPluginRegistry(observations, ())
    except ApplicationError:
        return (LocalCheck("plugin_discovery", False, "check plugin installations, trust and duplicate IDs"),)
    checks = [LocalCheck("plugin_discovery", True, "inert plugin discovery passed")]
    required = PHASE_REQUIREMENTS[phase]
    for ordinal, instance in enumerate(settings["instances"], 1):
        kind = instance["kind"]
        if not instance["enabled"] or kind not in required:
            continue
        capabilities = tuple(dict.fromkeys((*instance["required_capabilities"], *required[kind])))
        try:
            binding = InstanceBinding(instance["id"], instance["plugin"], kind, capabilities)
            registry = InMemoryPluginRegistry(observations, (binding,))
            selected = registry.select(instance["id"], kind=kind, required_capabilities=capabilities)
        except ApplicationError:
            checks.append(LocalCheck("plugin_contract", False, "check configured plugin and required capabilities", ordinal))
            continue
        checks.append(LocalCheck("plugin_contract", True, "configured plugin contract passed", ordinal))
        available = all(_available(name, search) for name in selected.registration.manifest.required_executables)
        checks.append(LocalCheck("executables", available, "check declared executable requirements", ordinal))
    return tuple(checks)


def preflight_local(
    phase: str, location: str | Path, *, storage_id: str, loader: DeploymentConfigurationLoader,
    executable_paths: tuple[Path, ...], environment: Mapping[str, str] | None = None,
    runtime: Mapping[str, object] | None = None,
) -> LocalPreflightReport:
    """Compose the real local use case with the existing inert discovery adapter.

    :param phase: Discovery, scan or consume.
    :param location: Explicit operator deployment configuration location.
    :param storage_id: Independently configured expected storage UUID.
    :param loader: Trusted loader with independent integration schema validation.
    :param executable_paths: Explicit trusted dependency search directories.
    :param environment: Explicit nonsecret override mapping.
    :param runtime: Explicit decoded runtime overrides.
    :returns: Local-only preflight report, not an authorization or readiness token.
    """
    return run_local_preflight(
        phase, location, storage_id=storage_id, loader=loader,
        check_plugins=partial(check_local_plugins, executable_paths=executable_paths),
        environment=environment, runtime=runtime,
    )
