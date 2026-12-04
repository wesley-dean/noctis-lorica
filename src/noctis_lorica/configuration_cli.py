"""Compose read-only deployment inspection for the CLI boundary.

No trusted production integration schemas exist yet. The standalone
commands therefore reject nonempty integration settings.
"""

import argparse
import json
import os
from collections.abc import Mapping

from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import inspect_configuration
from noctis_lorica.deployment_loader import JsonDeploymentLoader
from noctis_lorica.errors import ConfigurationError


def add_configuration_command(commands: argparse._SubParsersAction) -> None:
    """Register explicit read-only configuration command options.

    :param commands: Root CLI subcommand parser collection.
    """
    config = commands.add_parser("config", help="inspect effective configuration", allow_abbrev=False)
    actions = config.add_subparsers(dest="config_action", required=True)
    show = actions.add_parser("show", help="show redacted effective deployment settings", allow_abbrev=False)
    show.add_argument("--config", required=True, metavar="PATH", help="explicit operator JSON configuration")
    add_runtime_options(show)


def add_runtime_options(parser: argparse.ArgumentParser) -> None:
    """Register shared explicit configuration override options.

    :param parser: Configuration inspection command parser.
    """
    for key in ("enabled", "include_archived", "include_forks", "include_private"):
        parser.add_argument("--" + key.replace("_", "-"), choices=("true", "false"), default=argparse.SUPPRESS)
    for key in ("timeout_seconds", "workers"):
        parser.add_argument("--" + key.replace("_", "-"), type=int, default=argparse.SUPPRESS)
    parser.add_argument("--allowed-consumers", metavar="JSON", default=argparse.SUPPRESS,
                      help="JSON array of configured consumer IDs; [] denies all")


def _runtime(arguments: argparse.Namespace) -> dict:
    """Convert only explicitly supplied options into decoded runtime overrides.

    :param arguments: Parsed configuration command options.
    :returns: Closed runtime override mapping with absent options omitted.
    :raises ConfigurationError: Invalid consumer list encoding.
    """
    values = vars(arguments)
    result = {key: values[key] == "true" for key in ("enabled", "include_archived", "include_forks", "include_private")
              if key in values}
    result.update({key: values[key] for key in ("timeout_seconds", "workers") if key in values})
    if "allowed_consumers" in values:
        raw = values["allowed_consumers"]
        if len(raw) > 65536:
            raise ConfigurationError("invalid configuration consumer list")
        try:
            result["allowed_consumers"] = json.loads(raw)
        except (ValueError, RecursionError):
            raise ConfigurationError("invalid configuration consumer list") from None
    return result


def show_configuration(arguments: argparse.Namespace, *, environment: Mapping[str, str] | None = None) -> int:
    """Load, resolve and render redacted deployment settings without mutation.

    The resolver consults only its recognized environment names. Do not pass
    environment values to subprocesses or diagnostics. Nonempty integration
    settings require a future trusted validator; no permissive bypass exists.

    :param arguments: Parsed configuration inspection options.
    :param environment: Explicit test mapping, or process environment at CLI boundary.
    :returns: Zero after complete redacted JSON output.
    :raises ConfigurationError: Invalid configuration or explicit overrides.
    """
    loaded = JsonDeploymentLoader().load(arguments.config)
    effective = resolve_configuration(loaded.settings, environment=os.environ if environment is None else environment,
                                      runtime=_runtime(arguments))
    print(json.dumps(inspect_configuration(effective), sort_keys=True, indent=2))
    return 0
