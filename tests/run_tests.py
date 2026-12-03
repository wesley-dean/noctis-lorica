"""Run the required offline unit suite from a source checkout.

This entry point uses only the Python standard library and the checked-out
source tree.  It never installs dependencies or selects live integration
suites.  Invoke it with isolated mode and bytecode writing disabled as
specified in the README.  Tests own their temporary state and test doubles.
"""

import sys
import unittest
from pathlib import Path


def main() -> int:
    """Discover and execute the unit suite, failing if discovery is empty.

    Resolve paths relative to this file rather than the caller's working
    directory.  Prepend the maintained source directory so an installed copy
    cannot accidentally substitute for the code under review.

    :returns: Zero only when at least one test is discovered and the suite
        passes; one on empty discovery or unsuccessful test execution.
    """
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "tests"))
    sys.path.insert(0, str(root / "src"))
    suite = unittest.defaultTestLoader.discover(
        str(root / "tests" / "unit"), pattern="test_*.py"
    )
    if suite.countTestCases() == 0:
        print("noctis: no offline unit tests discovered", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
