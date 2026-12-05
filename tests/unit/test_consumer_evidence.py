"""Exercise protected independently issued consumer evidence and local corroboration."""

import copy
import tempfile
import unittest
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.consumer_authority import ConsumerAuthorityError
from noctis_lorica.consumer_evidence import ConsumerEvidence, _METHODS, _claim
from noctis_lorica.run_header import _canonical, _hash
from plugin_conformance import installed_plugin

import test_consumer_authority

_START = "2026-12-05T20:00:00Z"
_END = "2026-12-05T23:00:00Z"
_NOW = datetime(2026, 12, 5, 21, tzinfo=timezone.utc)


class ConsumerEvidenceTests(unittest.TestCase):
    """Use actual local protected state and independently selected issuer records."""

    def setUp(self):
        """Build source/registry fixture and actual inert installed consumer."""
        self.fixture = test_consumer_authority.ConsumerAuthorityTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.value = copy.deepcopy(self.fixture.value)
        self.current = copy.deepcopy(self.fixture.current)
        consumer = self.value["consumer"]
        manifest = _canonical({"schema_version": 1, "id": consumer["plugin_id"],
                               "name": "Synthetic consumer", "version": "1",
                               "type": "consumer", "contract_version": 1,
                               "entrypoint": "plugin", "capabilities": ["consume_sarif"],
                               "requirements": {"executables": []}})
        executable = b"#!/bin/sh\nexit 99\n"
        context = installed_plugin(manifest, executable)
        self.plugin = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.current["plugins"]["search_paths"] = [str(self.plugin.search_root)]
        self.current["plugins"]["excluded_roots"] = []
        consumer.update(manifest_sha256=_hash(manifest), executable_sha256=_hash(executable))
        self.value["current_deployment_sha256"] = _hash(_canonical(self.current))
        self.scope = self.fixture.scope
        self.identity = self.fixture.f.identity
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "evidence"
        self.directory.mkdir(mode=0o700)
        self.authority_path = self.root / "authority.json"
        self.now = _NOW

    def write(self, path, value):
        """Publish exact synthetic protected administrative bytes."""
        raw = _canonical(value)
        path.write_bytes(raw)
        path.chmod(0o600)
        return _hash(raw)

    def build(self, *, edit=None):
        """Construct independent fictional issuer records before pinning the plan.

        Fixture payloads are deterministic copies of known synthetic observations,
        not an example of how production evidence should be generated.
        """
        value = copy.deepcopy(self.value)
        provisional = self.fixture.parse(value)
        records = {}
        for reference in provisional.references:
            path, name = reference.path, reference.path[-1]
            basis = {"system_id": "fixture-system", "record_id": "fixture-record"}
            if name == "protection":
                basis.update(supervisor_id="supervisor", ownership_control_id="ownership",
                             retention_control_id="retention", egress_control_id="egress",
                             deadline_control_id="deadline", installation_control_id="installation")
            elif name == "containment_policy":
                basis.update(supervisor_id="supervisor", isolation_policy_id="isolation",
                             stop_policy_id="stop")
            elif path[-2] == "initialize":
                basis.update(supervisor_id="supervisor", complete_history_record_id="history",
                             no_prior_intent_record_id="no-prior-intent")
            record = {"schema_version": 1, "scope": asdict(self.scope),
                      "claim_path": list(path), "issuer": "fixture-issuer",
                      "method": _METHODS[name], "observed_at": _START,
                      "expires_at": _END, "basis": basis,
                      "observation": _claim(value, path)}
            if edit is not None:
                edit(path, record)
            digest = _hash(_canonical(record))
            records[path] = self.directory / (digest + ".json")
            self.write(records[path], record)
            target = value if len(path) == 2 else value[path[0]][int(path[1])]
            target[path[-2]][name] = digest
        plan = self.fixture.parse(value)
        authority = {"schema_version": 1, "scope": asdict(self.scope),
                     "plan_sha256": plan.sha256, "issued_at": _START, "expires_at": _END,
                     "supervisor_id": "supervisor",
                     "issuers": {ref.path[-1]: "fixture-issuer" for ref in plan.references}}
        digest = self.write(self.authority_path, authority)
        reader = ConsumerEvidence(plan, authority_path=self.authority_path, authority_sha256=digest,
                                  evidence_directory=self.directory, identity=self.identity,
                                  current_deployment=lambda: self.current, clock=lambda: self.now)
        return plan, reader, records, authority

    @staticmethod
    def reference(plan, name):
        """Select one exact fixture claim by its final path component."""
        return next(ref for ref in plan.references if ref.path[-1] == name)

    def test_all_protected_observations(self):
        """Verify actual local facts and independent administrative records without writes."""
        plan, reader, _, _ = self.build()
        storage = Path(self.identity.root)
        before = {str(p.relative_to(storage)): p.read_bytes() for p in storage.rglob("*") if p.is_file()}
        with patch("noctis_lorica.environment_credentials.EnvironmentCredentialProvider.resolve") as resolve:
            for ref in plan.references:
                with self.subTest(path=ref.path):
                    self.assertTrue(reader.verify(plan, ref))
            resolve.assert_not_called()
        after = {str(p.relative_to(storage)): p.read_bytes() for p in storage.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.fixture.f.f.factory.assert_not_called()

    def test_withdrawal_expiry_and_changed_config(self):
        """Every current guard fails when authority is removed, altered or expired."""
        plan, reader, _, authority = self.build()
        ref = self.reference(plan, "stream_authority")
        self.assertTrue(reader.current(plan, ref))
        self.now = datetime(2026, 12, 5, 23, tzinfo=timezone.utc)
        self.assertFalse(reader.current(plan, ref))
        self.now = _NOW
        self.current["policy"]["allowed_consumers"] = []
        self.assertFalse(reader.current(plan, ref))
        self.current["policy"]["allowed_consumers"] = ["dd"]
        self.assertTrue(reader.current(plan, ref))
        authority["supervisor_id"] = "replacement"
        self.write(self.authority_path, authority)
        self.assertFalse(reader.current(plan, ref))
        self.authority_path.unlink()
        self.assertFalse(reader.current(plan, ref))

    def test_exact_issuer_scope_and_payload(self):
        """An independently pinned but contradictory record must not pass."""
        def reject(field, replacement):
            def edit(path, record):
                if path[-1] == "current_source":
                    record[field] = replacement
            plan, reader, _, _ = self.build(edit=edit)
            self.assertFalse(reader.verify(plan, self.reference(plan, "current_source")))

        reject("issuer", "untrusted")
        reject("claim_path", ["evidence", "operation_authority"])
        reject("observation", {"project_id": self.value["projects"][0]["project_id"]})
        reject("expires_at", "2026-12-05T20:30:00Z")
        reject("scope", dict(asdict(self.scope), consumer_instance_id="other"))
        reject("basis", {"system_id": "fixture-system"})

    def test_protected_files_and_local_drift(self):
        """Missing control evidence, changed plugin and absent manifest fail closed."""
        plan, reader, records, _ = self.build()
        ref = self.reference(plan, "installation")
        self.assertTrue(reader.verify(plan, ref))
        self.plugin.executable.write_bytes(b"#!/bin/sh\nexit 98\n")
        self.assertFalse(reader.verify(plan, ref))
        fresh = self.reference(plan, "freshness")
        self.assertTrue(reader.verify(plan, fresh))
        stream = self.value["streams"][0]
        artifact = stream["artifact"]
        manifest = (Path(self.identity.root) / "reports" / stream["project_id"]
                    / artifact["run_id"] / artifact["generation_id"] / "manifest.json")
        manifest.unlink()
        self.assertFalse(reader.verify(plan, fresh))
        proof = records[("evidence", "protection")]
        proof.chmod(0o666)
        self.assertFalse(reader.current(plan, fresh))
        proof.unlink()
        self.assertFalse(reader.current(plan, fresh))

    def test_initialization_requires_actual_absence(self):
        """Reject initialization evidence contradicting an existing checkpoint or order."""
        row = self.value["streams"][0]
        row["checkpoint_sha256"] = None
        row["initialize"]["checkpoint"] = "c" * 64
        row["initialize"]["ordering"] = "c" * 64
        plan, reader, _, _ = self.build()
        self.assertFalse(reader.verify(plan, self.reference(plan, "checkpoint")))
        self.assertFalse(reader.verify(plan, self.reference(plan, "ordering")))
        self.fixture.f.f.factory.assert_not_called()

    def test_wrong_authority_pin(self):
        """The candidate cannot select its own current authority bytes."""
        plan, _, _, _ = self.build()
        with self.assertRaises(ConsumerAuthorityError):
            ConsumerEvidence(plan, authority_path=self.authority_path, authority_sha256="0" * 64,
                             evidence_directory=self.directory, identity=self.identity,
                             current_deployment=lambda: self.current, clock=lambda: self.now)
