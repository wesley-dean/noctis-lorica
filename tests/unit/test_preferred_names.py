"""Exercise explicit name resolution with synthetic deployment and registry data."""

import copy
import unittest
from dataclasses import replace

from noctis_lorica.preferred_names import PreferredNameError, resolve_preferred_name
from noctis_lorica.project_configuration import ProjectConfigurationError
from noctis_lorica.project_registry import ProjectRecord, SourceBinding, SourceMetadata

_FIRST = "11111111-1111-4111-8111-111111111111"
_SECOND = "22222222-2222-4222-8222-222222222222"
_A = SourceBinding("forge-a", "007")
_B = SourceBinding("forge-b", "007")


def record(source=_A, project_id=_FIRST, name="assigned"):
    """Return a synthetic registered identity with a historical name."""
    return ProjectRecord(1, "deployment", project_id, source, SourceMetadata("org", "repo", False),
                         name, "active", (), (), (), ("former",))


def mapping(source, name):
    """Return one explicit bootstrap declaration."""
    return {"forge_instance_id": source.forge_instance_id, "native_id": source.native_id,
            "preferred_name": name}


def bootstrap(*mappings):
    """Return the decoded bootstrap document."""
    return {"schema_version": 1, "deployment_id": "deployment", "mappings": list(mappings)}


def project(name=None, project_id=_FIRST):
    """Return UUID-keyed settings with an optional preferred-name request."""
    return {"schema_version": 1, "deployment_id": "deployment", "project_id": project_id,
            "overrides": {} if name is None else {"preferred_name": name}}


class PreferredNamesTests(unittest.TestCase):
    """Verify phase precedence, local collisions and immutable assignments."""

    def setUp(self):
        """Supply a synthetic validated-settings context with two installations."""
        self.deployment = {"deployment_id": "deployment", "instances": [
            {"kind": "forge", "id": "account-a", "forge_instance_id": "forge-a"},
            {"kind": "forge", "id": "account-b", "forge_instance_id": "forge-b"},
        ]}

    def resolve(self, source=_A, records=(), **kwargs):
        """Resolve against explicit fixture context without I/O."""
        return resolve_preferred_name(source, deployment=self.deployment, records=records, **kwargs)

    def test_initial_requests(self):
        """Same native ID in two installations resolves independently."""
        config = bootstrap(mapping(_A, "First"), mapping(_B, "Second"))
        self.assertEqual(self.resolve().action, "automatic")
        self.assertEqual(self.resolve(bootstrap=config).action, "preferred")
        self.assertEqual(self.resolve(bootstrap=config).requested_name, "First")
        self.assertEqual(self.resolve(_B, bootstrap=config).requested_name, "Second")
        self.assertIsNone(self.resolve(bootstrap=config).project_id)

    def test_existing_assignment_and_drift(self):
        """No override retains assignment; changed bootstrap is advisory drift."""
        existing = record()
        self.assertEqual(self.resolve(records=(existing,)).action, "retain")
        same = self.resolve(records=(existing,), bootstrap=bootstrap(mapping(_A, "assigned")))
        self.assertEqual(same.action, "retain")
        drift = self.resolve(records=(existing,), bootstrap=bootstrap(mapping(_A, "new")))
        self.assertEqual((drift.action, drift.project_id, drift.allocated_name, drift.requested_name),
                         ("bootstrap_drift", _FIRST, "assigned", "new"))
        self.assertEqual(existing.allocated_name, "assigned")

    def test_uuid_override_precedence(self):
        """Only UUID settings request reconciliation; bootstrap never overrides them."""
        existing = record()
        config = bootstrap(mapping(_A, "bootstrap-name"))
        result = self.resolve(records=(existing,), bootstrap=config, project=project("uuid-name"))
        self.assertEqual((result.action, result.requested_name), ("reconcile", "uuid-name"))
        self.assertEqual(self.resolve(records=(existing,), bootstrap=config,
                                      project=project("assigned")).action, "retain")
        self.assertEqual(self.resolve(records=(existing,), bootstrap=config,
                                      project=project()).action, "bootstrap_drift")
        self.assertNotIn("uuid-name", repr(result))

    def test_conflicts_and_tombstones(self):
        """Current and historical names are reserved regardless of lifecycle."""
        for lifecycle in ("active", "archived", "deleted"):
            existing = replace(record(), lifecycle=lifecycle)
            for name in ("assigned", "former"):
                with self.subTest(lifecycle=lifecycle, name=name), self.assertRaises(PreferredNameError):
                    self.resolve(_B, (existing,), bootstrap=bootstrap(mapping(_B, name)))
            with self.assertRaises(PreferredNameError):
                self.resolve(records=(existing,), project=project("former"))
        with self.assertRaises(PreferredNameError):
            self.resolve(records=(record(),), project=project("pending"),
                         bootstrap=bootstrap(mapping(_B, "pending")))
        with self.assertRaises(ProjectConfigurationError):
            self.resolve(bootstrap=bootstrap(mapping(_A, "same"), mapping(_B, "same")))

    def test_identity_and_input_preservation(self):
        """Reject foreign settings and historical source reuse without editing inputs."""
        existing = replace(record(), historical_sources=(_B,))
        config = bootstrap(mapping(_A, "new"))
        settings = project("other")
        before = copy.deepcopy((config, settings, self.deployment))
        self.resolve(records=(existing,), bootstrap=config, project=settings)
        self.assertEqual((config, settings, self.deployment), before)
        with self.assertRaises(ProjectConfigurationError):
            self.resolve(records=(existing,), project=project("new", _SECOND))
        with self.assertRaises(PreferredNameError):
            self.resolve(project=settings)
        with self.assertRaises(PreferredNameError):
            self.resolve(_B, (existing,))
        with self.assertRaises(PreferredNameError):
            self.resolve(SourceBinding("unknown", "007"))


if __name__ == "__main__":
    unittest.main()
