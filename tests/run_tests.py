"""Run the required offline unit suite from a source checkout.

This entry point uses only the Python standard library and the checked-out
source tree.  It never installs dependencies or selects live integration
suites.  Invoke it with isolated mode and bytecode writing disabled as
specified in the README.  Tests own their temporary state and test doubles.
"""

import argparse
import json
import sys
from time import perf_counter
import unittest
from collections import defaultdict
from pathlib import Path


class TimingResult(unittest.TextTestResult):
    """Emit monotonic elapsed durations for completed individual test cases.

    Include the test's own setup, body, teardown and cleanups. Class and
    module fixtures outside startTest/stopTest are not included in these
    measurements; the standard suite elapsed time includes them.
    """

    def __init__(self, *args, **kwargs):
        """Initialize ordinary unittest result behavior and timing state."""
        super().__init__(*args, **kwargs)
        self._started = None
        self._class_totals = defaultdict(lambda: [0, 0.0])

    def startTest(self, test):
        """Record a monotonic start before the individual case begins."""
        self._started = perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        """Report the completed case without changing its recorded outcome."""
        super().stopTest(test)
        elapsed = perf_counter() - self._started
        identity = test.id()
        class_id = identity.rsplit(".", 1)[0]
        totals = self._class_totals[class_id]
        totals[0] += 1
        totals[1] += elapsed
        self.stream.writeln("NOCTIS_TEST_TIMING " + json.dumps({
            "test": identity, "seconds": round(elapsed, 6),
        }, sort_keys=True, ensure_ascii=True))

    def stopTestRun(self):
        """Report per-class sums; retain standard suite completion semantics."""
        for class_id, (count, seconds) in sorted(
                self._class_totals.items(), key=lambda item: (-item[1][1], item[0])):
            self.stream.writeln("NOCTIS_CLASS_TIMING " + json.dumps({
                "class": class_id, "tests": count, "seconds": round(seconds, 6),
            }, sort_keys=True, ensure_ascii=True))
        super().stopTestRun()


def main() -> int:
    """Discover and execute the unit suite, failing if discovery is empty.

    Resolve paths relative to this file rather than the caller's working
    directory.  Prepend the maintained source directory so an installed copy
    cannot accidentally substitute for the code under review.

    :returns: Zero only when at least one test is discovered and the suite
        passes; one on empty discovery or unsuccessful test execution.
    """
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--timings", action="store_true",
                        help="report individual case durations and per-class sums")
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "tests"))
    sys.path.insert(0, str(root / "src"))
    suite = unittest.defaultTestLoader.discover(
        str(root / "tests" / "unit"), pattern="test_*.py"
    )
    if suite.countTestCases() == 0:
        print("noctis: no offline unit tests discovered", file=sys.stderr)
        return 1
    options = {"resultclass": TimingResult} if arguments.timings else {}
    result = unittest.TextTestRunner(verbosity=2, **options).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
