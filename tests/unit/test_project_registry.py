"""Exercise pure registry identities and malformed records without integrations."""

import unittest
from dataclasses import FrozenInstanceError, asdict, replace
from uuid import UUID

from noctis_lorica.project_registry import (
    ConsumerBinding, RegistryValidationError, SourceBinding, SourceMetadata,
    ProjectRecord, new_project_id, parse_project_record, validate_registry_records,
)


def project() -> ProjectRecord:
    """Return an independent synthetic project with current and retired bindings."""
    return ProjectRecord(
        1, "deployment", "11111111-1111-4111-8111-111111111111",
        SourceBinding("forge-a", "007"), SourceMetadata("org/sub", "repo", False),
        "repo", "active", (ConsumerBinding("dd", "project", "7", None, None),),
        (SourceBinding("forge-old", "4"),), (), ("former",),
    )


def document() -> dict:
    """Return a decoded JSON-shaped fixture, with tuple collections as arrays."""
    value = asdict(project())
    del value["lifecycle_history"]
    del value["source_migration_history"]
    del value["name_reconciliation_history"]
    del value["initialization_state"]
    for key in ("consumer_bindings", "historical_sources", "historical_consumers", "historical_names"):
        value[key] = list(value[key])
    return value


class RegistryTests(unittest.TestCase):
    """Verify identities, closed decoded shapes and complete snapshot invariants."""

    def test_uuid_and_rename(self):
        """A metadata replacement retains UUID and native identity; records are frozen."""
        record = project()
        renamed = replace(record, metadata=SourceMetadata("other", "new", True))
        self.assertEqual(renamed.project_id, record.project_id)
        self.assertEqual(renamed.source, record.source)
        self.assertEqual(renamed.lifecycle, "active")
        self.assertEqual(renamed.metadata.canonical_path, "other/new")
        with self.assertRaises(FrozenInstanceError):
            record.project_id = new_project_id()
        with self.assertRaises(FrozenInstanceError):
            record.source.native_id = "different"
        candidates = [new_project_id() for _ in range(32)]
        self.assertEqual(len(set(candidates)), 32)
        self.assertTrue(all(UUID(value).version == 4 for value in candidates))

    def test_decode_is_independent(self):
        """Decoded input can change without changing the validated record."""
        value = document()
        record = parse_project_record(value, deployment_id="deployment")
        self.assertEqual(record, project())
        value["source"]["native_id"] = "changed"
        value["historical_names"].append("changed")
        self.assertEqual(record, project())
        # Ignore incidental hexadecimal digits in the default object address.
        self.assertRegex(repr(record.source),
                         r"^<noctis_lorica\.project_registry\.SourceBinding object at 0x[0-9a-fA-F]+>$")

    def test_bad_records(self):
        """Invalid version, UUID, lifecycle, shape and nested data fail closed."""
        for field, bad in (("schema_version", True), ("schema_version", 2),
                           ("project_id", "00000000-0000-0000-0000-000000000000"),
                           ("project_id", "AAAAAAAA-AAAA-4AAA-AAAA-AAAAAAAAAAAA"),
                           ("lifecycle", []), ("deployment_id", "other"),
                           ("source", {"forge_instance_id": "forge", "native_id": 7}),
                           ("metadata", {"namespace": "org/..", "name": "repo", "archived": False}),
                           ("allocated_name", " secret "), ("historical_names", {}),
                           ("extra", "unexpected")):
            with self.subTest(field=field, bad=bad):
                value = document()
                value[field] = bad
                with self.assertRaises(RegistryValidationError):
                    parse_project_record(value, deployment_id="deployment")
        with self.assertRaises(RegistryValidationError):
            replace(project(), historical_sources=[])

    def test_scoped_source_and_global_reservations(self):
        """Exact native IDs on different installations are independent; tombstones reserve keys."""
        first = replace(project(), lifecycle="deleted")
        second = replace(project(), project_id=new_project_id(), source=SourceBinding("forge-b", "007"),
                         allocated_name="new", consumer_bindings=(), historical_sources=(), historical_names=())
        validate_registry_records((first, second), deployment_id="deployment")
        for conflict in (replace(second, project_id=first.project_id),
                         replace(second, source=first.source),
                         replace(second, source=first.historical_sources[0]),
                         replace(second, allocated_name="former"),
                         replace(second, consumer_bindings=first.consumer_bindings),
                         replace(second, deployment_id="other")):
            with self.assertRaises(RegistryValidationError):
                validate_registry_records((first, conflict), deployment_id="deployment")

    def test_consumer_slots_and_history(self):
        """Kinds and instances scope native IDs; current slots and retired IDs cannot collide."""
        stream = ConsumerBinding("dd", "stream", "7", "scanner", "analyzer")
        other = ConsumerBinding("other-dd", "stream", "7", "scanner", "analyzer")
        record = replace(project(), consumer_bindings=project().consumer_bindings + (stream, other))
        validate_registry_records((record,), deployment_id="deployment")
        for kwargs in ({"consumer_bindings": (stream, replace(stream, native_id="8"))},
                       {"consumer_bindings": (stream, replace(stream, analyzer_id="other"))},
                       {"historical_consumers": (stream,)},
                       {"historical_sources": (record.source,)},
                       {"historical_names": (record.allocated_name,)}):
            with self.assertRaises(RegistryValidationError):
                replace(record, **kwargs)
        with self.assertRaises(RegistryValidationError):
            replace(stream, scanner_instance_id=None)
        with self.assertRaises(RegistryValidationError):
            replace(stream, kind="context")


if __name__ == "__main__":
    unittest.main()
