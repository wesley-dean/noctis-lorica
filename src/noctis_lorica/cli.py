"""Provide the initial console entry point for Noctis Lorica.

This module establishes the executable boundary without introducing application
commands or external integrations.  Importing it does not parse arguments,
read configuration, or initialize resources.  CLI parsing and operational
error handling are subsequent, independently governed development tasks.
"""

import sys


def main() -> int:
    """Report that operational command handling is not yet implemented.

    The installed console script invokes this callable.  Until command handling
    is implemented, report an explicit diagnostic to standard error and return
    a nonzero status so an orchestrator cannot mistake this entry point for a
    successful security observation.  No credentials, files, or external
    services are required.

    :returns: A nonzero process status indicating unavailable functionality.
    """
    print("noctis: application commands are not implemented yet", file=sys.stderr)
    return 1
