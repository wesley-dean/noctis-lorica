"""Exercise registry inspection using protected synthetic local records."""

import argparse
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.disclosure_guard import CredentialDisclosureError
from noctis_lorica.registry_cli import (
    AmbiguousProjectError, ProjectNotFoundError, add_registry_command, inspect_projects,
)
from noctis_lorica.registry_reader import RegistryReadError
from noctis_lorica.storage_preflight import StoragePreflightError, storage_marker

_STORAGE = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
_REGISTRY = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb"
_FIRST = "11111111-1111-4111-8111-111111111111"
_SECOND = "22222222-2222-4222-8222-222222222222"
_THIRD = "33333333-3333-4333-8333-333333333333"


class RegistryFixture(unittest.TestCase):
    """Provide an isolated initialized fixture without invoking write preflight."""

    def setUp(self):
        """Create synthetic protected markers and an initially empty registry."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.projects = self.root / "registry" / "projects"
        self.projects.mkdir(parents=True)
        marker = self.root / ".noctis-storage-identity"
        marker.write_bytes(storage_marker("deployment", _STORAGE))
        marker.chmod(0o600)
        marker = self.projects.parent / "identity"
        marker.write_bytes(f"noctis-registry-v1\ndeployment\n{_STORAGE}\n{_REGISTRY}\n".encode("ascii"))
        marker.chmod(0o600)
        self.options = ["--storage-root", str(self.root), "--deployment-id", "deployment",
                        "--storage-id", _STORAGE, "--registry-id", _REGISTRY]

    def write_record(self, project_id, name, state="active", **overrides):
        """Write a synthetic record with optional fields for failure fixtures."""
        record = {"schema_version": 1, "deployment_id": "deployment", "project_id": project_id,
                  "source": {"forge_instance_id": "forge", "native_id": project_id},
                  "metadata": {"namespace": "org", "name": "repo", "archived": False},
                  "allocated_name": name, "lifecycle": state, "consumer_bindings": [],
                  "historical_sources": [], "historical_consumers": [], "historical_names": []}
        record.update(overrides)
        path = self.projects / (project_id + ".json")
        path.write_text(json.dumps(record), encoding="utf-8")
        path.chmod(0o600)
        return path

    def contents(self):
        """Capture all fixture paths and file bytes, excluding access-time metadata."""
        return {str(path.relative_to(self.root)): path.read_bytes() if path.is_file() else None
                for path in self.root.rglob("*")}


class RegistryInspectionTests(RegistryFixture):
    """Verify the real reader, parser options and guarded presentation together."""

    def invoke(self, *args):
        """Parse and dispatch the registry subcommand without unrelated CLI modules."""
        parser = argparse.ArgumentParser()
        add_registry_command(parser.add_subparsers(dest="command"))
        parsed = parser.parse_args(["projects", *args, *self.options])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(inspect_projects(parsed), 0)
        return out.getvalue()

    def test_list_order_filter_and_no_writes(self):
        """Validate before filtering, order by UUID and preserve fixture contents."""
        self.write_record(_THIRD, "gone", "deleted")
        self.write_record(_FIRST, "first")
        self.write_record(_SECOND, "second", "archived")
        before = self.contents()
        with patch("noctis_lorica.storage_preflight._probe", side_effect=AssertionError("write probe")):
            rows = json.loads(self.invoke("list", "--format", "json"))["projects"]
            self.assertEqual([row["project_id"] for row in rows], [_FIRST, _SECOND, _THIRD])
            for state, expected in (("active", _FIRST), ("archived", _SECOND), ("deleted", _THIRD)):
                rows = json.loads(self.invoke("list", "--state", state, "--format", "json"))["projects"]
                self.assertEqual([row["project_id"] for row in rows], [expected])
        self.assertEqual(self.contents(), before)

    def test_show_and_history(self):
        """Expose actual bindings and separate unknown availability from archival."""
        binding = {"consumer_instance_id": "dd", "kind": "project", "native_id": "42",
                   "scanner_instance_id": None, "analyzer_id": None}
        former = {"forge_instance_id": "old", "native_id": "former-id"}
        self.write_record(_FIRST, "Example", "archived", consumer_bindings=[binding],
                          historical_sources=[former], historical_names=["former-name"],
                          historical_consumers=[dict(binding, native_id="41")],
                          metadata={"namespace": "org", "name": "repo", "archived": True})
        by_id = json.loads(self.invoke("show", _FIRST, "--format", "json"))["project"]
        by_name = json.loads(self.invoke("show", "example", "--format", "json"))["project"]
        self.assertEqual(by_id, by_name)
        self.assertEqual(by_id["consumer_bindings"], [binding])
        self.assertEqual(by_id["historical_sources"], [former])
        self.assertEqual(by_id["historical_consumers"][0]["native_id"], "41")
        self.assertEqual(by_id["historical_names"], ["former-name"])
        self.assertEqual(by_id["observed_availability"], "unknown")
        self.assertTrue(by_id["metadata"]["archived"])
        text = self.invoke("show", _FIRST)
        self.assertIn('allocated_name: "Example"', text)
        self.assertIn('observed_availability: "unknown"', text)
        self.assertNotIn(str(self.root), text)

    def test_ambiguity_and_unknown(self):
        """Reject both case-variant and UUID/name ambiguity across all states."""
        self.write_record(_FIRST, "Example", "deleted")
        self.write_record(_SECOND, "example")
        self.write_record(_THIRD, _FIRST)
        for selector in ("EXAMPLE", _FIRST):
            with self.subTest(selector=selector), self.assertRaises(AmbiguousProjectError):
                self.invoke("show", selector)
        with self.assertRaises(ProjectNotFoundError):
            self.invoke("show", "missing")

    def test_empty_and_invalid_filtered_registry(self):
        """An initialized empty registry succeeds; corruption cannot be filtered out."""
        self.assertEqual(json.loads(self.invoke("list", "--format", "json"))["projects"], [])
        self.assertEqual(self.invoke("list"), "No matching projects.\n")
        self.write_record(_FIRST, "first")
        broken = self.write_record(_SECOND, "second", "deleted")
        broken.write_bytes(b"{")
        with self.assertRaises(RegistryReadError):
            self.invoke("list", "--state", "active")

    def test_storage_identity_and_disclosure(self):
        """Fail on missing state or recognized credential-shaped metadata."""
        self.write_record(_FIRST, "safe", source={"forge_instance_id": "forge",
                                                 "native_id": "Authorization: synthetic-secret"})
        with self.assertRaises(CredentialDisclosureError):
            self.invoke("list", "--format", "json")
        (self.projects.parent / "identity").unlink()
        with self.assertRaises(RegistryReadError):
            self.invoke("list")
        (self.root / ".noctis-storage-identity").unlink()
        with self.assertRaises(StoragePreflightError):
            self.invoke("list")


class RegistryDispatchTests(RegistryFixture):
    """Verify public CLI dispatch and the fixed diagnostic boundary."""

    def invoke(self, *args):
        """Invoke the real console entry point and capture status and streams."""
        from noctis_lorica.cli import main

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = main(["projects", *args, *self.options])
            except SystemExit as error:
                status = error.code
        return status, out.getvalue(), err.getvalue()

    def test_cli_dispatch_and_safe_errors(self):
        """Success, unknown, ambiguous, invalid syntax and corrupt state are distinct."""
        self.write_record(_FIRST, "Example")
        status, out, err = self.invoke("show", _FIRST, "--format", "json")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(out)["project"]["project_id"], _FIRST)
        status, out, err = self.invoke("show", "synthetic-secret")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("project not found", err)
        self.assertNotIn("synthetic-secret", err)
        broken = self.write_record(_SECOND, "example")
        status, out, err = self.invoke("show", "EXAMPLE")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("ambiguous", err)
        status, out, err = self.invoke("list", "--state", "synthetic-secret")
        self.assertEqual((status, out), (2, ""))
        self.assertNotIn("synthetic-secret", err)
        broken.write_bytes(b"{")
        status, out, err = self.invoke("list")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("registry", err)
        self.assertNotIn("Traceback", err)


class RegistryValidationTests(RegistryFixture):
    """Exercise public validation and exact independent membership checks."""

    def invoke(self, *args, backup=False, options=None):
        """Run the public CLI with an explicit root and capture both streams."""
        from noctis_lorica.cli import main

        selected = list(self.options if options is None else options)
        if backup:
            selected[0] = "--backup-root"
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = main(["projects", "validate", *selected, *args])
            except SystemExit as error:
                status = error.code
        return status, out.getvalue(), err.getvalue()

    def test_backup_and_live_membership(self):
        """Verify all observed UUIDs, including tombstones, without writes."""
        self.write_record(_FIRST, "first")
        self.write_record(_SECOND, "second", "deleted")
        before = self.contents()
        with patch("noctis_lorica.storage_preflight._probe", side_effect=AssertionError("write probe")):
            status, out, err = self.invoke("--expected-project-id", _FIRST,
                                           "--expected-project-id", _SECOND,
                                           "--format", "json", backup=True)
            self.assertEqual((status, err), (0, ""))
            self.assertEqual(json.loads(out), {
                "schema_version": 1, "target": "backup", "structural_validation": "passed",
                "membership_validation": "matched", "observed_projects": 2,
            })
            status, out, err = self.invoke("--observed-only", "--format", "json")
            self.assertEqual((status, err), (0, ""))
            self.assertEqual(json.loads(out)["membership_validation"], "not_verified")
        self.assertEqual(self.contents(), before)

    def test_empty_and_membership_mismatch(self):
        """Distinguish explicit emptiness, missing records and unexpected members."""
        self.assertEqual(self.invoke("--expect-empty", backup=True)[0], 0)
        path = self.write_record(_FIRST, "first")
        status, out, err = self.invoke("--expected-project-id", _SECOND, backup=True)
        self.assertEqual((status, out), (1, ""))
        self.assertIn("missing=1, unexpected=1", err)
        path.unlink()
        status, out, err = self.invoke("--expected-project-id", _FIRST, backup=True)
        self.assertEqual((status, out), (1, ""))
        self.assertIn("missing=1, unexpected=0", err)
        self.assertNotIn(_FIRST, err)

    def test_invalid_expectations(self):
        """Require independent backup membership and reject malformed or repeated IDs."""
        for options in (("--observed-only",), ("--expected-project-id", "synthetic-secret"),
                        ("--expected-project-id", _FIRST, "--expected-project-id", _FIRST)):
            status, out, err = self.invoke(*options, backup=True)
            self.assertEqual((status, out), (3, ""))
            self.assertNotIn("synthetic-secret", err)
        self.assertEqual(self.invoke(backup=True)[0], 2)

    def test_corruption_and_historical_conflict(self):
        """Reject corrupt JSON and duplicated historical names without leaking values."""
        self.write_record(_FIRST, "first", historical_names=["former"])
        broken = self.write_record(_SECOND, "second", historical_names=["former"])
        before = self.contents()
        status, out, err = self.invoke("--observed-only")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("reservations", err)
        self.assertNotIn("former", err)
        self.assertEqual(self.contents(), before)
        broken.write_bytes(b"{synthetic-secret")
        before = self.contents()
        status, out, err = self.invoke("--observed-only")
        self.assertEqual((status, out), (1, ""))
        self.assertIn("JSON", err)
        self.assertNotIn("synthetic-secret", err)
        self.assertEqual(self.contents(), before)

    def test_wrong_identity_and_missing_registry(self):
        """Validate independent root and registry identities and reject missing state."""
        options = list(self.options)
        options[3] = "other-deployment"
        status, out, err = self.invoke("--expect-empty", backup=True, options=options)
        self.assertEqual((status, out), (3, ""))
        self.assertNotIn("other-deployment", err)
        (self.projects.parent / "identity").unlink()
        status, out, err = self.invoke("--expect-empty", backup=True)
        self.assertEqual((status, out), (1, ""))
        self.assertIn("missing", err)


    def test_isolated_backup_restoration(self):
        """Restore a copied snapshot without adopting it or losing historical reservations."""
        from noctis_lorica.checkpoint import CheckpointKey, parse_checkpoint
        from noctis_lorica.checkpoint_store import CheckpointStore, CheckpointStoreError
        from noctis_lorica.configuration_resolution import resolve_configuration
        from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
        from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
        from noctis_lorica.project_registry import SourceBinding
        from noctis_lorica.registry_reader import JsonRegistryReader
        from noctis_lorica.run_header import build_run_header, new_run_id, parse_run_header
        from noctis_lorica.run_store import RunStore, RunStoreError
        from noctis_lorica.storage_preflight import preflight_storage

        binding = {"consumer_instance_id": "dd", "kind": "project", "native_id": "42",
                   "scanner_instance_id": None, "analyzer_id": None}
        former = {"forge_instance_id": "old", "native_id": "former-id"}
        self.write_record(_FIRST, "current", consumer_bindings=[binding],
                          historical_sources=[former], historical_names=["former-name"],
                          historical_consumers=[dict(binding, native_id="41")])
        self.write_record(_SECOND, "gone", "deleted")
        for name in ("locks", "runs", "config/projects", "reports"):
            (self.root / name).mkdir(mode=0o700, parents=True)
        project = self.root / "config/projects" / (_FIRST + ".json")
        project.write_text(json.dumps({"schema_version": 1, "deployment_id": "deployment",
                                      "project_id": _FIRST, "overrides": {"enabled": False}}),
                           encoding="utf-8")
        project.chmod(0o600)
        settings = json.loads((Path(__file__).resolve().parents[2] /
                               "doc/deployment-v1.multi.json").read_bytes())
        settings["deployment_id"] = "deployment"
        settings["storage"]["root"] = str(self.root)
        for item in settings["instances"]:
            item["configuration"] = {}
        effective = resolve_configuration(settings)
        identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        configuration = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"))
        run_id = new_run_id()
        digest = "a" * 64
        instances = tuple(sorted((InstanceIdentity(
            item["id"], item["plugin"], item["kind"], "1", 1, tuple(item["required_capabilities"]),
            f"/opt/noctis/{item['plugin']}/plugin.json", "plugin", digest, digest, 0o600, 0o700)
            for item in effective.settings["instances"]), key=lambda item: item.instance_id))
        timestamp = "2026-12-04T02:00:00.000000Z"
        header = RunStore(identity).create(build_run_header(
            storage_id=_STORAGE, configuration=configuration,
            plugins=RunPluginIdentity("deployment", run_id, instances), created_at=timestamp,
            phases=("discovery", "scan", "consume"), inventory_run_id=run_id, inventory_sha256=None))
        key = CheckpointKey("deployment", run_id, "discovery", "phase")
        checkpoint = CheckpointStore(identity).create(key, header_sha256=header.sha256, timestamp=timestamp)
        # A deliberately synthetic retained evidence file, not a valid scan generation.
        evidence = self.root / "reports" / "synthetic-evidence"
        evidence.write_bytes(b"retained fixture evidence")
        evidence.chmod(0o600)
        original = self.contents()

        def manifest(root):
            """Compare independent fixture file membership and digests; no production backup format."""
            return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in root.rglob("*") if path.is_file()}

        expected = manifest(self.root)
        original_registry = JsonRegistryReader(identity, registry_id=_REGISTRY).read()
        with tempfile.TemporaryDirectory() as temporary:
            backup = Path(temporary) / "backup"
            restored = Path(temporary) / "restored"
            shutil.copytree(self.root, backup)
            expected_members = ("--expected-project-id", _FIRST, "--expected-project-id", _SECOND)
            options = list(self.options)
            options[1] = str(backup)
            self.assertEqual(self.invoke(*expected_members, backup=True, options=options)[0], 0)
            self.assertEqual(manifest(backup), expected)
            shutil.copytree(backup, restored)
            options[1] = str(restored)
            self.assertEqual(self.invoke(*expected_members, options=options)[0], 0)
            restored_identity = preflight_storage(restored, deployment_id="deployment", storage_id=_STORAGE)
            snapshot = JsonRegistryReader(restored_identity, registry_id=_REGISTRY).read()
            self.assertEqual(snapshot.records, original_registry.records)
            self.assertEqual(snapshot.by_source(SourceBinding("forge", _SECOND)).lifecycle, "deleted")
            self.assertEqual(snapshot.by_id(_FIRST).allocated_name, "current")
            for match in (snapshot.source_reservations(SourceBinding("old", "former-id"))[0],
                          snapshot.consumer_reservations("dd", "project", "41")[0],
                          snapshot.name_reservations("FORMER-NAME")[0]):
                self.assertTrue(match.historical)
                self.assertEqual(match.record.project_id, _FIRST)
            self.assertEqual(snapshot.consumer_reservations("dd", "project", "42")[0].record.project_id, _FIRST)
            run = restored / "runs" / run_id
            self.assertEqual(parse_run_header((run / "header.json").read_bytes()), header)
            self.assertEqual(parse_checkpoint((run / key.filename).read_bytes()), checkpoint)
            self.assertEqual(manifest(restored), expected)
            # Original headers bind to the original absolute storage path. Never rewrite them.
            with self.assertRaises(RunStoreError):
                RunStore(restored_identity).load(run_id, expected_sha256=header.sha256)
            with self.assertRaises(CheckpointStoreError):
                CheckpointStore(restored_identity).load(key)
            # The registry validator alone does not detect loss of unrelated evidence.
            (run / key.filename).unlink()
            (restored / "reports" / "synthetic-evidence").unlink()
            self.assertEqual(self.invoke(*expected_members, options=options)[0], 0)
            self.assertEqual(set(expected) - set(manifest(restored)),
                             {f"runs/{run_id}/{key.filename}", "reports/synthetic-evidence"})
            (restored / "registry/projects" / (_SECOND + ".json")).unlink()
            self.assertEqual(self.invoke(*expected_members, options=options)[0], 1)
            (backup / "registry/projects" / (_FIRST + ".json")).write_bytes(b"{")
            options[1] = str(backup)
            self.assertEqual(self.invoke(*expected_members, backup=True, options=options)[0], 1)
            self.assertNotEqual(manifest(backup), expected)
            options[5] = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
            self.assertEqual(self.invoke(*expected_members, backup=True, options=options)[0], 3)
        self.assertEqual(self.contents(), original)

if __name__ == "__main__":
    unittest.main()
