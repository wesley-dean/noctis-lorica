"""Parse and dispatch the currently implemented Noctis Lorica CLI options.

The console boundary owns parsing, presentation, and exit-status translation,
not application use cases.  Importing it does not parse arguments, load
configuration, resolve credentials, initialize storage, discover plugins, or
contact services.  ADR-038 governs the default diagnostic trust boundary.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import NoReturn

from noctis_lorica.configuration_cli import add_configuration_command, show_configuration
from noctis_lorica.consumer_cli import add_consume_command, execute_consume
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.generation_cli import add_generation_command, inspect_generations
from noctis_lorica.generation_inspection import GenerationInspectionError
from noctis_lorica.plugin_diagnostics import diagnose_failure
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, PluginRegistry
from noctis_lorica.phase_cli import add_phase_commands, execute_phase
from noctis_lorica.preflight_cli import add_preflight_command, execute_preflight
from noctis_lorica.registry_cli import (
    AmbiguousProjectError, ProjectNotFoundError, add_registry_command, inspect_projects,
)
from noctis_lorica.registry_reader import RegistryReadError
from noctis_lorica.run_cli import add_run_commands, execute_run
from noctis_lorica.summary_cli import add_summary_command, inspect_summary


class _ArgumentParser(argparse.ArgumentParser):
    """Present syntax failures without reflecting untrusted argument values."""

    def error(self, message: str) -> NoReturn:
        """Exit with a fixed diagnostic and usage rather than raw parser text.

        Argparse's error text can contain user-supplied values, including
        credentials accidentally supplied on the command line.  Discard the
        message entirely rather than attempting pattern-based redaction.

        :param message: Untrusted parser-generated diagnostic, not displayed.
        :raises SystemExit: Always exits with syntax-error status 2.
        """
        self.print_usage(sys.stderr)
        self.exit(2, "noctis: invalid arguments; run noctis --help\n")


def _build_parser() -> argparse.ArgumentParser:
    """Construct the parser without resolving application resources.

    Only implemented options are registered.  Disable option abbreviations so
    adding future options cannot silently change the meaning of a previously
    accepted abbreviation.  Version metadata is resolved only on dispatch.

    :returns: A fresh parser for the currently supported console options.
    """
    parser = _ArgumentParser(
        prog="noctis",
        description=(
            "Noctis Lorica security observation framework. "
            "Selected independent operational commands are available; see command help."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="show the installed distribution version and exit",
    )
    commands = parser.add_subparsers(dest="command")
    plugins = commands.add_parser(
        "plugins", help="inspect installed plugins", allow_abbrev=False,
    )
    actions = plugins.add_subparsers(dest="plugin_action", required=True)
    inventory = actions.add_parser(
        "list", help="list installed plugin metadata", allow_abbrev=False,
    )
    inventory.add_argument(
        "--plugin-root", action="append", required=True, metavar="PATH",
        help="absolute trusted installation root (repeatable)",
    )
    inventory.add_argument(
        "--exclude-root", action="append", default=[], metavar="PATH",
        help="known source or artifact root to exclude (repeatable)",
    )
    inventory.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="inventory output format (default: text)",
    )
    add_configuration_command(commands)
    add_registry_command(commands)
    add_preflight_command(commands)
    add_generation_command(commands)
    add_consume_command(commands)
    add_consume_command(commands, replay=True)
    add_phase_commands(commands)
    add_summary_command(commands)
    add_run_commands(commands)
    return parser


def _render_inventory(registry: PluginRegistry, output_format: str) -> str:
    """Render only the selected metadata fields from a validated registry.

    Preserve registry ordering and manifest declaration order.  No paths,
    credentials, instance settings, or arbitrary exception text are included.
    Manifest tokens are operator-installed declarations, not proof of safety
    or actual operation support.  Construct the complete result before printing.

    :param registry: Read-only validated registry snapshot.
    :param output_format: Validated CLI format, text or json.
    :returns: Complete inventory, excluding the final newline.
    """
    rows = [
        {
            "id": record.manifest.plugin_id,
            "kind": record.manifest.kind,
            "version": record.manifest.version,
            "contract_version": record.manifest.contract_version,
            "capabilities": list(record.manifest.capabilities),
            "required_executables": list(record.manifest.required_executables),
        }
        for record in registry.inventory()
    ]
    if output_format == "json":
        return json.dumps({"schema_version": 1, "plugins": rows}, indent=2)
    if not rows:
        return "No installed plugins."
    lines = []
    for row in rows:
        capabilities = ",".join(row["capabilities"])
        requirements = ",".join(row["required_executables"]) or "(none)"
        lines.append(
            f"{row['id']} ({row['kind']}) version={row['version']} "
            f"contract={row['contract_version']} capabilities={capabilities} "
            f"requires={requirements}"
        )
    return "\n".join(lines)


def _list_plugins(arguments: argparse.Namespace) -> int:
    """Compose inert discovery and registry for one explicit inspection.

    The operator authorizes supplied roots and must declare all known source
    and artifact exclusions.  Omission of exclusions means none are known.
    This command does not load deployment configuration or bind instances.

    :param arguments: Parsed list options, including explicit root arguments.
    :returns: Zero after complete inventory rendering and output.
    :raises ApplicationError: Discovery or registry validation fails.
    """
    observations = discover_plugins(
        [Path(path) for path in arguments.plugin_root],
        excluded_roots=[Path(path) for path in arguments.exclude_root],
    )
    registry = InMemoryPluginRegistry(observations, [])
    print(_render_inventory(registry, arguments.format))
    return 0


def _dispatch(arguments: argparse.Namespace) -> int:
    """Dispatch only implemented options after successful parsing.

    Version reporting uses installed distribution metadata.  The empty
    invocation reports unavailable functionality; no observation occurred.
    Application errors propagate to the console boundary for translation.

    :param arguments: Validated command-line namespace.
    :returns: Zero for information reporting, or one for unavailable commands.
    :raises PackageNotFoundError: Installed version metadata is unavailable.
    :raises ApplicationError: Inventory discovery or registration fails.
    """
    if arguments.version:
        print(version("noctis-lorica"))
        return 0
    if arguments.command == "plugins":
        return _list_plugins(arguments)
    if arguments.command == "config":
        return show_configuration(arguments)
    if arguments.command == "projects":
        return inspect_projects(arguments)
    if arguments.command == "preflight":
        return execute_preflight(arguments)
    if arguments.command == "generations":
        return inspect_generations(arguments)
    if arguments.command == "run":
        return execute_run(arguments)
    if arguments.command == "resume":
        arguments.command = arguments.resume_phase
    if arguments.command == "summary":
        return inspect_summary(arguments)
    if arguments.command in ("consume", "replay"):
        return execute_consume(arguments)
    if arguments.command in ("discover", "scan", "rescan"):
        return execute_phase(arguments)

    print("noctis: an explicit command is required; run noctis --help", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Translate application failures into safe console diagnostics.

    Help and syntax errors retain argparse's SystemExit semantics.  Known
    application failures and unexpected ordinary exceptions are translated
    using fixed messages, never exception text or chained causes.  The CLI
    owns exit codes; application exceptions have no presentation dependency.
    Process-control exceptions such as KeyboardInterrupt are not intercepted.

    :param argv: Arguments excluding the executable name, or None to use
        the process arguments supplied by the installed console script.
    :returns: Zero for information reporting, one for execution failure, or
        three for invalid or missing configuration.
    :raises SystemExit: Argparse exits with zero for help or two for invalid
        arguments.
    """
    try:
        parser = _build_parser()
        arguments = parser.parse_args(argv)
        if arguments.version and arguments.command is not None:
            parser.error("version cannot be combined with a command")
        return _dispatch(arguments)
    except ConfigurationError:
        print("noctis: invalid configuration; check required settings", file=sys.stderr)
        return 3
    except PackageNotFoundError:
        print("noctis: package metadata unavailable; reinstall noctis-lorica", file=sys.stderr)
        return 1
    except AmbiguousProjectError:
        print("noctis: ambiguous project selector; inspect the registry", file=sys.stderr)
        return 1
    except ProjectNotFoundError:
        print("noctis: project not found", file=sys.stderr)
        return 1
    except GenerationInspectionError:
        print("noctis: historical generation unavailable, unsafe or inconsistent", file=sys.stderr)
        return 1
    except RegistryReadError:
        print("noctis: registry unavailable or invalid; inspect expected storage and records", file=sys.stderr)
        return 1
    except ApplicationError as error:
        print(f"noctis: {diagnose_failure(error).message}", file=sys.stderr)
        return 1
    except Exception:
        print("noctis: unexpected execution failure; contact the maintainer", file=sys.stderr)
        return 1


def defectdojo_main() -> int:
    """Expose the installed native consumer through the existing authorized CLI.

    The reference consumer uses the application-owned native transport
    rather than the generic stdin/stdout plugin protocol. This command
    supplies a real operator entry point and does not grant authority.

    :returns: Existing named-consumer CLI exit status.
    :raises SystemExit: Existing help or syntax-error status.
    """
    return main(["consume", *sys.argv[1:]])
