"""Verify the shared operational CLI output boundary without integration work."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

from noctis_lorica.errors import ApplicationError
from noctis_lorica.operational_cli import emit_operational_result
from noctis_lorica.outcome_aggregation import OperationalStatus


class OperationalCliTests(unittest.TestCase):
    """Check the fixed status translation independently of the phase fixtures."""

    def test_complete_and_incomplete_output(self):
        """Preserve rendered output and return a nonzero incomplete-work result."""
        for boundary in ("phase", "consume", "run"):
            for state, expected in ((OperationalStatus.SUCCESS, 0), (OperationalStatus.FAILURE, 1)):
                with self.subTest(boundary=boundary, status=state):
                    stdout, stderr = io.StringIO(), io.StringIO()
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        actual = emit_operational_result(state, '{"status":"' + str(state) + '"}', boundary=boundary)
                    self.assertEqual(actual, expected)
                    self.assertEqual(stdout.getvalue(), '{"status":"' + str(state) + '"}\n')
                    self.assertEqual(bool(stderr.getvalue()), bool(expected))
                    if expected:
                        self.assertIn("incomplete; inspect result and durable state", stderr.getvalue())

    def test_unknown_status_never_publishes_result(self):
        """Reject unvalidated statuses without printing an apparent success."""
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            with self.assertRaises(ApplicationError):
                emit_operational_result("success", '{"status":"success"}', boundary="run")
        self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
