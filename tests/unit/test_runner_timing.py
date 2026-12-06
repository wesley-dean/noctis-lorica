"""Verify optional timing diagnostics do not change unittest results."""

import io
import json
import unittest
from unittest.mock import patch

from run_tests import TimingResult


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
