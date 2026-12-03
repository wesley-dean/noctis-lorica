"""Parse and dispatch the currently implemented Noctis Lorica CLI options.

The console boundary owns argument parsing and presentation, not application
use cases.  Importing this module does not parse arguments, load configuration,
resolve credentials, initialize storage, discover plugins, or contact services.
Operational commands and application error mapping remain separately governed.
"""

import argparse
import sys
from collections.abc import Sequence
from importlib.metadata import version


def _build_parser() -> argparse.ArgumentParser:
    """Construct the parser without resolving application resources.

    Only implemented options are registered.  Disable option abbreviations so
    adding future options cannot silently change the meaning of a previously
    accepted abbreviation.  Version metadata is resolved only on dispatch.

    :returns: A fresh parser for the currently supported console options.
    """
    parser = argparse.ArgumentParser(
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


def main(argv: Sequence[str] | None = None) -> int:
    """Parse console arguments and dispatch implemented functionality.

    Help is handled by argparse and does not require installed version
    metadata.  The version option reads the installed distribution metadata
    defined by ADR-037 and writes the result to standard output.  With no
    arguments, preserve the existing unavailable-functionality diagnostic and
    nonzero status; do not imply that any operational work was performed.

    :param argv: Arguments excluding the executable name, or None to use
        the process arguments supplied by the installed console script.
    :returns: Zero after reporting the version, or one when invoked without
        an implemented option.
    :raises SystemExit: Argparse exits with zero for help or two for invalid
        arguments.
    :raises importlib.metadata.PackageNotFoundError: The version option was
        requested without installed distribution metadata.
    """
    arguments = _build_parser().parse_args(argv)
    if arguments.version:
        print(version("noctis-lorica"))
        return 0

    print("noctis: application commands are not implemented yet", file=sys.stderr)
    return 1
