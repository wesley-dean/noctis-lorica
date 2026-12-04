"""Exercise the pure continuation policy using independently classified fixtures."""

import unittest

from noctis_lorica.continuation import (
    ProcessingOutcome, WorkScope, decide_continuation,
)


class ContinuationTests(unittest.TestCase):
    """Verify failure contributions, scope escalation and conditional admission."""

    def test_localized_failures(self) -> None:
        """Permit independent work after contained account/project/analyzer/import failures."""
        for scope in (WorkScope.ACCOUNT, WorkScope.PROJECT, WorkScope.ANALYZER, WorkScope.IMPORT):
            for outcome in (ProcessingOutcome.LOCAL_FAILURE, ProcessingOutcome.LOCAL_PARTIAL):
                for required in (True, False):
                    with self.subTest(scope=scope, outcome=outcome, required=required):
                        decision = decide_continuation(outcome, scope, required=required)
                        self.assertIs(decision.outcome, outcome)
                        self.assertIs(decision.affected_scope, scope)
                        self.assertTrue(decision.failed)
                        self.assertTrue(decision.stop_affected)
                        self.assertTrue(decision.permits_independent_work(
                            independent=True, authorized=True, integrity_verified=True,
                        ))

    def test_shared_integrity(self) -> None:
        """Escalate corrupt registry, wrong storage and failed locks from every scope."""
        for outcome in (
            ProcessingOutcome.REGISTRY_FAILURE, ProcessingOutcome.STORAGE_FAILURE,
            ProcessingOutcome.COORDINATION_FAILURE, ProcessingOutcome.UNKNOWN_INTEGRITY,
        ):
            for scope in WorkScope:
                for required in (True, False):
                    with self.subTest(outcome=outcome, scope=scope, required=required):
                        decision = decide_continuation(outcome, scope, required=required)
                        self.assertIs(decision.outcome, outcome)
                        self.assertIs(decision.affected_scope, WorkScope.DEPLOYMENT)
                        self.assertTrue(decision.failed)
                        self.assertTrue(decision.stop_affected)
                        self.assertFalse(decision.permits_independent_work(
                            independent=True, authorized=True, integrity_verified=True,
                        ))

    def test_authorization_denial(self) -> None:
        """Never mask revocation as exclusion, including optional candidates."""
        for scope in WorkScope:
            for required in (True, False):
                with self.subTest(scope=scope, required=required):
                    decision = decide_continuation(
                        ProcessingOutcome.AUTHORIZATION_DENIED, scope, required=required,
                    )
                    self.assertTrue(decision.failed)
                    self.assertTrue(decision.stop_affected)
                    self.assertIs(decision.affected_scope, scope)
                    self.assertEqual(decision.independent_eligible, scope is not WorkScope.DEPLOYMENT)

    def test_expected_exclusion(self) -> None:
        """Skip legitimate exclusions without erasing outstanding required work."""
        for scope in WorkScope:
            for required in (True, False):
                with self.subTest(scope=scope, required=required):
                    decision = decide_continuation(
                        ProcessingOutcome.EXPECTED_EXCLUSION, scope, required=required,
                    )
                    self.assertEqual(decision.failed, required)
                    self.assertTrue(decision.stop_affected)
                    self.assertEqual(decision.independent_eligible, scope is not WorkScope.DEPLOYMENT)

    def test_complete(self) -> None:
        """Treat verified completion independently of security posture."""
        for scope in WorkScope:
            for required in (True, False):
                with self.subTest(scope=scope, required=required):
                    decision = decide_continuation(
                        ProcessingOutcome.COMPLETE, scope, required=required,
                    )
                    self.assertIs(decision.affected_scope, scope)
                    self.assertFalse(decision.failed)
                    self.assertFalse(decision.stop_affected)
                    self.assertTrue(decision.independent_eligible)

    def test_independence_conditions(self) -> None:
        """Require explicit true for all three independent-work conditions."""
        decision = decide_continuation(
            ProcessingOutcome.LOCAL_FAILURE, WorkScope.PROJECT, required=True,
        )
        for independent in (True, False, None, 1):
            for authorized in (True, False, None, 1):
                for integrity_verified in (True, False, None, 1):
                    with self.subTest(independent=independent, authorized=authorized,
                                      integrity_verified=integrity_verified):
                        self.assertEqual(
                            decision.permits_independent_work(
                                independent=independent, authorized=authorized,
                                integrity_verified=integrity_verified,
                            ),
                            independent is True and authorized is True and integrity_verified is True,
                        )

    def test_invalid_or_uncontained_classifications(self) -> None:
        """Fail closed on malformed inputs or supposedly local deployment failures."""
        for outcome, scope, required in (
            ("complete", WorkScope.PROJECT, True),
            (ProcessingOutcome.COMPLETE, "project", True),
            (ProcessingOutcome.COMPLETE, WorkScope.PROJECT, 0),
            (None, WorkScope.PROJECT, True),
            (ProcessingOutcome.LOCAL_FAILURE, WorkScope.DEPLOYMENT, True),
            (ProcessingOutcome.LOCAL_PARTIAL, WorkScope.DEPLOYMENT, False),
        ):
            with self.subTest(outcome=outcome, scope=scope, required=required):
                decision = decide_continuation(outcome, scope, required=required)
                self.assertIs(decision.outcome, ProcessingOutcome.UNKNOWN_INTEGRITY)
                self.assertIs(decision.affected_scope, WorkScope.DEPLOYMENT)
                self.assertTrue(decision.failed)
                self.assertTrue(decision.stop_affected)
                self.assertFalse(decision.independent_eligible)
