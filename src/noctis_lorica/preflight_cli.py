"""Expose explicit preflight observations through the safe CLI boundary."""

import argparse
import json
import os
import sys
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path

from noctis_lorica.adapters.preflight_connectivity import ReferenceConnectivity
from noctis_lorica.configuration_cli import add_runtime_options, _runtime
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.local_preflight import LocalPreflightReport
from noctis_lorica.preflight import preflight
from noctis_lorica.preflight_authority import PreflightAuthority


def add_preflight_command(commands: argparse._SubParsersAction) -> None:
    """Register the phase selector without opening files or resolving secrets.

    :param commands: Root CLI subcommand parser collection.
    """
    parser = commands.add_parser("preflight", help="check selected deployment prerequisites",
                                 allow_abbrev=False)
    parser.add_argument("phase", choices=("discovery", "scan", "consume"))
    parser.add_argument("--config", required=True, metavar="PATH")
    parser.add_argument("--storage-id", required=True, metavar="UUID")
    parser.add_argument("--registry-id", required=True, metavar="UUID")
    parser.add_argument("--executable-path", action="append", default=[], metavar="PATH",
                        help="explicit trusted executable directory (repeatable)")
    parser.add_argument("--authority", metavar="PATH", help="independent protected operator policy")
    parser.add_argument("--connectivity", action="store_true",
                        help="explicitly request phase-local authorized read-only probes")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    add_runtime_options(parser)


def _render(report: LocalPreflightReport, *, connectivity: bool, output_format: str) -> str:
    """Render fixed application-owned check data without raw input or errors.

    :param report: Ordered trusted preflight check records.
    :param connectivity: Whether remote checks were explicitly requested.
    :param output_format: Validated text or JSON selector.
    :returns: Complete report suitable for standard output.
    """
    mode = ("not-requested" if not connectivity else
            "checks-reported" if any(check.code == "connectivity" for check in report.checks)
            else "not-reached")
    if output_format == "json":
        return json.dumps({"schema_version": 1, "phase": report.phase, "passed": report.passed,
                           "exit_status": report.exit_status, "connectivity": mode,
                           "checks": [asdict(check) for check in report.checks]}, indent=2)
    lines = [f"Preflight: {report.phase}", f"Connectivity: {mode}"]
    for check in report.checks:
        scope = "" if check.ordinal is None else f" instance {check.ordinal}"
        if check.account_ordinal is not None:
            scope += f" account {check.account_ordinal}"
        outcome = "PASS" if check.passed else "FAIL"
        lines.append(f"{outcome} {check.code}{scope}: {check.hint}")
    lines.append("Selected checks passed" if report.passed else "Required checks failed")
    lines.append("Observations only; not operational readiness or permission.")
    return "\n".join(lines)


def execute_preflight(arguments: argparse.Namespace, *, environment: Mapping[str, str] | None = None) -> int:
    """Compose the actual preflight, trusted schemas and independent probe policy.

    The operator protects the authority file and supplies current scope,
    storage identities, registry read conditions and external egress/deadline
    controls. Offline mode never constructs a network probe or reads a
    credential variable. Only the existing recognized nonsecret overrides
    are consulted by the configuration resolver.

    :param arguments: Parsed phase and explicit operator selections.
    :param environment: Explicit test mapping or current CLI environment.
    :returns: Existing ADR-038 exit status and complete safe report when available.
    :raises ConfigurationError: Missing or invalid required authority or overrides.
    """
    source = os.environ if environment is None else environment
    if arguments.connectivity and arguments.authority is None:
        raise ConfigurationError("explicit connectivity authority required")
    authority = (PreflightAuthority.load(arguments.authority, environment=source)
                 if arguments.authority is not None else None)
    probe = None
    if arguments.connectivity:
        probe = ReferenceConnectivity(implementations=authority.implementations,
                                      defectdojo_paths=authority.defectdojo_paths,
                                      authorize=authority.authorize, resolve=authority.resolve)
    loader = JsonDeploymentLoader(validate_plugin_settings=authority.validate_settings if authority else None)
    report = preflight(arguments.phase, arguments.config, storage_id=arguments.storage_id,
                       registry_id=arguments.registry_id, loader=loader,
                       executable_paths=tuple(Path(path) for path in arguments.executable_path),
                       scanner_path=authority.scanner_path if authority else None,
                       check_connectivity=arguments.connectivity, probe=probe,
                       environment=source, runtime=_runtime(arguments))
    print(_render(report, connectivity=arguments.connectivity, output_format=arguments.format))
    if not report.passed:
        print("noctis: required preflight checks failed; inspect report", file=sys.stderr)
    return report.exit_status
