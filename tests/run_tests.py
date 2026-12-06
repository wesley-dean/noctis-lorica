"""Run the required offline unit suite from a source checkout.

This entry point uses only the Python standard library and the checked-out
source tree.  It never installs dependencies or selects live integration
suites.  Invoke it with isolated mode and bytecode writing disabled as
specified in the README.  Tests own their temporary state and test doubles.
"""

import argparse
import hashlib
import json
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter


# Rounded-up measured module durations from the PR #420 profiling baseline
# (Python 3.12). These are scheduling hints, never test selection criteria.
SHARD_COUNT = 3
MODULE_SECONDS = {
    "test_import_only_portfolio": 108,
    "test_run_cli": 64,
    "test_consumer_runtime": 60,
    "test_consumer_cli": 46,
    "test_run_orchestration": 45,
    "test_scan_runtime": 37,
    "test_phase_cli": 25,
    "test_discovery_runtime": 7,
    "test_defectdojo_recurring": 6,
    "test_defectdojo_reconciliation": 5,
    "test_defectdojo_recovery": 4,
}


def _cases(suite):
    """Yield standard discovered cases in their original discovery order.

    Reject custom suite execution behavior rather than flatten it silently.
    The unsharded canonical command continues to use ordinary discovery.
    """
    if isinstance(suite, unittest.TestCase):
        yield suite
    elif type(suite) is unittest.TestSuite:
        for child in suite:
            yield from _cases(child)
    else:
        raise ValueError("unsupported test suite for sharding")


def partition_suite(suite):
    """Partition every discovered case into one of three module-aligned shards.

    Schedule expensive modules first onto the currently lightest shard.
    Unmeasured modules receive a small case-count-based estimate. Stable
    tie-breaking and original within-module order make all matrix jobs
    compute the same partition from identical discovery. No timing
    measurement or fixture result is used to omit a test.

    :param suite: Standard discovered unittest suite.
    :returns: Three nonempty tuples of cases.
    :raises ValueError: Ambiguous identity, unsupported suite or empty shard.
    """
    cases = tuple(_cases(suite))
    if not cases or len({case.id() for case in cases}) != len(cases):
        raise ValueError("empty or duplicate test identity")
    modules = defaultdict(list)
    for case in cases:
        modules[type(case).__module__].append(case)
    weight = {name: MODULE_SECONDS.get(name, max(1, len(items) / 10))
              for name, items in modules.items()}
    totals = [0.0] * SHARD_COUNT
    assignment = {}
    for name in sorted(modules, key=lambda item: (-weight[item], item)):
        index = min(range(SHARD_COUNT), key=lambda item: (totals[item], item))
        assignment[name] = index
        totals[index] += weight[name]
    shards = tuple(tuple(case for case in cases if assignment[type(case).__module__] == index)
                   for index in range(SHARD_COUNT))
    if (any(not shard for shard in shards)
            or Counter(case.id() for shard in shards for case in shard)
            != Counter(case.id() for case in cases)):
        raise ValueError("incomplete or empty test partition")
    return shards


def _identity_digest(cases):
    """Hash the sorted complete case identity list for cross-job comparison."""
    encoded = json.dumps(sorted(case.id() for case in cases),
                         ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def shard_plan(shards):
    """Return counts and identity digests for the full partition and each shard."""
    cases = tuple(case for shard in shards for case in shard)
    return {"total_tests": len(cases), "total_sha256": _identity_digest(cases),
            "shards": [{"shard": index, "tests": len(shard), "sha256": _identity_digest(shard)}
                       for index, shard in enumerate(shards, start=1)]}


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
    parser.add_argument("--shard", type=int, choices=range(1, SHARD_COUNT + 1),
                        help="run one deterministic module-aligned partition of the required suite")
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "tests"))
    sys.path.insert(0, str(root / "src"))
    loader = unittest.TestLoader()
    suite = loader.discover(
        str(root / "tests" / "unit"), pattern="test_*.py"
    )
    if suite.countTestCases() == 0:
        print("noctis: no offline unit tests discovered", file=sys.stderr)
        return 1
    if arguments.shard is not None:
        try:
            if loader.errors:
                raise ValueError("test discovery failed")
            shards = partition_suite(suite)
            print("NOCTIS_SHARD_PLAN " + json.dumps(shard_plan(shards), sort_keys=True),
                  file=sys.stderr, flush=True)
            suite = unittest.TestSuite(shards[arguments.shard - 1])
        except ValueError:
            print("noctis: offline test partition unavailable or inconsistent", file=sys.stderr)
            return 1
    options = {"resultclass": TimingResult} if arguments.timings else {}
    result = unittest.TextTestRunner(verbosity=2, **options).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
