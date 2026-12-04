"""Compose phase-aware registry, scanner path and optional connectivity checks.

ADR-088 extends ADR-059 without changing the local-only entry point. This
module owns selection and fixed diagnostics; reference HTTP implementations
and actual authorization remain outside the application check boundary.
"""

import os
import stat
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from noctis_lorica.deployment_configuration import DeploymentConfigurationLoader, DeploymentSettings
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.local_plugin_preflight import check_local_plugins
from noctis_lorica.local_preflight import LocalCheck, LocalPreflightReport, run_preflight_checks
from noctis_lorica.registry_reader import JsonRegistryReader, RegistryReader, RegistrySnapshot, RegistryUninitializedError
from noctis_lorica.storage_preflight import StorageIdentity


@dataclass(frozen=True, slots=True, repr=False)
class ProbeScope:
    """Identify one configured, phase-local read-only probe, not an operation grant.

    Metadata is independently selected from effective deployment settings.
    No repository, project or generation identity is fabricated. The trusted
    adapter must independently authorize the exact endpoint and reference.
    """

    phase: str
    deployment_id: str
    instance_id: str
    plugin_id: str
    kind: str
    credential_id: str
    forge_instance_id: str | None = None
    account_id: str | None = None


class ProbeFailure(ApplicationError):
    """Report an adapter-selected fixed preflight failure category."""


_PROBE_HINTS = {
    "authorization": "authorize this exact read-only probe",
    "credential": "check the authorized credential binding",
    "authentication": "check remote authentication and expected account identity",
    "permission": "check remote read permission",
    "transport": "check endpoint reachability, TLS and timeout",
    "rate_limit": "check remote rate limits",
    "configuration": "check trusted probe implementation and endpoint settings",
    "response": "check authorized endpoint and response compatibility",
}

ConnectivityProbe = Callable[[ProbeScope, dict], bool]
ScannerPath = Callable[[dict], str | Path]
RegistryFactory = Callable[[StorageIdentity], RegistryReader]


def _scanner_ready(instance: dict, settings: DeploymentSettings,
                   scanner_path: ScannerPath | None) -> bool:
    """Observe a trusted adapter-selected central YAML file without reading it.

    Require a canonical absolute readable regular file outside storage,
    workspace and excluded untrusted roots. The trusted operator owns
    ancestor protection and stable publication; this check cannot prove
    YAML semantics, container visibility or immunity to later replacement.

    :param instance: Effective scanner instance declaration.
    :param settings: Effective deployment settings.
    :param scanner_path: Trusted implementation-specific path selector.
    :returns: Whether the selected path satisfies the local checks.
    """
    if scanner_path is None:
        return False
    try:
        selected = scanner_path(deepcopy(instance))
        if not isinstance(selected, (str, Path)):
            return False
        path = Path(selected)
        roots = [Path(settings["storage"][key]) for key in ("root", "workspace_root")]
        roots.extend(Path(root) for root in settings["plugins"]["excluded_roots"])
        if (not path.is_absolute() or path.resolve(strict=True) != path
                or path.suffix.lower() not in (".yaml", ".yml")
                or any(path.is_relative_to(root.resolve(strict=False)) for root in roots)):
            return False
        info = path.stat()
        return (stat.S_ISREG(info.st_mode) and info.st_size > 0
                and not info.st_mode & 0o022
                and os.access(path, os.R_OK, effective_ids=True))
    except (ApplicationError, OSError, RuntimeError, ValueError, KeyError, TypeError):
        return False


def _connect(scope: ProbeScope, configuration: dict, probe: ConnectivityProbe | None,
             ordinal: int, account_ordinal: int | None = None) -> LocalCheck:
    """Invoke one explicit probe and reduce results to fixed safe check records.

    :param scope: Current selected phase and configured credential scope.
    :param configuration: Independently validated adapter settings.
    :param probe: Trusted connectivity collaborator, or None when unavailable.
    :param ordinal: One-based configured instance ordinal.
    :param account_ordinal: One-based configured forge account ordinal.
    :returns: Fixed result without raw exception or integration metadata.
    """
    reason = "configuration"
    if probe is not None:
        try:
            if probe(scope, deepcopy(configuration)) is True:
                return LocalCheck("connectivity", True, "selected read-only probe passed",
                                  ordinal, account_ordinal)
            reason = "response"
        except ProbeFailure as error:
            candidate = error.args[0] if error.args else None
            reason = candidate if type(candidate) is str and candidate in _PROBE_HINTS else "response"
        except ApplicationError:
            reason = "response"
    return LocalCheck("connectivity", False, _PROBE_HINTS[reason], ordinal, account_ordinal)


def check_extended(
    settings: DeploymentSettings, phase: str, identity: StorageIdentity, *,
    registry_reader: RegistryFactory, scanner_path: ScannerPath | None = None,
    check_connectivity: bool = False, probe: ConnectivityProbe | None = None,
) -> tuple[LocalCheck, ...]:
    """Validate the expected registry and scanner path before optional probes.

    A trusted caller establishes stable registry layout and appropriate
    quiescence or coordination before reading. A corrupted or uninitialized
    registry blocks all network access. Failed scanner paths likewise stop
    connectivity. A requested probe must be authorized independently by its
    implementation. Local and network observations are not execution grants.

    :param settings: Same effective settings already checked locally.
    :param phase: Validated selected phase.
    :param identity: Successful local storage observation.
    :param registry_reader: Factory for the independently expected read port.
    :param scanner_path: Trusted implementation-specific central YAML selector.
    :param check_connectivity: Explicit opt-in for applicable network checks.
    :param probe: Trusted read-only authorization and connectivity collaborator.
    :returns: Ordered fixed registry, scanner and requested connectivity results.
    :raises ConfigurationError: Invalid connectivity selector.
    """
    if type(check_connectivity) is not bool:
        raise ConfigurationError("invalid connectivity selector")
    try:
        snapshot = registry_reader(identity).read()
        if not isinstance(snapshot, RegistrySnapshot):
            raise ApplicationError("invalid registry observation")
    except RegistryUninitializedError:
        return (LocalCheck("registry", False, "initialize registry explicitly before processing"),)
    except ApplicationError:
        return (LocalCheck("registry", False, "check expected registry identity and record integrity"),)
    checks = [LocalCheck("registry", True, "observed registry integrity passed")]
    if phase == "scan":
        for ordinal, instance in enumerate(settings["instances"], 1):
            if instance["enabled"] and instance["kind"] == "scanner":
                checks.append(LocalCheck("scanner_configuration",
                                         _scanner_ready(instance, settings, scanner_path),
                                         "check trusted readable central scanner YAML", ordinal))
    if not check_connectivity or not all(check.passed for check in checks):
        return tuple(checks)

    for ordinal, instance in enumerate(settings["instances"], 1):
        if not instance["enabled"]:
            continue
        kind = instance["kind"]
        if phase in ("discovery", "scan") and kind == "forge":
            for account_ordinal, account in enumerate(instance["accounts"], 1):
                scope = ProbeScope(phase, settings["deployment_id"], instance["id"],
                                   instance["plugin"], kind, account["credential_id"],
                                   instance["forge_instance_id"], account["id"])
                checks.append(_connect(scope, instance["configuration"], probe, ordinal, account_ordinal))
        elif (phase == "consume" and kind == "consumer"
              and instance["id"] in settings["policy"]["allowed_consumers"]):
            scope = ProbeScope(phase, settings["deployment_id"], instance["id"],
                               instance["plugin"], kind, instance["credential_id"])
            checks.append(_connect(scope, instance["configuration"], probe, ordinal))
    return tuple(checks)


def preflight(
    phase: str, location: str | Path, *, storage_id: str, registry_id: str | None,
    loader: DeploymentConfigurationLoader, executable_paths: tuple[Path, ...],
    scanner_path: ScannerPath | None = None, check_connectivity: bool = False,
    probe: ConnectivityProbe | None = None, environment: Mapping[str, str] | None = None,
    runtime: Mapping[str, object] | None = None,
) -> LocalPreflightReport:
    """Compose the real read-only registry adapter and selected preflight checks.

    None for registry_id declares an uninitialized deployment, not permission
    to initialize it. Caller supplies independent identity and stable registry
    read conditions. Connectivity is off unless explicitly requested.
    Ordinary local checks never resolve credentials or contact endpoints.

    :param phase: Discovery, scan or consume phase.
    :param location: Explicit deployment configuration file.
    :param storage_id: Independently expected storage UUID.
    :param registry_id: Independently expected registry UUID or explicit None.
    :param loader: Trusted configuration loader with schema validation.
    :param executable_paths: Explicit trusted tool search directories.
    :param scanner_path: Trusted implementation-specific scanner path selector.
    :param check_connectivity: Explicit request for phase-local connectivity.
    :param probe: Independently authorized read-only connectivity collaborator.
    :param environment: Explicit nonsecret configuration overrides.
    :param runtime: Explicit decoded configuration overrides.
    :returns: Selected observations, not a readiness or authorization token.
    :raises ConfigurationError: Invalid phase or connectivity selector.
    """
    if type(check_connectivity) is not bool:
        raise ConfigurationError("invalid connectivity selector")
    return run_preflight_checks(
        phase, location, storage_id=storage_id, loader=loader,
        check_plugins=partial(check_local_plugins, executable_paths=executable_paths),
        check_additional=partial(check_extended, registry_reader=partial(JsonRegistryReader, registry_id=registry_id),
                                 scanner_path=scanner_path, check_connectivity=check_connectivity, probe=probe),
        environment=environment, runtime=runtime,
    )
