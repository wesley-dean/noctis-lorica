"""Compose phase-local checks without resolving credentials or running plugins.

ADR-059 defines the local observation boundary. Trusted composition supplies
an explicit configuration loader and inert plugin checker; successful checks
are not permission to execute or evidence of remote or durable readiness.
"""

import os
import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.deployment_configuration import DeploymentConfigurationLoader, DeploymentSettings
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.storage_preflight import preflight_storage

PHASE_REQUIREMENTS = {
    "discovery": {"forge": ("discover_repositories",)},
    "scan": {"forge": ("checkout",), "scanner": ("scan",)},
    "consume": {"consumer": ("consume_sarif",)},
}


@dataclass(frozen=True, slots=True)
class LocalCheck:
    """Report one fixed local check and optional declaration-order ordinal."""

    code: str
    passed: bool
    hint: str
    ordinal: int | None = None


@dataclass(frozen=True, slots=True)
class LocalPreflightReport:
    """Report local observations only, never overall operational readiness."""

    phase: str
    checks: tuple[LocalCheck, ...]

    @property
    def passed(self) -> bool:
        """Return true only if at least one check exists and all passed."""
        return bool(self.checks) and all(check.passed for check in self.checks)

    @property
    def exit_status(self) -> int:
        """Map local outcome to the existing ADR-038 status vocabulary."""
        if any(check.code == "configuration" and not check.passed for check in self.checks):
            return 3
        return 0 if self.passed else 1


PluginChecks = Callable[[DeploymentSettings, str], tuple[LocalCheck, ...]]


def _workspace_ready(path: Path) -> bool:
    """Check an existing canonical scan workspace directory without creating it.

    :param path: Validated configured workspace root.
    :returns: Whether local directory, mode and effective access checks pass.
    """
    try:
        info = path.stat()
        return (path.resolve(strict=True) == path and stat.S_ISDIR(info.st_mode)
                and not info.st_mode & 0o002
                and os.access(path, os.R_OK | os.W_OK | os.X_OK, effective_ids=True))
    except (OSError, RuntimeError, ValueError):
        return False


def run_local_preflight(
    phase: str, location: str | Path, *, storage_id: str,
    loader: DeploymentConfigurationLoader, check_plugins: PluginChecks,
    environment: Mapping[str, str] | None = None, runtime: Mapping[str, object] | None = None,
) -> LocalPreflightReport:
    """Load validated settings and run only the selected phase's local checks.

    The loader and checker are trusted collaborators. The checker must only
    examine inert local installation metadata and executable prerequisites.
    No credential provider, connectivity, durable registry or phase is invoked.

    :param phase: Discovery, scan or consume phase identifier.
    :param location: Explicit operator configuration file location.
    :param storage_id: Independently configured expected storage UUID.
    :param loader: Trusted deployment configuration loader and schema validator.
    :param check_plugins: Trusted phase-local installation checker.
    :param environment: Explicit nonsecret override mapping, never ambient by default.
    :param runtime: Explicit decoded runtime overrides.
    :returns: Ordered fixed local check records and local outcome.
    :raises ConfigurationError: Unsupported phase selector.
    """
    if type(phase) is not str or phase not in PHASE_REQUIREMENTS:
        raise ConfigurationError("invalid local preflight phase")
    try:
        loaded = loader.load(location)
        settings = resolve_configuration(loaded.settings, environment=environment, runtime=runtime).settings
    except ConfigurationError:
        return LocalPreflightReport(phase, (LocalCheck("configuration", False,
                                                    "check explicit configuration and schema"),))
    checks = [LocalCheck("configuration", True, "configuration validated")]
    required = PHASE_REQUIREMENTS[phase]
    kinds = {item["kind"] for item in settings["instances"] if item["enabled"]}
    selected = settings["enabled"] and required.keys() <= kinds
    checks.append(LocalCheck("phase_selection", selected, "check enabled phase instances and consumer policy"))
    if not selected:
        return LocalPreflightReport(phase, tuple(checks))
    try:
        preflight_storage(settings["storage"]["root"], deployment_id=settings["deployment_id"], storage_id=storage_id)
    except ConfigurationError:
        checks.append(LocalCheck("storage", False, "check expected storage identity and local filesystem access"))
    else:
        checks.append(LocalCheck("storage", True, "local storage identity and probe passed"))
    if phase == "scan":
        checks.append(LocalCheck("workspace", _workspace_ready(Path(settings["storage"]["workspace_root"])),
                                 "check existing protected scan workspace and access"))
    try:
        plugin_checks = check_plugins(settings, phase)
    except ApplicationError:
        plugin_checks = ()
    if not plugin_checks:
        checks.append(LocalCheck("plugins", False, "check trusted plugin installations"))
    else:
        checks.extend(plugin_checks)
    return LocalPreflightReport(phase, tuple(checks))
