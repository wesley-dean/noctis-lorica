"""Exercise actual protected phase authority and exact deferred forge credentials."""

import copy
import json
import socket
import tempfile
import unittest
from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_evidence import unresolved_discovery_evidence
from noctis_lorica.generation_order import initialize_generation_order
from noctis_lorica.phase_authority import PhaseAuthority, PhaseAuthorityError, PhaseScope, _CLAIMS, _projection
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry
from noctis_lorica.project_eligibility import ProjectWork
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.run_header import _canonical, _hash, build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from noctis_lorica.scan_evidence import unresolved_evidence
from noctis_lorica.source_reconciliation import SourceObservation
from test_checkpoint import start
from test_intelligence_selection import trivy_selection
from test_managed_discovery import TIME

import test_managed_discovery

_START = "2026-12-05T20:00:00Z"
_END = "2026-12-06T00:00:00Z"
_NOW = datetime(2026, 12, 5, 21, tzinfo=timezone.utc)


class _Environment(Mapping):
    """Expose only explicitly selected synthetic forge credentials."""

    def __init__(self):
        """Retain keyed access history, not an ambient environment."""
        self.reads = []
        self.value = "synthetic-value-first-one-personal"

    def __getitem__(self, key):
        """Track the exact selected read; reject any unrelated lookup."""
        self.reads.append(key)
        if key != "NOCTIS_SECRET_PERSONAL":
            raise KeyError(key)
        return self.value

    def __iter__(self):
        """Fail if a caller enumerates credentials."""
        raise AssertionError("ambient environment enumeration")

    def __len__(self):
        """Fail if a caller sizes the credential environment."""
        raise AssertionError("ambient environment enumeration")


class PhaseAuthorityTests(unittest.TestCase):
    """Use protected original fixtures and independently pinned synthetic issuer observations."""

    def setUp(self):
        """Install synthetic plugins and prepare actual local protected registry."""
        self.m = test_managed_discovery.ManagedDiscoveryTests()
        self.m.setUp()
        self.addCleanup(self.m.doCleanups)
        self.f = self.m.f
        self.identity = self.m.identity
        # The checkout test only authorizes a request, not an executable
        # checkout. Expose the capability on the inert synthetic installation.
        bindings = [item.binding for item in self.m.registry.instances()]
        registrations = self.m.registry.instances()
        forge = next(item.registration for item in registrations if item.binding.kind == "forge")
        manifest = json.loads(forge.manifest_path.read_bytes())
        manifest["capabilities"].append("checkout")
        forge.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        paths = sorted({str(item.registration.manifest_path.parent.parent) for item in registrations})
        self.f.settings["plugins"]["search_paths"] = paths
        self.f.settings["plugins"]["excluded_roots"] = [str(self.m.control)]
        self.m.registry = InMemoryPluginRegistry(
            discover_plugins([Path(p) for p in paths], excluded_roots=[self.m.control]), bindings)
        self.registry = self.m.registry
        self.store = CheckpointStore(self.identity, validate_plugin_settings=self.f.validate_settings)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.evidence = self.root / "evidence"
        self.evidence.mkdir(mode=0o700)
        self.authority = self.root / "authority.json"
        self.environment = _Environment()
        self.now = _NOW
        self.scope = PhaseScope("deployment", self.identity.storage_id, self.m.registry_id,
                                new_run_id(), "discovery", None)
        self.value = self.discovery_selection()

    def current(self):
        """Read current resolved settings from the actual fixture."""
        return self.f.effective().settings

    def forge_rows(self):
        """Build the independently selected exact fictional forge scopes."""
        rows = []
        for item in self.current()["instances"]:
            if item["kind"] != "forge" or not item["enabled"]:
                continue
            for account in item["accounts"]:
                for namespace in account["namespaces"]:
                    rows.append({"instance_id": item["id"], "installation_id": item["forge_instance_id"],
                                 "account_id": account["id"], "namespace": namespace,
                                 "credential_id": account["credential_id"],
                                 "environment_name": "NOCTIS_SECRET_" + account["id"].upper(),
                                 "configuration_sha256": _hash(_canonical(item["configuration"]))})
        return rows

    def discovery_selection(self):
        """Supply exact independently selected discovery coverage and occupancy declarations."""
        selection = {"configuration_sha256": _hash(_canonical(self.current())),
                     "plugin_identity_sha256": _hash(capture_run_identity(
                         self.registry, deployment_id="deployment", run_id=self.scope.run_id).record()),
                     "control_directory": str(self.m.control), "nonsecret": {"LC_ALL": "C"},
                     "forge_scopes": self.forge_rows(), "scan": None,
                     "discovery": {"checkpoint_sha256": None, "new_run_audit_id": "new-run",
                         "new_checkpoint_audit_id": "new-checkpoint",
                         "bootstrap": {"schema_version": 1, "deployment_id": "deployment", "mappings": []},
                         "allow_new": True, "allow_metadata": True, "recover_pending": [],
                         "destinations": [{"instance_id": "dd", "configuration_sha256": _hash(_canonical({})),
                                           "visibility_record_id": "observed-visibility", "names": ["occupied"]}]}}
        return {"schema_version": 1, "scope": asdict(self.scope), "issued_at": _START,
                "expires_at": _END, "supervisor_id": "supervisor", "selection": selection, "evidence": {}}

    def write(self, path, value):
        """Publish exact fictional protected authority bytes."""
        raw = _canonical(value)
        path.write_bytes(raw)
        path.chmod(0o600)
        return _hash(raw)

    def build(self, *, edit=None, publish_only=False, **overrides):
        """Write synthetic independent evidence before pinning the selected authority.

        Projection copies known fixture facts; production issuers must
        independently obtain their observations, not echo candidate data.
        With publish_only, return the protected constructor inputs without
        instantiating ordinary authority for a derived run.
        """
        value = copy.deepcopy(self.value)
        for claim in _CLAIMS:
            basis = {"system_id": "fixture-source", "record_id": "fixture-record"}
            if claim == "protection":
                basis.update(supervisor_id="supervisor", ownership_control_id="ownership",
                    retention_control_id="retention", egress_control_id="egress", deadline_control_id="deadline",
                    installation_control_id="installation", containment_policy_id="containment",
                    former_writer_control_id="former-writer")
            if claim == "phase_policy":
                basis.update(supervisor_id="supervisor", initialization_audit_id="initialization",
                             source_authority_record_id="source-authority")
                if self.scope.phase == "discovery":
                    basis.update(allocation_visibility_record_id="allocation", bootstrap_coverage_record_id="bootstrap")
                else:
                    basis.update(inventory_authority_record_id="inventory", resource_budget_record_id="budget",
                                 daemon_control_id="daemon")
            if claim == "phase_policy" and value["schema_version"] == 2:
                basis["intelligence_control_id"] = "fixture-intelligence-control"
            proof = {"schema_version": value["schema_version"], "scope": asdict(self.scope), "claim": claim, "issuer": "fixture-issuer",
                     "observed_at": _START, "expires_at": _END, "basis": basis,
                     "observation": _projection(value, claim)}
            if edit:
                edit(claim, proof)
            digest = _hash(_canonical(proof))
            self.write(self.evidence / (digest + ".json"), proof)
            value["evidence"][claim] = {"issuer": "fixture-issuer", "sha256": digest}
        digest = self.write(self.authority, value)
        options = dict(scope=self.scope, authority_path=self.authority, authority_sha256=digest,
                       evidence_directory=self.evidence, identity=self.identity, current_deployment=self.current,
                       current_project=self.f.effective, validate_plugin_settings=self.f.validate_settings,
                       environment=self.environment, clock=lambda: self.now)
        options.update(overrides)
        return options if publish_only else PhaseAuthority(**options)

    def header(self):
        """Create exact new original run only in the fixture, not authority selection."""
        header = build_run_header(storage_id=self.identity.storage_id, created_at=TIME,
            configuration=capture_configuration_snapshot(self.f.effective(), base_directory=Path("/etc/noctis"),
                validate_plugin_settings=self.f.validate_settings),
            plugins=capture_run_identity(self.registry, deployment_id="deployment", run_id=self.scope.run_id),
            phases=("discovery", "scan"), inventory_run_id=self.scope.run_id, inventory_sha256=None,
            validate_plugin_settings=self.f.validate_settings)
        return RunStore(self.identity, validate_plugin_settings=self.f.validate_settings).create(header)

    def start_discovery(self, authority):
        """Publish actual synthetic running discovery intent under existing boundaries."""
        header = self.header() if authority.header is None else authority.header
        attempt = new_run_id()
        self.assertTrue(authority.authorize_run(header, attempt))
        key = CheckpointKey("deployment", header.run_id, "discovery", "phase")
        pending = self.store.create(key, header_sha256=header.sha256, timestamp=TIME, schema_version=3)
        running = self.store.update(key, expected_sha256=pending.sha256,
            event=dict(start(pending, attempt_id=attempt), discovery_evidence=unresolved_discovery_evidence()))
        self.assertEqual(running.state, "running")
        return header

    @staticmethod
    def discovery_request():
        """Construct the exact fictional dispatcher request and correlation context."""
        context = OperationContext("deployment", "first-one", "forge", "discover_repositories",
            "discovery-fixture", "installation-first-one", "personal", "org")
        request = {"contract_version": 1, "request_id": context.request_id, "instance_id": context.instance_id,
                   "operation": context.operation, "configuration": {}, "parameters": {
                       "scope": {"forge_instance_id": context.forge_instance_id,
                                 "account_id": context.account_id, "namespace": context.namespace},
                       "coverage_detail": "pages-v1"}}
        return context, request

    @staticmethod
    def observation():
        """Return the actual fictional normalized repository observation."""
        return {"native_id": "42", "namespace": "org", "name": "repo", "canonical_path": "org/repo",
                "clone_url": "https://forge.example.invalid/org/repo.git", "default_branch": "main",
                "source_state": "resolved", "revision": {"algorithm": "sha1", "oid": "a" * 40},
                "archived": False, "fork": False, "private": True}

    def test_read_only_startup_and_exact_discovery_grant(self):
        """Observe existing protected state; defer secret read until exact running grant."""
        before = {str(p.relative_to(self.identity.root)): p.read_bytes()
                  for p in self.identity.root.rglob("*") if p.is_file()}
        with patch("subprocess.Popen", side_effect=AssertionError("process execution")) as process:
            authority = self.build()
            self.assertTrue(authority.current())
            self.assertIsNone(authority.header)
            self.assertEqual(self.environment.reads, [])
            after = {str(p.relative_to(self.identity.root)): p.read_bytes()
                     for p in self.identity.root.rglob("*") if p.is_file()}
            self.assertEqual(before, after)
            context, request = self.discovery_request()
            self.assertIsNone(authority.authorize_discovery(context, request, "first-one-personal"))
            self.start_discovery(authority)
            wrong = copy.deepcopy(request)
            wrong["parameters"]["scope"]["namespace"] = "other"
            self.assertIsNone(authority.authorize_discovery(context, wrong, "first-one-personal"))
            self.assertIsNone(authority.authorize_discovery(context, request, "unrelated"))
            self.assertFalse(authority.authorize_observation(context, self.observation()))
            grant = authority.authorize_discovery(context, request, "first-one-personal")
            self.assertIsNotNone(grant)
            self.assertEqual(grant.context, context)
            self.assertEqual(self.environment.reads, [])
            self.assertIsNone(authority.resolve("unrelated", context=context))
            self.assertEqual(self.environment.reads, [])
            self.environment.value = "rotated-fixture-secret"
            self.assertEqual(authority.resolve(grant.credential_id, context=context), self.environment.value)
            self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_PERSONAL"])
            self.assertTrue(authority.authorize_observation(context, self.observation()))
            self.assertFalse(authority.authorize_observation(context, dict(self.observation(), archived=True)))
            self.assertIsNone(authority.resolve(grant.credential_id, context=context))
            self.assertIsNone(authority.authorize_discovery(context, request, grant.credential_id))
            scanner = OperationContext("deployment", "scanner-one", "scanner", "scan", "scanner-fixture",
                                       project_id=new_run_id(), generation_id=new_run_id())
            self.assertIsNone(authority.resolve(grant.credential_id, context=scanner))
            process.assert_not_called()

    def test_revocation_before_credential_resolution(self):
        """Withdraw actual protected authority after grant selection; no lookup is allowed."""
        authority = self.build()
        self.start_discovery(authority)
        context, request = self.discovery_request()
        grant = authority.authorize_discovery(context, request, "first-one-personal")
        self.assertIsNotNone(grant)
        self.authority.unlink()
        self.assertFalse(authority.current())
        self.assertIsNone(authority.resolve(grant.credential_id, context=context))
        self.assertEqual(self.environment.reads, [])

    def test_missing_wrong_or_expired_independent_evidence(self):
        """Fail closed when independently pinned evidence is incomplete or contradicts scope."""
        for field, changed in (("issuer", "other"), ("claim", "installation"),
                               ("expires_at", "2026-12-05T20:30:00Z"), ("observation", {})):
            def edit(claim, proof):
                if claim == "operation":
                    proof[field] = changed
            with self.subTest(field=field), self.assertRaises(PhaseAuthorityError):
                self.build(edit=edit)
        authority = self.build()
        self.now = datetime(2026, 12, 6, tzinfo=timezone.utc)
        self.assertFalse(authority.current())
        self.now = _NOW
        digest = self.value["selection"]["configuration_sha256"]
        self.value["selection"]["configuration_sha256"] = "0" * 64
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value["selection"]["configuration_sha256"] = digest
        self.assertEqual(self.environment.reads, [])

    def test_configuration_installation_and_coverage_drift(self):
        """Detect missing scope, missing destination, changed policy and actual installed bytes."""
        original = copy.deepcopy(self.value)
        self.value["selection"]["forge_scopes"].pop()
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value = copy.deepcopy(original)
        self.value["selection"]["discovery"]["destinations"] = []
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value = original
        authority = self.build()
        self.f.settings["policy"]["include_private"] = False
        self.assertFalse(authority.current())
        self.f.settings["policy"]["include_private"] = True
        self.assertTrue(authority.current())
        forge = next(item.registration for item in self.registry.instances() if item.binding.kind == "forge")
        forge.executable_path.write_bytes(b"#!/bin/sh\nexit 99\n")
        self.assertFalse(authority.current())
        self.assertEqual(self.environment.reads, [])

    def test_exact_pending_existing_discovery(self):
        """Existing pending checkpoint selection is exact; no terminal or absent substitution."""
        header = self.header()
        key = CheckpointKey("deployment", header.run_id, "discovery", "phase")
        pending = self.store.create(key, header_sha256=header.sha256, timestamp=TIME, schema_version=3)
        self.scope = PhaseScope("deployment", self.identity.storage_id, self.m.registry_id,
                                header.run_id, "discovery", header.sha256)
        self.value = self.discovery_selection()
        self.value["selection"]["discovery"].update(checkpoint_sha256=pending.sha256,
                                                   new_run_audit_id=None, new_checkpoint_audit_id=None)
        authority = self.build()
        self.assertEqual(authority.header, header)
        self.value["selection"]["discovery"]["checkpoint_sha256"] = "0" * 64
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.assertEqual(self.environment.reads, [])

    def scan_selection(self):
        """Create actual managed original discovery evidence before read-only scan selection."""
        scanner_settings = next(
            item for item in self.f.settings["instances"] if item["id"] == "scanner-one"
        )
        scanner_settings["configuration"]["execution_identity"] = {"uid": 1000, "gid": 1000}
        header = self.m.header()
        result = self.m.execute(self.m.manager(header), header)
        self.scope = PhaseScope("deployment", self.identity.storage_id, self.m.registry_id,
                                header.run_id, "scan", header.sha256)
        # Observe original protected inventory through the existing store.
        from noctis_lorica.discovery_inventory_store import InventoryStore
        inventory = InventoryStore(self.identity, validate_plugin_settings=self.f.validate_settings).load(
            header, result.attempt_id, authorize=lambda *_: True, expected_sha256=result.inventory_sha256)
        candidate, = inventory.document()["eligible"]
        record = self.f.f.reader.read().by_id(candidate["project_id"])
        (self.identity.root / "reports").mkdir(mode=0o700, exist_ok=True)
        executable = self.root / "docker"
        executable.write_bytes(b"#!/bin/sh\nexit 99\n")
        executable.chmod(0o700)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        socket_path = self.root / "daemon.sock"
        sock.bind(str(socket_path))
        config = self.root / "docker-config"
        config.mkdir(mode=0o700)
        selection = self.discovery_selection()["selection"]
        selection["discovery"] = None
        access = candidate["access"][0]
        selection["forge_scopes"] = [row for row in selection["forge_scopes"]
                                     if row["credential_id"] == access["credential_id"]]
        effective = self.f.effective(record)
        scanner = next(i for i in effective.settings["instances"] if i["id"] == "scanner-one")
        row = {"project_id": record.project_id, "candidate_sha256": _hash(_canonical(candidate)),
               "project_settings_sha256": _hash(_canonical(load_project_settings(self.identity, record))),
               "effective_sha256": _hash(_canonical(effective.settings)), "disposition": "scan",
               "access": access, "generation_id": new_run_id(), "checkpoint_sha256": None,
               "expected_analyzers": ["REPOSITORY_TRIVY"],
               "image": {"repository_digest": "sha256:" + "a" * 64, "local_image_id": "sha256:" + "b" * 64,
                         "declared_version": "fixture", "configuration_sha256": _hash(Path(
                             scanner["configuration"]["config_path"]).read_bytes())},
               "initialize": {"checkpoint": "new-checkpoint", "ordering": "new-order",
                              "report_parent": "new-report-parent"}, "retry_audit_id": None}
        selection["scan"] = {"scanner_instance_id": "scanner-one", "plugin_id": "example-scanner",
            "workspace_root": self.current()["storage"]["workspace_root"], "workers": 1,
            "runtime": {"executable": str(executable), "socket": str(socket_path), "config_directory": str(config)},
            "execution_identity": {"uid": 1000, "gid": 1000},
            "discovery_checkpoint_sha256": result.checkpoint_sha256, "inventory_attempt_id": result.attempt_id,
            "inventory_sha256": result.inventory_sha256, "projects": [row]}
        self.value = {"schema_version": 1, "scope": asdict(self.scope), "issued_at": _START, "expires_at": _END,
                      "supervisor_id": "supervisor", "selection": selection, "evidence": {}}
        return header, inventory, candidate, record, row

    def test_prepared_intelligence_bound_to_original_scan_intent(self):
        """Select new exact metadata under v2 without enabling managed execution."""
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        pins = trivy_selection(Path(temporary.name))
        configured = next(i["configuration"] for i in self.f.settings["instances"]
                          if i["id"] == "scanner-one")
        configured.update(image="ghcr.io/oxsecurity/megalinter-security",
                          prepared_intelligence=pins)
        header, _, _, record, _ = self.scan_selection()
        self.value["schema_version"] = 2
        self.value["selection"]["scan"]["prepared_intelligence"] = copy.deepcopy(pins)
        selected = self.build()
        self.assertEqual(selected.header, header)
        self.assertEqual(selected.document()["selection"]["scan"]["prepared_intelligence"], pins)
        self.assertEqual(selected.scanner_identity(record.project_id).selected.settings.prepared_intelligence,
                         _canonical(pins))
        saved = copy.deepcopy(self.value)
        self.value["schema_version"] = 1
        del self.value["selection"]["scan"]["prepared_intelligence"]
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value = copy.deepcopy(saved)
        self.value["selection"]["scan"]["prepared_intelligence"]["minimum_free_bytes"] = 2
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value = copy.deepcopy(saved)
        self.value["selection"]["scan"]["projects"][0]["expected_analyzers"] = ["REPOSITORY_SEMGREP"]
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.value = copy.deepcopy(saved)
        self.now = datetime(2026, 12, 5, 21, 30, tzinfo=timezone.utc)
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        # Historical bytes remain readable after the selected intelligence expires.
        self.assertEqual(RunStore(self.identity, validate_plugin_settings=self.f.validate_settings).load(
            header.run_id, expected_sha256=header.sha256), header)

    def test_scan_scope_and_actual_checkout_grant(self):
        """Select complete exact original inventory, YAML and running scan; deny cross-phase access."""
        header, inventory, candidate, record, row = self.scan_selection()
        with patch("subprocess.Popen", side_effect=AssertionError("process execution")) as process:
            authority = self.build()
            self.assertEqual(authority.inventory, inventory)
            self.assertEqual(authority.header, header)
            self.assertEqual(authority.scanner_identity(record.project_id).configuration_sha256,
                             row["image"]["configuration_sha256"])
            self.assertEqual(authority.document()["selection"]["scan"]["execution_identity"],
                             {"uid": 1000, "gid": 1000})
            context, request = self.discovery_request()
            self.assertIsNone(authority.authorize_discovery(context, request, "first-one-personal"))
            self.assertEqual(self.environment.reads, [])
            # Simulate governed later runtime creating only the authorized local
            # order/checkpoint and report parent. Authority selection did not.
            initialize_generation_order(self.identity, record.project_id, "scanner-one", authorize_empty=lambda _: True)
            (self.identity.root / "reports" / record.project_id / header.run_id).mkdir(mode=0o700, parents=True)
            key = CheckpointKey("deployment", header.run_id, "scan", "scan",
                                project_id=record.project_id, instance_id="scanner-one")
            pending = self.store.create(key, header_sha256=header.sha256, timestamp=TIME, schema_version=2)
            running = self.store.update(key, expected_sha256=pending.sha256,
                event=dict(start(pending, generation={"run_id": header.run_id, "generation_id": row["generation_id"],
                    "manifest_sha256": None, "artifact_path": None, "artifact_sha256": None}),
                    scan_evidence=unresolved_evidence(row["expected_analyzers"])))
            self.assertEqual(running.state, "running")
            scratch = Path(self.value["selection"]["scan"]["workspace_root"]) / new_run_id()
            scratch.mkdir(mode=0o700)
            workspace = scratch / "source"
            workspace.mkdir(mode=0o700)
            observation = candidate["observation"]
            source = SourceBinding(**candidate["source"])
            observed = SourceObservation(source, SourceMetadata(observation["namespace"], observation["name"],
                observation["archived"]), observation["clone_url"], observation["default_branch"],
                observation["fork"], observation["private"])
            ref = row["access"]
            original = OperationContext("deployment", ref["instance_id"], "forge", "discover_repositories",
                ref["request_id"], ref["installation_id"], ref["account_id"], ref["namespace"])
            work = ProjectWork("deployment", record.project_id, source, "checkout", ref["instance_id"], "checkout-fixture", True)
            request = {"contract_version": 1, "request_id": work.request_id, "instance_id": work.instance_id,
                       "operation": "checkout", "configuration": {}, "parameters": {
                           "scope": {"forge_instance_id": ref["installation_id"], "account_id": ref["account_id"],
                                     "namespace": ref["namespace"]},
                           "native_id": source.native_id, "clone_url": observation["clone_url"],
                           "revision": observation["revision"], "workspace": str(workspace)}}
            wrong = copy.deepcopy(request)
            wrong["parameters"]["revision"]["oid"] = "b" * 40
            self.assertIsNone(authority.authorize_checkout(record, work, original, observed, wrong, ref["credential_id"]))
            self.assertEqual(self.environment.reads, [])
            grant = authority.authorize_checkout(record, work, original, observed, request, ref["credential_id"])
            self.assertIsNotNone(grant)
            self.assertEqual(grant.context.operation, "checkout")
            self.assertEqual(grant.context.native_id, source.native_id)
            self.assertEqual(authority.resolve(grant.credential_id, context=grant.context), self.environment.value)
            self.assertIsNone(authority.resolve(grant.credential_id, context=grant.context))
            self.assertEqual(self.environment.reads, ["NOCTIS_SECRET_PERSONAL"])
            process.assert_not_called()

    def test_scan_missing_coverage_and_contradictory_initialization(self):
        """Reject omitted original project, mismatched candidate or actual prior order."""
        _, _, _, record, row = self.scan_selection()
        self.assertTrue(self.build().current())
        selection = self.value["selection"]["scan"]
        selection["projects"] = []
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        selection["projects"] = [row]
        digest = row["candidate_sha256"]
        row["candidate_sha256"] = "0" * 64
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        row["candidate_sha256"] = digest
        initialize_generation_order(self.identity, record.project_id, "scanner-one", authorize_empty=lambda _: True)
        with self.assertRaises(PhaseAuthorityError):
            self.build()
        self.assertEqual(self.environment.reads, [])
