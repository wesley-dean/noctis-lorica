"""Exercise real protected scan composition with offline synthetic executable providers."""

import json
import os
import shutil
import socket
import subprocess
import sys
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.discovery_inventory_store import InventoryStore
from noctis_lorica.generation_inspection import inspect_generation
from noctis_lorica.outcome_aggregation import OperationalStatus
from noctis_lorica.phase_authority import PhaseAuthorityError, PhaseScope
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_registry import InMemoryPluginRegistry
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.run_header import _canonical, _hash, new_run_id
from noctis_lorica.scan_runtime import ProtectedScanSupervisor, ScanRuntime, ScanRuntimeError
from test_phase_authority import _START, _END

import test_discovery_dispatch
import test_phase_authority


class ScanRuntimeTests(unittest.TestCase):
    """Use original durable inventory, actual Git verification and synthetic local processes."""

    def setUp(self):
        """Prepare protected storage and an independent fictional supervisor."""
        self.f = test_phase_authority.PhaseAuthorityTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.supervision = self.f.root / "supervision"
        self.supervision.mkdir(mode=0o700)
        self.observer = ProtectedScanSupervisor(self.supervision)
        self.claims = []
        self.deny = set()
        self.bad_claim = None
        self.stale_claim = None

    def git(self, repo, *args):
        """Run a local fixture-only Git operation without ambient configuration."""
        executable = shutil.which("git", path=os.defpath)
        self.assertIsNotNone(executable)
        return subprocess.run([executable, "-C", str(repo), *args], check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={"PATH": os.defpath, "HOME": str(self.f.root), "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C"}).stdout.decode().strip()

    def repository(self, name):
        """Construct a real detached SHA-1 commit for synthetic exact checkout."""
        repo = self.f.root / ("origin-" + name)
        repo.mkdir(mode=0o700)
        self.git(repo, "init", "--object-format=sha1", "--initial-branch=main")
        (repo / "content.txt").write_text(name + "\n", encoding="utf-8")
        self.git(repo, "add", "content.txt")
        self.git(repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-m", "fixture")
        oid = self.git(repo, "rev-parse", "HEAD")
        self.git(repo, "checkout", "--detach", oid)
        return str(repo), oid

    def install(self, *, multiple=False, partial=False, severe=False):
        """Install pinned synthetic forge and scanner executables before discovery."""
        self.origins = {"42": self.repository("first")}
        if multiple:
            self.origins["43"] = self.repository("second")
        installations = self.f.registry.instances()
        bindings = [item.binding for item in installations]
        forge = next(item.registration for item in installations if item.binding.kind == "forge")
        scanner = next(item.registration for item in installations if item.binding.kind == "scanner")
        executable = test_discovery_dispatch._executable("first").decode()
        executable = executable.replace("import sys\n", "import sys\nimport shutil\nfrom pathlib import Path\n", 1)
        checkout = """
if request["operation"] == "checkout":
    params = request["parameters"]
    origins = ORIGINS
    origin, oid = origins[params["native_id"]]
    assert params["revision"] == {"algorithm": "sha1", "oid": oid}
    workspace = Path(params["workspace"])
    assert workspace.name == "source" and not list(workspace.iterdir())
    shutil.copytree(Path(origin) / ".git", workspace.parent / "git")
    (workspace.parent / "git").chmod(0o700)
    (workspace.parent / "home").mkdir(mode=0o700)
    shutil.copy2(Path(origin) / "content.txt", workspace / "content.txt")
    response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    print(json.dumps(dict(response, outcome="success", errors=[], result=params)))
    sys.exit(0)
""".replace("ORIGINS", repr(self.origins))
        # Checkout response excludes clone_url under the existing forge protocol.
        checkout = checkout.replace("result=params", 'result={key: params[key] for key in ("scope", "native_id", "revision", "workspace")}')
        executable = executable.replace('assert request["operation"] == "discover_repositories"', checkout
                                        + '\nassert request["operation"] == "discover_repositories"', 1)
        executable = executable.replace('"oid": "a" * 40', '"oid": ' + repr(self.origins["42"][1]), 1)
        if multiple:
            executable = executable.replace('rows = [] if scope["namespace"] == "empty" else [row]',
                'rows = [] if scope["namespace"] == "empty" else [row, dict(row, native_id="43", '
                'name="second", canonical_path=scope["namespace"] + "/second", '
                'clone_url="https://forge.example.invalid/" + scope["namespace"] + "/second.git", '
                'revision={"algorithm": "sha1", "oid": ' + repr(self.origins["43"][1]) + '})]', 1)
        forge.executable_path.write_text(executable, encoding="utf-8")
        scanner_code = """import json
import os
import sys
from pathlib import Path

request = json.load(sys.stdin)
params = request["parameters"]
assert request["operation"] == "scan"
assert set(os.environ) == {"PATH", "LC_ALL"}
source = Path(params["source_workspace"])
assert not (source.parent / "git").exists() and not (source.parent / "home").exists()
name = (source / "content.txt").read_text().strip()
assert params["revision"] == {"algorithm": "sha1", "oid": OIDS[name]}
assert request["configuration"]["repository_digest"] == "sha256:" + "a" * 64
assert request["configuration"]["local_image_id"] == "sha256:" + "b" * 64
output = Path(params["output_root"])
reports = output / "megalinter-reports" / "sarif"
reports.mkdir(parents=True)
partial = PARTIAL and name == "first"
analyzers, artifacts = [], []
for index, analyzer in enumerate(params["expected_analyzers"]):
    if partial and index == 1:
        analyzers.append({"analyzer_id": analyzer, "status": "failed", "reason": "execution_failed",
                          "findings_count": None, "sarif_supported": True})
    elif SEVERE and index == 1:
        analyzers.append({"analyzer_id": analyzer, "status": "excluded", "reason": "policy_exclusion",
                          "findings_count": None, "sarif_supported": True})
    else:
        analyzers.append({"analyzer_id": analyzer, "status": "complete", "reason": None,
                          "findings_count": 1 if SEVERE else 0, "sarif_supported": True})
        filename = analyzer + ".sarif"
        runs = [{"tool": {"driver": {"name": analyzer}}, "results": [
            {"ruleId": "synthetic-severe", "level": "error",
             "message": {"text": "synthetic severe finding"},
             "properties": {"security-severity": "9.8"}}]}] if SEVERE else []
        (reports / filename).write_text(json.dumps({"version": "2.1.0", "runs": runs}))
        artifacts.append({"path": "megalinter-reports/sarif/" + filename,
                          "role": "individual_sarif", "analyzer_id": analyzer})
result = {key: params[key] for key in ("project_id", "generation_id", "revision", "output_root", "configuration_digest")}
result.update(tool={"name": "MegaLinter", "version": "observed-fixture", "image_digest": "a" * 64},
              execution="failed" if partial else "completed", analyzers=analyzers, artifacts=artifacts)
response = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
print(json.dumps(dict(response, outcome="partial" if partial else "success", result=result,
                      errors=[{"code": "incomplete", "retryable": False}] if partial else [])))
sys.exit(1 if partial else 0)
"""
        oids = {"first": self.origins["42"][1]}
        if multiple:
            oids["second"] = self.origins["43"][1]
        scanner.executable_path.write_text("#!" + sys.executable + "\n"
            + scanner_code.replace("OIDS", repr(oids)).replace("PARTIAL", repr(partial)).replace("SEVERE", repr(severe)), encoding="utf-8")
        settings = self.f.current()["plugins"]
        self.f.registry = self.f.m.registry = InMemoryPluginRegistry(
            discover_plugins([Path(p) for p in settings["search_paths"]],
                             excluded_roots=[Path(p) for p in settings["excluded_roots"]]), bindings)

    def prepare(self, *, multiple=False, partial_discovery=False, partial_scan=False, severe=False):
        """Publish actual original inventory and select every exact scan candidate."""
        if not partial_discovery:
            self.f.f.settings["instances"][0]["accounts"] = self.f.f.settings["instances"][0]["accounts"][:1]
        self.install(multiple=multiple, partial=partial_scan, severe=severe)
        scanner = next(
            item for item in self.f.f.settings["instances"] if item["id"] == "scanner-one"
        )
        scanner["configuration"]["execution_identity"] = {"uid": 1000, "gid": 1000}
        self.header = self.f.m.header()
        original = self.f.m.execute(self.f.m.manager(self.header), self.header)
        self.select_original(original, multiple=multiple, partial_scan=partial_scan,
                             expected_analyzers=["REPOSITORY_TRIVY", "SEMGREP"] if severe else None)

    def select_original(self, original, *, multiple=False, partial_scan=False, expected_analyzers=None):
        """Select scan authority after an actual original discovery handoff."""
        self.inventory = InventoryStore(self.f.identity, validate_plugin_settings=self.f.f.validate_settings).load(
            self.header, original.attempt_id, authorize=lambda *_: True, expected_sha256=original.inventory_sha256)
        self.f.scope = PhaseScope("deployment", self.f.identity.storage_id, self.f.m.registry_id,
                                  self.header.run_id, "scan", self.header.sha256)
        (self.f.identity.root / "reports").mkdir(mode=0o700, exist_ok=True)
        self.docker = self.f.root / "docker"
        self.docker_image()
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        socket_path = self.f.root / "daemon.sock"
        sock.bind(str(socket_path))
        config = self.f.root / "docker-config"
        config.mkdir(mode=0o700)
        selection = self.f.discovery_selection()["selection"]
        selection.update(discovery=None, nonsecret={"LC_ALL": "C", "PATH": os.defpath})
        candidates = self.inventory.document()["eligible"]
        self.assertEqual(len(candidates), 2 if multiple else 1)
        refs = {ref["credential_id"] for candidate in candidates for ref in candidate["access"]}
        selection["forge_scopes"] = [row for row in selection["forge_scopes"] if row["credential_id"] in refs]
        rows = []
        for candidate in candidates:
            record = self.f.f.f.reader.read().by_id(candidate["project_id"])
            effective = self.f.f.effective(record)
            scanner = next(item for item in effective.settings["instances"] if item["id"] == "scanner-one")
            rows.append({"project_id": record.project_id, "candidate_sha256": _hash(_canonical(candidate)),
                "project_settings_sha256": _hash(_canonical(load_project_settings(self.f.identity, record))),
                "effective_sha256": _hash(_canonical(effective.settings)), "disposition": "scan",
                "access": candidate["access"][0], "generation_id": new_run_id(), "checkpoint_sha256": None,
                "expected_analyzers": (expected_analyzers if expected_analyzers is not None else
                    ["REPOSITORY_TRIVY", "SEMGREP"] if partial_scan else ["REPOSITORY_TRIVY"]),
                "image": {"repository_digest": "sha256:" + "a" * 64, "local_image_id": "sha256:" + "b" * 64,
                          "declared_version": "fixture", "configuration_sha256": _hash(Path(
                              scanner["configuration"]["config_path"]).read_bytes())},
                "initialize": {"checkpoint": "new-checkpoint", "ordering": "new-order",
                               "report_parent": "new-report-parent"}, "retry_audit_id": None})
        self.rows = rows
        selection["scan"] = {"scanner_instance_id": "scanner-one", "plugin_id": "example-scanner",
            "workspace_root": self.f.current()["storage"]["workspace_root"], "workers": 1,
            "runtime": {"executable": str(self.docker), "socket": str(socket_path), "config_directory": str(config)},
            "execution_identity": {"uid": 1000, "gid": 1000},
            "discovery_checkpoint_sha256": original.checkpoint_sha256, "inventory_attempt_id": original.attempt_id,
            "inventory_sha256": original.inventory_sha256, "projects": rows}
        self.f.value = {"schema_version": 1, "scope": asdict(self.f.scope), "issued_at": _START, "expires_at": _END,
                        "supervisor_id": "supervisor", "selection": selection, "evidence": {}}

    def docker_image(self, *, wrong=False):
        """Provide actual local synthetic pinned-image inspection, never a mutable tag."""
        observation = {"Id": "sha256:" + ("c" if wrong else "b") * 64, "RepoTags": [],
                       "RepoDigests": ["example/scanner@sha256:" + "a" * 64], "Version": "fixture"}
        self.docker.write_text("#!" + sys.executable + "\nimport os, sys\n"
            + 'assert sys.argv[-1] == "example/scanner@sha256:" + "a" * 64\n'
            + 'assert "NOCTIS_CREDENTIAL" not in os.environ\n'
            + "print(" + repr(json.dumps(observation)) + ")\n", encoding="utf-8")
        self.docker.chmod(0o700)

    def supervise(self, query):
        """Fixture issuer observes exact selected work; runtime only reads its proof.

        The synthetic local processes are owned by the fixture. Real external
        supervision must independently establish actual containment and controls.
        """
        self.assertEqual(query["scope"], asdict(self.f.scope))
        self.assertEqual(query["authority_sha256"], _hash(self.f.authority.read_bytes()))
        claim = query["claim"]
        self.claims.append(query)
        if claim in self.deny:
            return None
        if query["generation"] is not None:
            project = query["project_id"]
            row = next(row for row in self.rows if row["project_id"] == project)
            self.assertEqual(query["generation"]["project_id"], project)
            self.assertEqual(query["generation"]["run_id"], self.header.run_id)
            if row["disposition"] == "scan":
                self.assertEqual(query["generation"]["generation_id"], row["generation_id"])
            if claim in ("active", "execution_identity", "quiescent", "contained", "no_effect") and query["attempt_id"] is not None:
                actual = self.f.store._read_locked(self.key(project), self.header, known_credentials=())
                self.assertEqual(actual.current["attempt_id"], query["attempt_id"])
                self.assertEqual(actual.current["generation"]["generation_id"], query["generation"]["generation_id"])
                self.assertEqual(Path(query["workspace"]).parent,
                                 Path(self.f.value["selection"]["scan"]["workspace_root"]))
                if claim in ("active", "execution_identity"):
                    self.assertEqual((actual.state, actual.current["reason"]), ("running", "started"))
                if claim == "execution_identity":
                    self.assertEqual(query["execution_identity"], {"uid": 1000, "gid": 1000})
        proof = {"schema_version": 1, "query": query, "record_id": "fixture-control-observation",
                 "observed_at": "2026-12-05T21:00:00Z", "expires_at": "2026-12-05T21:04:00Z",
                 "established": True}
        if claim == self.bad_claim:
            proof["query"] = dict(query, supervisor_id="other")
        if claim == self.stale_claim:
            proof["observed_at"], proof["expires_at"] = "2026-12-05T20:00:00Z", "2026-12-05T20:04:00Z"
        path = self.supervision / (_hash(_canonical(query)) + ".json")
        self.f.write(path, proof)
        return self.observer(query)

    def runtime(self):
        """Construct actual independent runtime from protected fictional issuer observations."""
        self.f.build()
        return ScanRuntime(scope=self.f.scope, authority_path=self.f.authority,
            authority_sha256=_hash(self.f.authority.read_bytes()), evidence_directory=self.f.evidence,
            identity=self.f.identity, current_deployment=self.f.current, current_project=self.f.f.effective,
            validate_plugin_settings=self.f.f.validate_settings, environment=self.f.environment,
            supervision=self.supervise, clock=lambda: self.f.now)

    def key(self, project):
        """Select the actual original per-project scan checkpoint."""
        return CheckpointKey("deployment", self.header.run_id, "scan", "scan",
                             project_id=project, instance_id="scanner-one")

    def checkpoint(self, project):
        """Read exact current durable selected scan checkpoint."""
        return self.f.store.load(self.key(project))

    def test_actual_checkout_scan_and_confirmed_no_repeat(self):
        """Execute exact original Git commit, publish complete reports and retain confirmed work."""
        self.prepare()
        row, = self.rows
        project = row["project_id"]
        runtime = self.runtime()
        self.assertEqual(self.f.environment.reads, [])
        self.assertFalse((self.f.identity.root / "reports" / project).exists())
        sentinels = {"NOCTIS_SECRET_PERSONAL": self.f.environment.value,
                     "NOCTIS_SECRET_DD": "synthetic-dojo-runtime-value",
                     "NOCTIS_CREDENTIAL": "synthetic-ambient-credential",
                     "UNRELATED_SENTINEL": "synthetic-unrelated-value"}
        with patch.dict(os.environ, sentinels):
            result = runtime.execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.SUCCESS)
        self.assertEqual(result.portfolio.aggregation.status, OperationalStatus.SUCCESS)
        observed, = result.portfolio.projects
        checkpoint = self.checkpoint(project)
        self.assertEqual((checkpoint.state, checkpoint.sha256), ("success", observed.checkpoint_sha256))
        manifest, digest, canonical = inspect_generation(
            self.f.identity, project, self.header.run_id, row["generation_id"],
            expected_sha256=checkpoint.current["generation"]["manifest_sha256"], quiescent=lambda: True)
        self.assertTrue(canonical)
        for document in (self.header.record, checkpoint.record,
                         json.dumps(manifest.document()).encode("utf-8")):
            for sentinel in sentinels.values():
                self.assertNotIn(sentinel.encode("utf-8"), document)
        self.assertEqual(digest, checkpoint.current["generation"]["manifest_sha256"])
        self.assertEqual(manifest.document()["source"]["revision"]["oid"], self.origins["42"][1])
        self.assertEqual(manifest.document()["tool"]["version"], "observed-fixture")
        self.assertEqual(manifest.document()["schema_version"], 2)
        self.assertEqual(manifest.document()["execution_identity"], {"uid": 1000, "gid": 1000})
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])
        self.assertTrue(observed.workspace.source.is_dir())
        self.assertFalse((observed.workspace.directory / "git").exists())
        self.assertTrue(any(item["claim"] == "quiescent" for item in self.claims))
        self.assertTrue(any(item["claim"] == "execution_identity" for item in self.claims))
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        row.update(disposition="complete", access=None, generation_id=None, checkpoint_sha256=checkpoint.sha256,
                   expected_analyzers=[], image=None,
                   initialize={"checkpoint": None, "ordering": None, "report_parent": None})
        self.f.value["selection"]["forge_scopes"] = []
        result = self.runtime().execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.SUCCESS)
        self.assertEqual(result.portfolio.projects[0].checkpoint_sha256, checkpoint.sha256)
        self.assertIsNone(result.portfolio.projects[0].workspace)
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])

    def test_partial_discovery_and_independent_contained_scan_failure(self):
        """Preserve partial evidence and execute the independent following original source."""
        self.prepare(multiple=True, partial_discovery=True, partial_scan=True)
        result = self.runtime().execute()
        self.assertEqual(result.discovery.disposition, "partial")
        self.assertEqual(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertEqual(result.portfolio.aggregation.status, OperationalStatus.FAILURE)
        self.assertFalse(result.portfolio.stopped)
        self.assertEqual([self.checkpoint(row["project_id"]).state for row in self.rows], ["failed", "success"])
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"] * 2)
        self.assertTrue(any(item["claim"] == "independent" for item in self.claims))
        self.assertEqual(self.checkpoint(self.rows[0]["project_id"]).current["scan_evidence"]["outcome"], "partial")
        self.assertEqual(len(result.portfolio.projects), 2)

    def test_unverified_quiescence_preserves_unresolved_attempt(self):
        """A returned scanner result cannot establish writer quiescence."""
        self.prepare()
        self.deny.add("quiescent")
        result = self.runtime().execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertTrue(result.portfolio.stopped)
        row, = self.rows
        checkpoint = self.checkpoint(row["project_id"])
        self.assertEqual((checkpoint.state, checkpoint.current["reason"]), ("running", "started"))
        parent = self.f.identity.root / "reports" / row["project_id"] / self.header.run_id
        self.assertFalse((parent / row["generation_id"]).exists())
        self.assertEqual(self.f.environment.reads, ["NOCTIS_SECRET_PERSONAL"])
        with self.assertRaises((PhaseAuthorityError, ScanRuntimeError)):
            self.runtime()

    def test_wrong_image_blocks_before_checkout_and_initialization(self):
        """Actual daemon-inspected local identity mismatch must fail before checkout."""
        self.prepare()
        self.docker_image(wrong=True)
        result = self.runtime().execute()
        self.assertEqual(result.aggregation.status, OperationalStatus.FAILURE)
        self.assertEqual(self.f.environment.reads, [])
        row, = self.rows
        self.assertFalse((self.f.identity.root / "reports" / row["project_id"]).exists())
        self.assertIsNone(self.f.store._read_locked(self.key(row["project_id"]), self.header,
                                                    known_credentials=(), allow_absent=True))

    def test_stale_or_wrong_supervision_and_revocation(self):
        """Reject independent proof mismatch, expiry and withdrawn phase authority."""
        self.prepare()
        for attr in ("bad_claim", "stale_claim"):
            setattr(self, attr, "run_protection")
            with self.assertRaises(ScanRuntimeError):
                self.runtime().execute()
            setattr(self, attr, None)
        runtime = self.runtime()
        self.f.authority.unlink()
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        self.assertEqual(self.f.environment.reads, [])

    def test_changed_settings_and_missing_initialization_authority(self):
        """Pin actual UUID settings and refuse missing new-state audits."""
        self.prepare()
        row, = self.rows
        runtime = self.runtime()
        record = self.f.f.f.reader.read().by_id(row["project_id"])
        path = self.f.f.f.path(record)
        original = path.read_bytes()
        settings = json.loads(original)
        settings["overrides"] = {"workers": 2}
        path.write_text(json.dumps(settings), encoding="utf-8")
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        path.write_bytes(original)
        row["initialize"]["ordering"] = None
        with self.assertRaises((PhaseAuthorityError, ScanRuntimeError)):
            self.runtime()
        self.assertEqual(self.f.environment.reads, [])

    def test_missing_original_candidate_and_changed_inventory(self):
        """Never silently omit original work or accept altered protected inventory."""
        self.prepare()
        selected = self.f.value["selection"]["scan"]
        selected["projects"] = []
        with self.assertRaises((PhaseAuthorityError, ScanRuntimeError)):
            self.runtime()
        selected["projects"] = self.rows
        runtime = self.runtime()
        path = self.f.identity.root / "runs" / self.header.run_id / ("inventory-" + self.inventory.attempt_id + ".json")
        path.write_bytes(b"{}")
        with self.assertRaises(ScanRuntimeError):
            runtime.execute()
        self.assertEqual(self.f.environment.reads, [])
