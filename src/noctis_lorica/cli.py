"""Parse and dispatch the currently implemented Noctis Lorica CLI options.

The console boundary owns parsing, presentation, and exit-status translation,
not application use cases.  Importing it does not parse arguments, load
configuration, resolve credentials, initialize storage, discover plugins, or
contact services.  ADR-038 governs the default diagnostic trust boundary.
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from typing import NoReturn

from noctis_lorica.errors import ApplicationError, ConfigurationError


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
            "Operational commands are not implemented yet."
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="show the installed distribution version and exit",
    )
    return parser


def _dispatch(arguments: argparse.Namespace) -> int:
    """Dispatch only implemented options after successful parsing.

    Version reporting uses installed distribution metadata.  The empty
    invocation reports unavailable functionality; no observation occurred.
    Application errors propagate to the console boundary for translation.

    :param arguments: Validated command-line namespace.
    :returns: Zero for version reporting, or one for unavailable commands.
    :raises PackageNotFoundError: Installed version metadata is unavailable.
    """
    if arguments.version:
        print(version("noctis-lorica"))
        return 0

    print("noctis: application commands are not implemented yet", file=sys.stderr)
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
    :returns: Zero for version reporting, one for execution failure, or
        three for invalid or missing configuration.
    :raises SystemExit: Argparse exits with zero for help or two for invalid
        arguments.
    """
    try:
        return _dispatch(_build_parser().parse_args(argv))
    except ConfigurationError:
        print("noctis: invalid configuration; check required settings", file=sys.stderr)
        return 3
    except PackageNotFoundError:
        print("noctis: package metadata unavailable; reinstall noctis-lorica", file=sys.stderr)
        return 1
    except ApplicationError:
        print("noctis: execution failed; check operation prerequisites", file=sys.stderr)
        return 1
    except Exception:
        print("noctis: unexpected execution failure; contact the maintainer", file=sys.stderr)
        return 1
