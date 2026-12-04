"""Verify explicit operational completion and preservation of outcome history."""

import unittest

from noctis_lorica.continuation import ProcessingOutcome, WorkScope
from noctis_lorica.outcome_aggregation import (
    AggregationError, ExpectedWork, OperationalStatus, UnresolvedOutcome,
    WorkHistory, WorkKey, aggregate_outcomes,
)

_RUN = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"


class OutcomeAggregationTests(unittest.TestCase):
    """Exercise required-work coverage without vendor or security posture inputs."""

    def setUp(self) -> None:
        """Declare independently identified synthetic phase and stream obligations."""
        self.discovery = ExpectedWork(WorkKey("deployment", _RUN, "discovery", "account"), WorkScope.ACCOUNT, True)
        self.analyzer = ExpectedWork(WorkKey("deployment", _RUN, "scan", "analyzer"), WorkScope.ANALYZER, True)
        self.delivery = ExpectedWork(WorkKey("deployment", _RUN, "consume", "delivery"), WorkScope.IMPORT, True)
        self.excluded = ExpectedWork(WorkKey("deployment", _RUN, "scan", "excluded"), WorkScope.PROJECT, False)
        self.expected = (self.discovery, self.analyzer, self.delivery, self.excluded)

    def summarize(self, histories: tuple[WorkHistory, ...], *, verified: bool = True):
        """Aggregate synthetic histories against the explicit expected plan.

        :param histories: Ordered trusted outcome projections.
        :param verified: Whether expected coverage is established.
        :returns: Current operational result.
        """
        return aggregate_outcomes(
            deployment_id="deployment", run_id=_RUN, expected=self.expected,
            histories=histories, plan_verified=verified,
        )

    def complete(self) -> tuple[WorkHistory, ...]:
        """Represent validated complete observations and a legitimate exclusion."""
        return (
            WorkHistory(self.discovery.key, (ProcessingOutcome.COMPLETE,)),
            WorkHistory(self.analyzer.key, (ProcessingOutcome.COMPLETE,)),
            WorkHistory(self.delivery.key, (ProcessingOutcome.COMPLETE,)),
            WorkHistory(self.excluded.key, (ProcessingOutcome.EXPECTED_EXCLUSION,)),
        )

    def test_complete_observations(self) -> None:
        """Complete observations have no finding-count input to the decision."""
        result = self.summarize(self.complete())
        self.assertIs(result.status, OperationalStatus.SUCCESS)
        self.assertFalse(any(unit.failed for unit in result.units))

    def test_failed_and_partial_observations(self) -> None:
        """Fail partial discovery or failed analyzer despite independently valid delivery."""
        for index, outcome in (
            (0, ProcessingOutcome.LOCAL_PARTIAL),
            (1, ProcessingOutcome.LOCAL_FAILURE),
            (2, UnresolvedOutcome.INDETERMINATE),
            (2, ProcessingOutcome.AUTHORIZATION_DENIED),
            (1, ProcessingOutcome.STORAGE_FAILURE),
        ):
            with self.subTest(index=index, outcome=outcome):
                histories = list(self.complete())
                histories[index] = WorkHistory(self.expected[index].key, (outcome,))
                result = self.summarize(tuple(histories))
                self.assertIs(result.status, OperationalStatus.FAILURE)
                self.assertTrue(result.units[index].failed)
                self.assertFalse(result.units[(index + 1) % 3].failed)

    def test_missing_and_unresolved(self) -> None:
        """Never promote absent or unresolved required evidence to completion."""
        result = self.summarize(self.complete()[1:])
        self.assertIs(result.status, OperationalStatus.FAILURE)
        self.assertIsNone(result.units[0].history)
        for state in UnresolvedOutcome:
            with self.subTest(state=state):
                result = self.summarize((
                    WorkHistory(self.discovery.key, (state,)), *self.complete()[1:],
                ))
                self.assertIs(result.status, OperationalStatus.FAILURE)

    def test_exclusions_and_optional_work(self) -> None:
        """Distinguish policy skips from outstanding obligations and admitted failures."""
        result = self.summarize(self.complete()[:-1])
        self.assertIs(result.status, OperationalStatus.SUCCESS)
        self.assertIsNone(result.units[-1].history)
        result = self.summarize((
            WorkHistory(self.discovery.key, (ProcessingOutcome.EXPECTED_EXCLUSION,)),
            *self.complete()[1:],
        ))
        self.assertIs(result.status, OperationalStatus.FAILURE)
        for outcome in (ProcessingOutcome.AUTHORIZATION_DENIED, ProcessingOutcome.LOCAL_FAILURE,
                        UnresolvedOutcome.PENDING):
            with self.subTest(outcome=outcome):
                result = self.summarize((
                    *self.complete()[:-1], WorkHistory(self.excluded.key, (outcome,)),
                ))
                self.assertIs(result.status, OperationalStatus.FAILURE)

    def test_recovered_attempt(self) -> None:
        """Report current completion while retaining original failure evidence."""
        for earlier in (ProcessingOutcome.LOCAL_FAILURE, UnresolvedOutcome.INDETERMINATE):
            with self.subTest(earlier=earlier):
                history = WorkHistory(self.delivery.key, (
                    UnresolvedOutcome.RUNNING, earlier, ProcessingOutcome.COMPLETE,
                ))
                result = self.summarize((*self.complete()[:2], history, self.complete()[-1]))
                self.assertIs(result.status, OperationalStatus.SUCCESS)
                self.assertIs(result.units[2].history, history)
                self.assertIs(result.units[2].history.outcomes[1], earlier)

    def test_plan_verification(self) -> None:
        """Require independent coverage evidence, including for an empty plan."""
        self.assertIs(self.summarize(self.complete(), verified=False).status, OperationalStatus.FAILURE)
        for verified in (True, False):
            with self.subTest(verified=verified):
                result = aggregate_outcomes(
                    deployment_id="deployment", run_id=_RUN, expected=(), histories=(),
                    plan_verified=verified,
                )
                self.assertIs(result.status, OperationalStatus.SUCCESS if verified else OperationalStatus.FAILURE)

    def test_invalid_evidence(self) -> None:
        """Reject duplicate, unknown, cross-run and malformed histories."""
        other = WorkKey("deployment", "bbbbbbbb-bbbb-4bbb-abbb-bbbbbbbbbbbb", "scan", "analyzer")
        unknown = WorkKey("deployment", _RUN, "scan", "other")
        for histories in (
            (*self.complete(), self.complete()[0]),
            (*self.complete(), WorkHistory(other, (ProcessingOutcome.COMPLETE,))),
            (*self.complete(), WorkHistory(unknown, (ProcessingOutcome.COMPLETE,))),
            (WorkHistory(self.discovery.key, ()),),
            (WorkHistory(self.discovery.key, ("complete",)),),
        ):
            with self.subTest(histories=histories), self.assertRaises(AggregationError):
                self.summarize(histories)
        with self.assertRaises(AggregationError):
            aggregate_outcomes(
                deployment_id="deployment", run_id=_RUN,
                expected=(self.discovery, self.discovery), histories=(), plan_verified=True,
            )
        with self.assertRaises(AggregationError):
            self.summarize(self.complete(), verified=1)
