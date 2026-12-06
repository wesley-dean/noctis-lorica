"""Verify optional timing diagnostics do not change unittest results."""

import io
import json
import unittest
from unittest.mock import patch

from run_tests import TimingResult, partition_suite, shard_plan


class RunnerTimingTests(unittest.TestCase):
    """Exercise the same standard unittest success and failure boundaries."""

    def test_timings_retain_outcomes_and_case_ids(self):
        """Keep passing and failing cases, case durations and class aggregates."""

        class Example(unittest.TestCase):
            """Synthetic isolated runner inputs."""

            def test_pass(self):
                """A successful case."""
                self.assertTrue(True)

            def test_fail(self):
                """An unsuccessful case."""
                self.fail("intentional fixture failure")

        suite = unittest.TestSuite((Example("test_pass"), Example("test_fail")))
        stream = io.StringIO()
        with patch("run_tests.perf_counter", side_effect=(0.0, 0.25, 1.0, 1.75)):
            result = unittest.TextTestRunner(
                stream=stream, verbosity=2, resultclass=TimingResult,
            ).run(suite)
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(result.testsRun, 2)
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(result.failures[0][0].id(), Example("test_fail").id())
        lines = stream.getvalue().splitlines()
        records = [json.loads(line.split(" ", 1)[1]) for line in lines
                   if line.startswith("NOCTIS_TEST_TIMING ")]
        self.assertEqual(records, [
            {"test": Example("test_pass").id(), "seconds": 0.25},
            {"test": Example("test_fail").id(), "seconds": 0.75},
        ])
        classes = [json.loads(line.split(" ", 1)[1]) for line in lines
                   if line.startswith("NOCTIS_CLASS_TIMING ")]
        self.assertEqual(classes, [{
            "class": Example("test_pass").id().rsplit(".", 1)[0],
            "tests": 2, "seconds": 1.0,
        }])


class RunnerPartitionTests(unittest.TestCase):
    """Exercise the partition without invoking application fixtures."""

    @staticmethod
    def cases():
        """Construct standard discovery-shaped suites with distinct module identities."""
        suites = []
        for module in ("test_import_only_portfolio", "test_run_cli", "test_consumer_runtime",
                       "test_new_module", "test_other_module", "test_another_module"):
            case_type = type("Example", (unittest.TestCase,), {
                "__module__": module,
                "test_a": lambda self: None,
                "test_b": lambda self: None,
            })
            suites.append(unittest.TestSuite((case_type("test_a"), case_type("test_b"))))
        return unittest.TestSuite(suites)

    def test_partition_covers_all_cases_in_stable_module_groups(self):
        """All discovered cases occur once, with module fixture order unchanged."""
        suite = self.cases()
        expected = [case.id() for module in suite for case in module]
        shards = partition_suite(suite)
        self.assertEqual(len(shards), 3)
        self.assertTrue(all(shards))
        observed = [case.id() for shard in shards for case in shard]
        self.assertCountEqual(observed, expected)
        for module in suite:
            ids = [case.id() for case in module]
            matches = [[case.id() for case in shard if case.id() in ids] for shard in shards]
            self.assertEqual([group for group in matches if group], [ids])
        self.assertEqual(shard_plan(shards), shard_plan(partition_suite(self.cases())))
        plan = shard_plan(shards)
        self.assertEqual(plan["total_tests"], len(expected))
        self.assertEqual(sum(row["tests"] for row in plan["shards"]), len(expected))
        self.assertEqual(len({row["sha256"] for row in plan["shards"]}), 3)

    def test_partition_rejects_duplicates_and_empty_shards(self):
        """Reject ambiguous identity and configurations with missing required partitions."""
        suite = self.cases()
        duplicate = next(iter(next(iter(suite))))
        suite.addTest(duplicate)
        with self.assertRaises(ValueError):
            partition_suite(suite)
        with self.assertRaises(ValueError):
            partition_suite(unittest.TestSuite())
        with self.assertRaises(ValueError):
            partition_suite(next(iter(self.cases())))
