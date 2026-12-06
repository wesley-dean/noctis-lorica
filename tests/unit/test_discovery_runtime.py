"""Exercise independently authorized discovery using protected storage and real subprocesses."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.discovery_inventory_store import InventoryStore
from noctis_lorica.discovery_runtime import DiscoveryRuntime, DiscoveryRuntimeError
from noctis_lorica.phase_authority import PhaseAuthorityError
from noctis_lorica.run_header import new_run_id, _hash
from noctis_lorica.run_store import RunStore
from test_checkpoint import TIME

import test_phase_authority


class DiscoveryRuntimeTests(unittest.TestCase):
    """Exercise actual durable discovery with separately pinned synthetic issuer facts."""

    def setUp(self):
        """Prepare a single fully authorized fictional forge and real protected registry."""
        self.f = test_phase_authority.PhaseAuthorityTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.f.settings["instances"][0]["accounts"] = self.f.f.settings["instances"][0]["accounts"][:1]
        self.f.value = self.f.discovery_selection()

    def runtime(self):
        """Write independent fictional authority and construct the actual runtime."""
        self.f.build()
        return DiscoveryRuntime(
            scope=self.f.scope, authority_path=self.f.authority,
            authority_sha256=_hash(self.f.authority.read_bytes()), evidence_directory=self.f.evidence,
            identity=self.f.identity, current_deployment=self.f.current, current_project=self.f.f.effective,
            base_directory=Path("/etc/noctis"), validate_plugin_settings=self.f.f.validate_settings,
            environment=self.f.environment, clock=lambda: self.f.now)

    def records(self):
        """Read actual complete local registry."""
        return self.f.f.f.reader.read().records

    def next_run(self):
        """Select a distinct independently authorized original run."""
        self.f.scope = replace(self.f.scope, run_id=new_run_id(), header_sha256=None)
        self.f.value = self.f.discovery_selection()
        self.f.environment.reads.clear()

    def checkpoint(self):
        """Read the exact selected discovery checkpoint."""
        return self.f.store.load(CheckpointKey("deployment", self.f.scope.run_id, "discovery", "phase"))

    def inventory(self, result):
        """Verify durable exact references and return actual immutable inventory."""
        header = RunStore(self.f.identity, validate_plugin_settings=self.f.f.validate_settings).load(
            self.f.scope.run_id)
        checkpoint = self.checkpoint()
        self.assertEqual(checkpoint.sha256, result.checkpoint_sha256)
        self.assertEqual(checkpoint.current["attempt_id"], result.attempt_id)
        self.assertEqual(checkpoint.current["discovery_evidence"]["inventory_sha256"], result.inventory_sha256)
        observed = InventoryStore(self.f.identity, validate_plugin_settings=self.f.f.validate_settings).load(
            header, result.attempt_id, authorize=lambda *_: True, expected_sha256=result.inventory_sha256)
        self.assertEqual(observed.document()["disposition"], result.disposition)
        return observed.document()

    def test_new_run_registration_and_retained_identity(self):
        """Use complete occupancy and bootstrap claims, then preserve existing UUID/settings."""
        policy = self.f.value["selection"]["discovery"]
        policy["destinations"][0]["names"] = ["REPO"]
        policy["bootstrap"]["mappings"] = [
            {"forge_instance_id": "installation-first-one", "native_id": "99", "preferred_name": "repo-1"}]
        runtime = self.runtime()
        self.assertEqual(self.f.environment.reads, [])
        self.assertEqual(self.records(), ())
        self.assertFalse((self.f.identity.root / "runs" / self.f.scope.run_id).exists())
        result = runtime.execute()
        self.assertEqual(result.disposition, "complete")
        self.assertEqual(self.checkpoint().state, "success")
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])
        record, = self.records()
        self.assertEqual((record.allocated_name, record.initialization_state), ("repo-2", "complete"))
        candidate, = self.inventory(result)["eligible"]
        self.assertEqual(candidate["project_id"], record.project_id)
        self.assertEqual(candidate["access"][0]["credential_id"], "first-one-personal")
        self.assertEqual(candidate["observation"]["revision"]["oid"], "a" * 40)
        with self.assertRaises(DiscoveryRuntimeError):
            runtime.execute()
        path = self.f.f.f.path(record)
        settings = json.loads(path.read_bytes())
        settings["overrides"] = {"workers": 2}
        path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        previous = path.read_bytes()
        self.next_run()
        self.f.value["selection"]["discovery"].update(allow_new=False, allow_metadata=False, destinations=[])
        retained = self.runtime().execute()
        self.assertEqual(retained.disposition, "complete")
        self.assertEqual(self.records(), (record,))
        self.assertEqual(path.read_bytes(), previous)
        self.assertEqual(self.inventory(retained)["eligible"][0]["project_id"], record.project_id)
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])

    def test_exact_pending_original_header(self):
        """Select only the independently pinned existing pending checkpoint."""
        header = self.f.header()
        key = CheckpointKey("deployment", header.run_id, "discovery", "phase")
        prior = self.f.store.create(key, header_sha256=header.sha256, timestamp=TIME, schema_version=3)
        self.f.scope = replace(self.f.scope, header_sha256=header.sha256)
        self.f.value = self.f.discovery_selection()
        self.f.value["selection"]["discovery"].update(
            checkpoint_sha256=prior.sha256, new_run_audit_id=None, new_checkpoint_audit_id=None)
        result = self.runtime().execute()
        self.assertEqual(result.disposition, "complete")
        self.assertEqual(self.checkpoint().document()["history"][0], prior.current)
        self.assertEqual(self.inventory(result)["header_sha256"], header.sha256)
        with self.assertRaises((PhaseAuthorityError, DiscoveryRuntimeError)):
            self.runtime()
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])

    def test_partial_actual_discovery_preserves_independent_candidate(self):
        """Run two actual namespaces, retaining success despite failed authentication."""
        self.f.f.settings["instances"][0]["accounts"][0]["namespaces"].append("broken")
        self.f.value = self.f.discovery_selection()
        result = self.runtime().execute()
        self.assertEqual(result.disposition, "partial")
        self.assertEqual(self.checkpoint().state, "failed")
        inventory = self.inventory(result)
        self.assertEqual([row["status"] for row in inventory["coverage"]], ["complete", "failed"])
        self.assertEqual(len(inventory["eligible"]), 1)
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"] * 2)

    def test_denied_new_registration_and_conflicting_observations(self):
        """Do not create records from denied or contradictory admitted identity evidence."""
        self.f.value["selection"]["discovery"].update(allow_new=False, destinations=[])
        result = self.runtime().execute()
        self.assertEqual(result.disposition, "partial")
        self.assertEqual(self.records(), ())
        self.assertEqual(self.inventory(result)["eligible"], [])
        self.next_run()
        self.f.f.settings["instances"][0]["accounts"][0]["namespaces"].append("other")
        self.f.value = self.f.discovery_selection()
        result = self.runtime().execute()
        self.assertEqual(result.disposition, "partial")
        self.assertEqual(self.records(), ())
        self.assertEqual(self.inventory(result)["eligible"], [])

    def test_explicit_destination_conflict_and_revoked_occupancy(self):
        """Preserve known conflict; revoked occupancy never becomes an absent name."""
        policy = self.f.value["selection"]["discovery"]
        policy["destinations"][0]["names"] = ["repo"]
        policy["bootstrap"]["mappings"] = [
            {"forge_instance_id": "installation-first-one", "native_id": "42", "preferred_name": "repo"}]
        result = self.runtime().execute()
        self.assertEqual(result.disposition, "partial")
        self.assertEqual(self.records(), ())
        self.assertEqual(self.inventory(result)["eligible"], [])
        self.next_run()
        runtime = self.runtime()
        original = runtime._destinations_for

        def withdraw(source):
            """Revoke authority after selection, before any occupancy observation."""
            ports = original(source)
            self.f.authority.unlink()
            return ports

        with patch.object(runtime, "_destinations_for", side_effect=withdraw):
            with self.assertRaises(DiscoveryRuntimeError):
                runtime.execute()
        self.assertEqual(self.records(), ())
        self.assertEqual(self.checkpoint().state, "running")

    def test_missing_established_settings_are_not_recreated(self):
        """Existing incomplete evidence cannot be treated as first use."""
        self.runtime().execute()
        record, = self.records()
        path = self.f.f.f.path(record)
        path.unlink()
        self.next_run()
        with self.assertRaises(DiscoveryRuntimeError):
            self.runtime().execute()
        self.assertFalse(path.exists())
        self.assertEqual(self.records(), (record,))
        self.assertEqual(self.checkpoint().state, "running")

    def test_changed_project_settings_reject_prepared_inventory(self):
        """Recheck actual effective settings after preparation, before publication."""
        runtime = self.runtime()
        original = runtime._retention

        def change(inventory):
            """Change actual UUID settings after the initial reconciled observation."""
            record, = self.records()
            path = self.f.f.f.path(record)
            settings = json.loads(path.read_bytes())
            settings["overrides"] = {"workers": 2}
            path.write_text(json.dumps(settings), encoding="utf-8")
            return original(inventory)

        with patch.object(runtime, "_retention", side_effect=change):
            with self.assertRaises(DiscoveryRuntimeError):
                runtime.execute()
        checkpoint = self.checkpoint()
        self.assertEqual((checkpoint.state, checkpoint.current["reason"]), ("running", "prepared"))
        path = self.f.identity.root / "runs" / self.f.scope.run_id
        self.assertEqual(list(path.glob("inventory-*.json")), [])
        with self.assertRaises((PhaseAuthorityError, DiscoveryRuntimeError)):
            self.runtime()
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])

    def test_revoked_before_execution_has_no_effect(self):
        """Do not create the run or resolve a credential after independent withdrawal."""
        runtime = self.runtime()
        self.f.authority.unlink()
        with self.assertRaises(DiscoveryRuntimeError):
            runtime.execute()
        self.assertEqual(self.f.environment.reads, [])
        self.assertEqual(self.records(), ())
        self.assertFalse((self.f.identity.root / "runs" / self.f.scope.run_id).exists())
