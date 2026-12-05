"""Exercise coordinated name allocation with real local registry and fake destinations."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from noctis_lorica.adapters.defectdojo_lookup import LookupResult
from noctis_lorica.coordinated_names import (
    AllocationRequest, CoordinatedNameError, NameClaim, NameDestination, allocate_project_names,
)
from noctis_lorica.coordination import CoordinationTimeout, FilesystemCoordinator, LockKey
from noctis_lorica.name_allocation import NameAllocationError
from noctis_lorica.project_registry import ConsumerBinding, SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.registry_reader import JsonRegistryReader, registry_marker
from noctis_lorica.storage_preflight import preflight_storage, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_METADATA = SourceMetadata("org", "Example", False)


def allow(snapshot, request, name, claims):
    """Authorize synthetic local test inputs only."""
    return True


class CoordinatedNameTests(unittest.TestCase):
    """Verify deterministic selection, serialization and conservative failures."""

    def setUp(self):
        """Create protected synthetic initialized storage for the real writer."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / ".noctis-storage-identity").write_bytes(storage_marker("deployment", _STORAGE))
        identity = preflight_storage(root, deployment_id="deployment", storage_id=_STORAGE)
        self.projects = root / "registry/projects"
        self.projects.mkdir(parents=True)
        marker = self.projects.parent / "identity"
        marker.write_bytes(registry_marker(identity, _REGISTRY))
        marker.chmod(0o600)
        (root / "locks").mkdir(mode=0o770)
        self.reader = JsonRegistryReader(identity, registry_id=_REGISTRY)
        self.writer = JsonRegistryWriter(identity, registry_id=_REGISTRY, timeout_seconds=2)
        self.coordinator = FilesystemCoordinator(identity)
        self.calls = []

    def request(self, native, lookup=None, *, forge="forge", metadata=_METADATA):
        """Build a request with one independently selected synthetic consumer."""
        if lookup is None:
            lookup = self.missing
        return AllocationRequest(SourceBinding(forge, native), metadata, (NameDestination("dd", lookup),))

    def missing(self, name):
        """Record an exhausted missing observation and prove lock ordering."""
        self.calls.append(name)
        # A separate descriptor can obtain registry coordination during I/O.
        with self.writer.transaction() as mutation:
            self.assertIsNotNone(mutation.snapshot)
        with self.assertRaises(CoordinationTimeout):
            with self.coordinator.acquire(LockKey("name-allocation"), timeout_seconds=0):
                self.fail("allocation coordination not held")
        return LookupResult("missing")

    def allocate(self, *requests, claims=(), authorize=allow):
        """Reserve through the real allocation and registry lock boundaries."""
        return allocate_project_names(
            requests, claims=claims, writer=self.writer, coordinator=self.coordinator,
            timeout_seconds=3, authorize=authorize,
        )

    def register(self, native, name):
        """Create an independently selected local reservation for the fixture."""
        with self.writer.transaction() as mutation:
            record = mutation.register(SourceBinding("forge", native), _METADATA, name)
        return record

    def test_remote_base_historical_suffix_and_stable_order(self):
        """Skip unrelated remote base and tombstoned history; reserve in source-key order."""
        retired = self.register("retired", "former")
        path = self.projects / (retired.project_id + ".json")
        document = json.loads(path.read_text())
        document["historical_names"] = ["EXAMPLE-1"]
        document["lifecycle"] = "deleted"
        path.write_text(json.dumps(document))
        prior = path.read_bytes()

        def occupancy(name):
            """Return unrelated base occupancy and otherwise a complete absence."""
            result = self.missing(name)
            return LookupResult("occupied") if name == "example" else result

        records = self.allocate(self.request("z", occupancy), self.request("a", occupancy))
        self.assertEqual([(item.source.native_id, item.allocated_name) for item in records],
                         [("a", "example-2"), ("z", "example-3")])
        self.assertEqual(self.calls, ["example", "example-2", "example-2",
                                      "example", "example-3", "example-3"])
        self.assertEqual(path.read_bytes(), prior)
        self.assertTrue(all(not item.consumer_bindings for item in records))

    def test_pending_claims_and_retained_assignments(self):
        """Protect an explicit claim outside the batch and retain a prior allocation."""
        claim = NameClaim(SourceBinding("forge", "later"), "EXAMPLE")
        first, = self.allocate(self.request("first"), claims=(claim,))
        self.assertEqual(first.allocated_name, "example-1")
        second, = self.allocate(self.request("later"), claims=(claim,))
        self.assertEqual(second.allocated_name, "EXAMPLE")
        before = tuple(self.calls)
        changed = AllocationRequest(first.source, SourceMetadata("other", "renamed", True), ())
        retained, = self.allocate(changed, claims=(NameClaim(first.source, "different"),))
        self.assertEqual(retained, first)
        self.assertEqual(tuple(self.calls), before)

    def test_explicit_conflict_never_suffixes(self):
        """Reject local case variants and remote occupied preferred names."""
        self.register("old", "EXAMPLE")
        request = self.request("new")
        with self.assertRaises(NameAllocationError):
            self.allocate(request, claims=(NameClaim(request.source, "example"),))
        self.assertEqual(self.calls, [])
        request = self.request("new", lambda name: LookupResult("occupied"))
        with self.assertRaisesRegex(CoordinatedNameError, "explicit name conflicts"):
            self.allocate(request, claims=(NameClaim(request.source, "other"),))
        self.assertIsNone(self.reader.read().by_source(request.source))

    def test_ambiguity_lookup_failure_and_changed_occupancy(self):
        """Reject unknown, bound, failed or changed destination observations."""
        def failed(name):
            """Model a failed transport without leaking its message."""
            raise RuntimeError("provider-secret-sentinel")

        binding = ConsumerBinding("dd", "project", "42", None, None)
        observations = (
            lambda name: LookupResult("ambiguous", reason="read_failed"),
            lambda name: LookupResult("bound", binding=binding),
            lambda name: LookupResult("missing", binding=binding),
            lambda name: object(),
            failed,
        )
        for lookup in observations:
            with self.subTest(lookup=lookup):
                with self.assertRaisesRegex(CoordinatedNameError, "^destination occupancy requires reconciliation$"):
                    self.allocate(self.request("new", lookup))
                self.assertEqual(self.reader.read().records, ())
        results = iter((LookupResult("missing"), LookupResult("occupied")))
        with self.assertRaisesRegex(CoordinatedNameError, "occupancy changed"):
            self.allocate(self.request("new", lambda name: next(results)))
        self.assertEqual(self.reader.read().records, ())

    def test_all_destinations_and_scope_denial(self):
        """An occupied destination cannot hide another ambiguous destination."""
        request = AllocationRequest(SourceBinding("forge", "new"), _METADATA, (
            NameDestination("dd-b", lambda name: LookupResult("ambiguous")),
            NameDestination("dd-a", lambda name: LookupResult("occupied")),
        ))
        with self.assertRaisesRegex(CoordinatedNameError, "requires reconciliation"):
            self.allocate(request)
        with self.assertRaisesRegex(CoordinatedNameError, "not authorized"):
            self.allocate(self.request("new"), authorize=lambda *args: 1)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.reader.read().records, ())

    def test_changed_registry_and_revoked_authority(self):
        """Reject stale local inventory and authority withdrawn before publication."""
        def changed(name):
            """Change another record during an unlocked lookup."""
            if not self.calls:
                self.register("concurrent", "unrelated")
            return self.missing(name)

        with self.assertRaisesRegex(CoordinatedNameError, "registry changed"):
            self.allocate(self.request("new", changed))
        self.assertIsNone(self.reader.read().by_source(SourceBinding("forge", "new")))
        checks = iter((True, True, False))
        with self.assertRaisesRegex(CoordinatedNameError, "not authorized"):
            self.allocate(self.request("new"), authorize=lambda *args: next(checks))
        self.assertIsNone(self.reader.read().by_source(SourceBinding("forge", "new")))

    def test_concurrent_allocators(self):
        """Serialize independent concurrent scopes without claiming global arrival order."""
        gate = Barrier(2)

        def worker(native):
            """Enter a distinct allocation invocation after the start gate."""
            gate.wait(timeout=5)
            result, = self.allocate(self.request(native))
            return result

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(worker, native) for native in ("a", "b")]
            results = [future.result(timeout=10) for future in futures]
        self.assertEqual({item.allocated_name for item in results}, {"example", "example-1"})
        self.assertEqual(len({item.project_id for item in results}), 2)
        self.assertEqual(set(self.reader.read().records), set(results))

    def test_bounds_and_partial_batch(self):
        """Bound remote candidate observations and preserve earlier completed records."""
        with patch("noctis_lorica.coordinated_names.MAX_REMOTE_CANDIDATES", 2):
            with self.assertRaisesRegex(CoordinatedNameError, "budget exhausted"):
                self.allocate(self.request("new", lambda name: LookupResult("occupied")))
        with self.assertRaises(CoordinatedNameError):
            self.allocate(self.request("z", lambda name: LookupResult("ambiguous")), self.request("a"))
        snapshot = self.reader.read()
        self.assertEqual(len(snapshot.records), 1)
        self.assertEqual(snapshot.records[0].source.native_id, "a")
