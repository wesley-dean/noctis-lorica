"""Exercise discovery-to-registry composition with actual local storage and fake occupancy."""

import json
import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

from noctis_lorica.coordinated_names import NameClaim, NameDestination
from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_dispatch import DiscoveryAttempt, DiscoveryDispatch
from noctis_lorica.discovery_reconciliation import DiscoveryReconciliationError, reconcile_discovery
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_mutation import LifecycleCommand
from test_discovery_consolidation import _row
import test_discovery_consolidation
import test_project_registration


class DiscoveryReconciliationTests(unittest.TestCase):
    """Exercise protected in-memory planning across real registration boundaries."""

    def setUp(self):
        """Reuse real initialized registry and synthetic configured forge declarations."""
        self.f = test_project_registration.ProjectRegistrationTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        config = test_discovery_consolidation.DiscoveryConsolidationTests()
        config.setUp()
        self.settings = config.settings
        self.settings["deployment_id"] = "deployment"
        self.settings["instances"] = self.settings["instances"][:1]
        self.settings["instances"][0]["accounts"] = self.settings["instances"][0]["accounts"][:1]
        self.settings["instances"][0]["accounts"][0]["namespaces"] = ["org", "other"]
        self.authorize = Mock(return_value=True)
        self.retain = Mock(return_value=True)
        self.destinations = Mock(return_value=(NameDestination("dd", self.f.lookup),))
        self.disabled = set()

    def configuration(self, record):
        """Return independently selected synthetic effective policy for the owner."""
        value = deepcopy(self.settings)
        if record is not None and record.project_id in self.disabled:
            value["enabled"] = False
        return ForgeConfiguration(value)

    @staticmethod
    def attempt(namespace, rows=(), outcome="success"):
        """Construct one synthetic independently admitted account observation."""
        context = OperationContext(
            "deployment", "first", "forge", "discover_repositories", "discover-" + namespace,
            forge_instance_id="forge-one", account_id="alpha", namespace=namespace,
        )
        return DiscoveryAttempt(context, outcome, "fixture", tuple(rows))

    def run_discovery(self, *attempts, claims=()):
        """Compose the actual registration/reconciliation with authorized fake evidence."""
        return reconcile_discovery(
            self.f.identity, registry_id="bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
            discovery_configuration=ForgeConfiguration(self.settings), dispatch=DiscoveryDispatch(attempts),
            claims=claims, current_deployment=lambda: self.settings, current_configuration=self.configuration,
            destinations_for=self.destinations, authorize_source=self.authorize, authorize_inventory=self.retain,
            authorize_allocation=lambda *_: True, authorize_initialization=lambda *_: True,
            timeout_seconds=0,
        )

    def complete(self, *rows, claims=()):
        """Supply complete synthetic coverage of both configured namespaces."""
        return self.run_discovery(self.attempt("org", rows), self.attempt("other"), claims=claims)

    def test_new_rename_recreation_and_operator_settings(self):
        """Keep original UUID and name through rename; reused path with new ID is distinct."""
        initial = self.complete(_row("42", "repo"))
        self.assertTrue(initial.complete)
        record = initial.eligible[0].record
        self.assertEqual(record.initialization_state, "complete")
        path = self.f.path(record)
        settings = json.loads(path.read_bytes())
        settings["overrides"] = {"workers": 2}
        path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        before = path.read_bytes()
        self.f.lookup.reset_mock()
        result = self.complete(_row("42", "renamed"), _row("99", "repo"))
        self.assertTrue(result.complete)
        known, recreated = (item.record for item in result.eligible)
        self.assertEqual(known.project_id, record.project_id)
        self.assertEqual(known.allocated_name, record.allocated_name)
        self.assertEqual(known.metadata.name, "renamed")
        self.assertNotEqual(recreated.project_id, record.project_id)
        self.assertEqual(recreated.allocated_name, "repo-1")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual({row.status for row in result.availability}, {"observed"})

    def test_inactive_and_absent_partial(self):
        """Never reactivate tombstones or infer availability from a missing attempt."""
        first = self.complete(_row("42"), _row("43", "other-repo"), _row("44", "gone"))
        a, b, c = (item.record for item in first.eligible)
        for record, action in ((a, "archive"), (b, "delete")):
            with self.f.writer.transaction() as transaction:
                transaction.transition(record, LifecycleCommand(
                    record.deployment_id, record.project_id, action, "operator", "fixture"),
                    authorize=lambda *_: True)
        prior = self.f.reader.read().records
        self.f.lookup.reset_mock()
        result = self.run_discovery(self.attempt("org", [_row("42"), _row("43", "other-repo")],
                                                outcome="partial"))
        self.assertFalse(result.complete)
        self.assertFalse(result.coverage.complete)
        self.assertEqual(result.eligible, ())
        availability = {item.project_id: item.status for item in result.availability}
        self.assertEqual(availability, {a.project_id: "observed", b.project_id: "observed", c.project_id: "unknown"})
        self.assertEqual(self.f.reader.read().records, prior)
        self.f.lookup.assert_not_called()

    def test_partial_independent_sources_and_missing_scope(self):
        """Admit a valid independent source without inventing complete account coverage."""
        result = self.run_discovery(self.attempt("org", [_row("42")]))
        self.assertFalse(result.complete)
        self.assertFalse(result.coverage.complete)
        self.assertEqual(len(result.eligible), 1)
        self.assertEqual(result.eligible[0].record.source, SourceBinding("forge-one", "42"))

    def test_name_conflict_and_independent_registration(self):
        """A definite explicit conflict does not prevent independent eligible work."""
        first = self.complete(_row("42", "repo"))
        claim = NameClaim(SourceBinding("forge-one", "43"), first.eligible[0].record.allocated_name)
        result = self.complete(_row("43", "new"), _row("44", "independent"), claims=(claim,))
        self.assertFalse(result.complete)
        self.assertEqual([(item.reason, item.count) for item in result.failures], [("name_conflict", 1)])
        self.assertEqual([item.record.source.native_id for item in result.eligible], ["44"])
        self.assertIsNone(self.f.reader.read().by_source(SourceBinding("forge-one", "43")))

    def test_retention_denial_and_project_disabled(self):
        """Deny unauthorized sources and exclude independently disabled project work."""
        first = self.complete(_row("42"))
        owner = first.eligible[0].record
        self.disabled.add(owner.project_id)
        self.authorize.side_effect = lambda record, source, context: source.source.native_id != "43"
        result = self.complete(_row("42"), _row("43", "denied"))
        self.assertFalse(result.complete)
        self.assertEqual(result.eligible, ())
        self.assertIn("project_policy_excluded", [item.reason for item in result.exclusions])
        self.assertIn("source_authority_incomplete", [item.reason for item in result.failures])
        self.assertIsNone(self.f.reader.read().by_source(SourceBinding("forge-one", "43")))

    def test_empty_and_unresolved_revision(self):
        """Register admitted source identities without manufacturing a resolved revision."""
        result = self.complete(_row("42", "empty", source_state="empty", revision=None, default_branch=None),
                               _row("43", "unresolved", source_state="unresolved", revision=None))
        self.assertFalse(result.complete)
        self.assertEqual(result.eligible, ())
        self.assertEqual(len(self.f.reader.read().records), 2)
        self.assertIn("empty_source", [item.reason for item in result.exclusions])
        self.assertIn("unresolved_revision", [item.reason for item in result.failures])

    def test_conflicting_observation_and_shared_stop(self):
        """Withhold ambiguous rows and propagate shared registry/publication failures."""
        existing = self.complete(_row("42")).eligible[0].record
        result = self.complete(_row("42"), _row("42", "conflicting"))
        self.assertFalse(result.complete)
        self.assertEqual(result.eligible, ())
        self.assertEqual(result.availability[0].status, "unknown")
        self.assertEqual(self.f.reader.read().records, (existing,))
        self.retain.return_value = False
        with self.assertRaises(DiscoveryReconciliationError):
            self.complete(_row("99"))
        self.retain.return_value = True
        with patch("noctis_lorica.project_registration._create", side_effect=DiscoveryReconciliationError("uncertain")):
            with self.assertRaises(DiscoveryReconciliationError):
                self.complete(_row("99"), _row("98", "later"))
        self.assertIsNone(self.f.reader.read().by_source(SourceBinding("forge-one", "99")))
