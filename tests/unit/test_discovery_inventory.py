"""Exercise exact immutable discovery evidence and protected attempt publication."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_consolidation import consolidate_discovery
from noctis_lorica.discovery_coverage import summarize_discovery_coverage
from noctis_lorica.discovery_dispatch import DiscoveryAttempt, DiscoveryDispatch, DiscoveryExclusion
from noctis_lorica.discovery_inventory import InventoryError, build_inventory, parse_inventory
from noctis_lorica.discovery_inventory_store import (
    IndeterminateInventoryPublication, InventoryAbsent, InventoryCollision, InventoryStore, InventoryStoreError,
)
from noctis_lorica.discovery_reconciliation import EligibleProject, ProjectAvailability, ReconciledInventory
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_publication import _rename_noreplace
from noctis_lorica.page_coverage import parse_page_evidence
from noctis_lorica.project_registry import ProjectRecord, SourceBinding
from noctis_lorica.run_header import _canonical, new_run_id
from test_discovery_consolidation import _row
import test_run_store


class DiscoveryInventoryTests(unittest.TestCase):
    """Exercise original scoped evidence and actual local no-replacement storage."""

    def setUp(self):
        """Provision a fictional original run using existing run-store fixtures."""
        self.f = test_run_store.RunStoreTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        settings = json.loads(fixture.read_bytes())
        settings["storage"]["root"] = str(self.f.root)
        for item in settings["instances"]:
            item["configuration"] = {}
        settings["enabled"] = True
        self.f.effective = resolve_configuration(settings)
        self.f.configuration = capture_configuration_snapshot(self.f.effective, base_directory=Path("/etc/noctis"))
        self.header = self.f.store.create(self.f.header())
        self.configuration = ForgeConfiguration(self.f.effective.settings)
        self.attempt_id = new_run_id()
        self.store = InventoryStore(self.f.identity, timeout_seconds=0)
        self.authorize = lambda *_: True

    def dispatch(self, *, rows=(), second="success", first="success", filtered=False):
        """Build original configured scope attempts with bounded synthetic evidence."""
        attempts = []
        for instance in self.configuration.instances:
            for account in instance["accounts"]:
                for namespace in account["namespaces"]:
                    context = OperationContext(
                        self.header.deployment_id, instance["id"], "forge", "discover_repositories",
                        "request-" + instance["id"] + "-" + account["id"],
                        instance["forge_instance_id"], account["id"], namespace,
                    )
                    if not instance["enabled"]:
                        attempts.append(DiscoveryAttempt(context, "excluded", "instance_disabled"))
                    elif account["id"] == "work":
                        if second == "failure":
                            attempts.append(DiscoveryAttempt(context, "failure", "plugin_failure",
                                                             error_codes=("unavailable",)))
                        elif second != "missing":
                            attempts.append(DiscoveryAttempt(context, "success", "completed"))
                    elif first == "failure":
                        attempts.append(DiscoveryAttempt(context, "failure", "plugin_failure",
                                                         error_codes=("unavailable",)))
                    else:
                        exclusions = (DiscoveryExclusion("excluded", 1),) if filtered else ()
                        count = len(rows) + len(exclusions)
                        page = parse_page_evidence({
                            "authentication": "verified", "enumeration": "complete",
                            "reason": "completed", "pages": [
                                {"number": 1, "outcome": "received", "rows": count, "reason": "completed"},
                            ],
                        }, outcome="success", records=count)
                        attempts.append(DiscoveryAttempt(context, "success", "completed", tuple(rows),
                                                         exclusions, page))
        return DiscoveryDispatch(tuple(attempts))

    def reconciled(self, dispatch):
        """Project synthetic admitted sources into fictional initialized UUID owners."""
        consolidated = consolidate_discovery(self.configuration, dispatch)
        eligible, availability = [], []
        for source in consolidated.sources:
            record = ProjectRecord(1, self.header.deployment_id, new_run_id(), source.source, source.metadata,
                                   source.metadata.name, "active", (), (), (), ())
            eligible.append(EligibleProject(record, source))
            availability.append(ProjectAvailability(record.project_id, source.source, "observed"))
        availability.append(ProjectAvailability(new_run_id(), SourceBinding("historic-forge", "old"), "unknown"))
        return ReconciledInventory(self.header.deployment_id,
                                   summarize_discovery_coverage(self.configuration, dispatch),
                                   consolidated.complete, tuple(eligible), tuple(availability), (), ())

    def build(self, dispatch=None, attempt_id=None):
        """Build canonical evidence from the exact original fictional dispatch."""
        dispatch = self.dispatch() if dispatch is None else dispatch
        return build_inventory(self.header, self.attempt_id if attempt_id is None else attempt_id,
                               self.reconciled(dispatch), dispatch)

    def create(self, inventory):
        """Use independent fictional scope and retention checks for publication."""
        return self.store.create(self.header, inventory, authorize=self.authorize,
                                 authorize_retention=self.authorize)

    def load(self, attempt_id=None, digest=None):
        """Reopen one explicitly selected attempt through a fresh store."""
        return InventoryStore(self.f.identity).load(
            self.header, self.attempt_id if attempt_id is None else attempt_id,
            authorize=self.authorize, expected_sha256=digest)

    def test_complete_partial_missing_failed_and_filtered(self):
        """Preserve distinct coverage and required operational disposition."""
        for dispatch, disposition, statuses in (
            (self.dispatch(), "complete", ["complete_empty", "complete_empty", "excluded"]),
            (self.dispatch(filtered=True), "complete", ["complete", "complete_empty", "excluded"]),
            (self.dispatch(second="missing"), "partial", ["complete_empty", "missing", "excluded"]),
            (self.dispatch(second="failure"), "partial", ["complete_empty", "failed", "excluded"]),
            (self.dispatch(first="failure", second="failure"), "failed", ["failed", "failed", "excluded"]),
        ):
            with self.subTest(disposition=disposition, statuses=statuses):
                inventory = self.build(dispatch)
                document = inventory.document()
                self.assertEqual(document["disposition"], disposition)
                self.assertEqual([item["status"] for item in document["coverage"]], statuses)
                self.assertEqual(document["eligible"], [])

    def test_exact_candidates_references_and_availability(self):
        """Retain only resolved admitted evidence and original scoped reference IDs."""
        dispatch = self.dispatch(rows=[_row(namespace="example")], second="failure")
        inventory = self.build(dispatch)
        row = inventory.document()["eligible"][0]
        self.assertEqual(row["observation"]["revision"], {"algorithm": "sha1", "oid": "a" * 40})
        self.assertEqual(row["access"][0]["credential_id"], "forge-personal")
        self.assertEqual(row["access"][0]["request_id"], "request-forge-one-personal")
        self.assertEqual(inventory.document()["disposition"], "partial")
        self.assertEqual({item["status"] for item in inventory.document()["availability"]}, {"observed", "unknown"})
        self.assertEqual(parse_inventory(inventory.record, header=self.header, attempt_id=self.attempt_id), inventory)

    def test_invalid_provenance_scope_disclosure_and_candidate(self):
        """Reject canonical tampering, wrong attempt and invented candidate references."""
        dispatch = self.dispatch(rows=[_row(namespace="example")])
        inventory = self.build(dispatch)
        for field, value in (("schema_version", True), ("run_id", new_run_id()),
                             ("header_sha256", "0" * 64), ("attempt_id", new_run_id())):
            with self.subTest(field=field), self.assertRaises(InventoryError):
                parse_inventory(_canonical(dict(inventory.document(), **{field: value})),
                                header=self.header, attempt_id=self.attempt_id)
        for key, value in (("credential_id", "other-ref"), ("request_id", "invented"),
                           ("namespace", "other")):
            document = inventory.document()
            document["eligible"][0]["access"][0][key] = value
            with self.subTest(key=key), self.assertRaises(InventoryError):
                parse_inventory(_canonical(document), header=self.header, attempt_id=self.attempt_id)
        document = inventory.document()
        document["coverage"].pop()
        with self.assertRaises(InventoryError):
            parse_inventory(_canonical(document), header=self.header, attempt_id=self.attempt_id)
        document = inventory.document()
        document["eligible"][0]["observation"]["revision"]["oid"] = "wrong"
        with self.assertRaises(InventoryError):
            parse_inventory(_canonical(document), header=self.header, attempt_id=self.attempt_id)
        with self.assertRaises(InventoryError):
            parse_inventory(inventory.record, header=self.header, attempt_id=self.attempt_id,
                            known_credentials=("forge-personal",))
        with self.assertRaises(InventoryError):
            parse_inventory(inventory.record + b"\n", header=self.header, attempt_id=self.attempt_id)

    def test_builder_rejects_substituted_revision(self):
        """Do not admit a different valid-looking revision from another observation."""
        from dataclasses import replace

        dispatch = self.dispatch(rows=[_row(namespace="example")])
        result = self.reconciled(dispatch)
        candidate = result.eligible[0]
        changed = replace(candidate, source=replace(candidate.source, revision_oid="b" * 40))
        with self.assertRaises(InventoryError):
            build_inventory(self.header, self.attempt_id, replace(result, eligible=(changed,)), dispatch)

    def test_exclusive_publication_and_restart(self):
        """Persist exact bytes, preserve earlier attempts and reject duplicate create."""
        inventory = self.build()
        with self.assertRaises(InventoryAbsent):
            self.load()
        with self.assertRaises(InventoryStoreError):
            self.store.create(self.header, inventory, authorize=self.authorize,
                              authorize_retention=lambda *_: False)
        with self.assertRaises(InventoryAbsent):
            self.load()
        self.assertEqual(self.create(inventory), inventory)
        self.assertEqual(self.load(digest=inventory.sha256), inventory)
        directory = self.f.root / "runs" / self.header.run_id
        path = directory / ("inventory-" + self.attempt_id + ".json")
        self.assertEqual(path.read_bytes(), inventory.record)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(InventoryCollision):
            self.create(inventory)
        with self.assertRaises(InventoryStoreError):
            self.load(digest="0" * 64)
        next_attempt = self.build(attempt_id=new_run_id())
        self.assertEqual(self.create(next_attempt), next_attempt)
        self.assertEqual(self.load(next_attempt.attempt_id, next_attempt.sha256), next_attempt)
        self.assertEqual(path.read_bytes(), inventory.record)
        self.assertEqual((directory / "header.json").read_bytes(), self.header.record)
        self.assertFalse((self.f.root / "registry").exists())
        path.write_bytes(b"corrupt")
        with self.assertRaises(InventoryStoreError):
            self.load(digest=inventory.sha256)

    def test_unresolved_stage_and_rename_after_effect(self):
        """Keep interrupted staging and reconcile an observed post-rename result."""
        inventory = self.build()
        module = "noctis_lorica.discovery_inventory_store._rename_noreplace"
        with patch(module, side_effect=OSError("private failure")):
            with self.assertRaises(IndeterminateInventoryPublication):
                self.create(inventory)
        with self.assertRaises(IndeterminateInventoryPublication):
            self.load()
        with self.assertRaises(IndeterminateInventoryPublication):
            self.create(inventory)
        second = self.build(attempt_id=new_run_id())

        def after_effect(parent, source, destination):
            """Simulate a filesystem error after the actual exclusive rename."""
            _rename_noreplace(parent, source, destination)
            raise OSError("private failure")

        with patch(module, side_effect=after_effect):
            with self.assertRaises(IndeterminateInventoryPublication):
                self.create(second)
        self.assertEqual(self.load(second.attempt_id, second.sha256), second)
        with self.assertRaises(InventoryCollision):
            self.create(second)
