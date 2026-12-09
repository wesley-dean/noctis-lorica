"""Exercise the dormant offline intelligence adapter with inert fixture bytes.

No Docker daemon, network, actual ruleset or usable vulnerability database
is involved. Only local filesystem type qualification is mocked; the
descriptor-based copy, hashing and mount-ID checks execute against files.
"""

import hashlib
import json
import os
import shlex
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import prepared_intelligence as snapshot
from noctis_lorica.adapters import megalinter_intelligence as offline
from noctis_lorica.adapters.megalinter_configuration import parse_megalinter_settings
from noctis_lorica.adapters.megalinter_scanner import ScanPlan, ScannerExecutionError


def canonical(value):
    """Encode synthetic fixture metadata with the governed representation."""
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


@unittest.skipIf(not os.geteuid() or not os.getegid(), "non-root execution profile required")
class OfflineIntelligenceTests(unittest.TestCase):
    """Verify isolated preparation, fixed arguments and conservative observations."""

    def setUp(self):
        """Prepare a private synthetic attempt and independent fixture selections."""
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / "workspaces"
        self.attempt = self.workspace / "attempt"
        self.source = self.attempt / "source"
        self.output = self.attempt / "output"
        self.source.mkdir(parents=True, mode=0o700)
        self.workspace.chmod(0o700)
        self.attempt.chmod(0o700)
        self.output.mkdir(mode=0o700)
        (self.output / "megalinter-reports").mkdir(mode=0o700)
        self.yaml = self.root / "central.yml"
        self.yaml.write_text("synthetic: true\n")
        self.yaml.chmod(0o600)
        image = "sha256:" + "a" * 64
        policy = parse_megalinter_settings({
            "image": "ghcr.io/oxsecurity/megalinter-security",
            "digest": image, "config_path": str(self.yaml),
            "execution_identity": {"uid": os.geteuid(), "gid": os.getegid()},
        })
        self.plan = ScanPlan(policy, image, image, None, self.source, self.output,
                             self.root / "storage", self.workspace, (),
                             self.root / "docker", self.root / "daemon.sock",
                             self.root / "docker-config", 60)
        self.analyzers = ("REPOSITORY_SEMGREP", "REPOSITORY_TRIVY")
        self.rules = self.root / "rules-snapshot"
        self.trivy = self.root / "trivy-snapshot"
        self.native = {"Version": 2, "UpdatedAt": "2026-12-07T00:00:00.123456789Z",
                       "NextUpdate": "2026-12-08T00:00:00Z",
                       "DownloadedAt": "2026-12-07T01:00:00Z"}
        self.selections = (
            self.selection(self.rules, self.analyzers[0], "1.182.1",
                           {"rules": ("semgrep-yaml-v1", {"fixture.yml": b"fixture, not native rules"})}),
            self.selection(self.trivy, self.analyzers[1], "0.76.1",
                           {"db": ("trivy-db-v2", {"trivy.db": b"inert fixture, not a database",
                                                   "metadata.json": canonical(self.native)})}),
        )
        self.now = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        self.deadline = time.monotonic() + 60
        check = patch.object(snapshot, "_local_mount")
        check.start()
        self.addCleanup(check.stop)

    def selection(self, root, analyzer, version, roles):
        """Create inert bytes and a separately retained synthetic exact selection."""
        root.mkdir(mode=0o700)
        inputs, inventory = {}, []
        for role, (schema, files) in sorted(roles.items()):
            folder = root / role
            folder.mkdir(mode=0o700)
            inventory.append({"path": role, "kind": "directory", "size": None, "sha256": None})
            for name, data in sorted(files.items()):
                (folder / name).write_bytes(data)
                (folder / name).chmod(0o600)
                inventory.append({"path": role + "/" + name, "kind": "file", "size": len(data),
                                  "sha256": hashlib.sha256(data).hexdigest()})
            inputs[role] = {"schema": schema, "distribution": "synthetic fixture",
                            "verification_record_id": "fixture-verification",
                            "upstream_release": None, "built_at": "2026-12-07T00:00:00Z",
                            "expires_at": "2026-12-08T00:00:00Z",
                            "acquired_at": "2026-12-07T01:00:00Z",
                            "prepared_at": "2026-12-07T02:00:00Z", "max_age_seconds": 86400}
        expected = {"snapshot_id": root.name, "analyzer_id": analyzer, "analyzer_version": version,
                    "local_image_id": self.plan.local_image_id,
                    "inputs": {role: {"schema": meta["schema"], "max_age_seconds": 86400}
                               for role, meta in inputs.items()}}
        record = canonical(dict(expected, schema_version=1, inputs=inputs,
                                inventory=sorted(inventory, key=lambda row: row["path"])))
        return offline.IntelligenceSelection(root, record, hashlib.sha256(record).hexdigest(),
                                             canonical(expected))

    def options(self):
        """Return independently selected synthetic protection and deadline inputs."""
        return {"now": lambda: self.now, "protected": lambda: True, "deadline": self.deadline}

    def prepare(self, **overrides):
        """Prepare an attempt through the actual local copy boundary."""
        opts = dict(self.options(), minimum_free_bytes=1)
        opts.update(overrides)
        return offline.prepare_offline_intelligence(self.plan, self.selections, self.analyzers, **opts)

    def args(self, prepared, **overrides):
        """Build but never execute the fixed candidate vector."""
        opts = dict(self.options(), image_volumes=b"null")
        opts.update(overrides)
        return offline.offline_create_arguments(
            prepared, "noctis-scan-aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", **opts)

    def mounts(self, prepared):
        """Model the exact projected Docker mount rows for a fixture."""
        return [{"Type": "bind", "Source": str(path), "Destination": dest, "RW": writable,
                 "Propagation": "rprivate", "Mode": "", "Name": "", "Driver": ""}
                for path, dest, writable in offline._mounts(prepared)]

    def test_fixed_offline_vector_and_exact_mount_observation(self):
        """Use only private copies, retain base controls and verify exact mounts."""
        prepared = self.prepare()
        args = self.args(prepared)
        self.assertEqual(args[-2:], ("--", self.plan.local_image_id))
        self.assertIn("--network=none", args)
        self.assertIn("--cap-drop=ALL", args)
        self.assertIn("--security-opt=no-new-privileges", args)
        self.assertIn("HOME=/tmp", args)
        mounted = [args[index + 1] for index, arg in enumerate(args) if arg == "--mount"]
        self.assertEqual(len(mounted), 5)
        self.assertTrue(all(str(self.rules) not in mount and str(self.trivy) not in mount
                            for mount in mounted))
        self.assertTrue(any("dst=/etc/noctis/semgrep-rules" in mount and ",readonly" in mount
                            for mount in mounted))
        self.assertTrue(any("dst=/tmp/noctis-trivy-cache" in mount and ",readonly" not in mount
                            for mount in mounted))
        env = dict(arg.split("=", 1) for index, arg in enumerate(args)
                   if index and args[index - 1] == "--env")
        trivy = shlex.split(env["REPOSITORY_TRIVY_ARGUMENTS"])
        self.assertEqual(trivy[:6], ["--config", "", "--ignorefile", "", "--cache-dir",
                                    "/tmp/noctis-trivy-cache"])
        for flag in ("--offline-scan", "--skip-db-update", "--skip-java-db-update",
                     "--skip-check-update", "--skip-version-check", "--disable-telemetry",
                     "--skip-vex-repo-update"):
            self.assertIn(flag, trivy)
        self.assertEqual(env["REPOSITORY_SEMGREP_RULESETS"], "/etc/noctis/semgrep-rules")
        self.assertEqual(env["REPOSITORY_SEMGREP_ARGUMENTS"], "--metrics=off --disable-version-check")
        observed = offline.observe_offline_mounts(prepared, canonical(self.mounts(prepared)),
                                                  **self.options())
        self.assertEqual(observed["snapshot_sha256"],
                         dict(zip(self.analyzers, (item.sha256 for item in self.selections), strict=True)))

    def test_private_cache_mutation_and_no_reuse(self):
        """Scanner-writable cache bytes never become new trusted intelligence."""
        prepared = self.prepare()
        original = self.trivy / "db" / "trivy.db"
        copy = prepared.location(self.analyzers[1]) / "db" / "trivy.db"
        before = original.read_bytes()
        self.assertNotEqual(original.stat().st_ino, copy.stat().st_ino)
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)
        copy.write_bytes(b"modified by synthetic scanner")
        with self.assertRaises(ScannerExecutionError):
            self.args(prepared)
        result = offline.observe_offline_after_quiescence(
            prepared, quiescent=lambda: True, **self.options())
        self.assertIs(result["originals_unchanged"], True)
        self.assertEqual(original.read_bytes(), before)
        with self.assertRaises(ScannerExecutionError):
            self.prepare()
        with self.assertRaises(ScannerExecutionError):
            offline.observe_offline_after_quiescence(prepared, quiescent=lambda: False, **self.options())
        (prepared.location(self.analyzers[0]) / "rules" / "fixture.yml").write_bytes(b"changed")
        with self.assertRaises(ScannerExecutionError):
            offline.observe_offline_after_quiescence(prepared, quiescent=lambda: True, **self.options())

    def test_image_volume_projection_contract(self):
        """Accept only absent/null or empty volumes, not missing configuration."""
        self.assertEqual(offline.IMAGE_VOLUMES_FORMAT,
            '{{if .Config}}{{json (index .Config "Volumes")}}{{else}}invalid{{end}}')
        for allowed in (b"null", b"{}", b"null\n"):
            with self.subTest(allowed=allowed):
                offline.verify_image_volumes(allowed)
        for invalid in (b"", b"invalid", b"[]", b"false", b'"null"', b'{"x":{}}',
                        b'{"x":{},"x":{}}', b"null null", b"\xff", b" " * 65537):
            with self.subTest(invalid=invalid[:32]):
                with self.assertRaises(ScannerExecutionError):
                    offline.verify_image_volumes(invalid)

    def test_mount_and_volume_refusals(self):
        """Reject extra volume, writable rules, aliased source and unexpected destination."""
        prepared = self.prepare()
        for invalid in (b'{" /cache":{}}', b"[]", b'{"x":{},"x":{}}'):
            with self.assertRaises(ScannerExecutionError):
                self.args(prepared, image_volumes=invalid)
        for field, replacement in (("RW", True), ("Source", str(self.rules)),
                                   ("Destination", "/unrelated"), ("Propagation", "shared"),
                                   ("Type", "volume")):
            rows = self.mounts(prepared)
            rows[3][field] = replacement
            with self.subTest(field=field), self.assertRaises(ScannerExecutionError):
                offline.observe_offline_mounts(prepared, canonical(rows), **self.options())
        rows = self.mounts(prepared)
        rows.append(dict(rows[-1]))
        with self.assertRaises(ScannerExecutionError):
            offline.observe_offline_mounts(prepared, canonical(rows), **self.options())

    def test_selection_change_and_capacity(self):
        """Fail before launching on changed inputs, insufficient capacity or expiry."""
        with self.assertRaises(ScannerExecutionError):
            self.prepare(minimum_free_bytes=2**53 - 1)
        with self.assertRaises(ScannerExecutionError):
            self.prepare(deadline=time.monotonic() - 1)
        prepared = self.prepare()
        self.now = datetime(2026, 12, 8, tzinfo=timezone.utc)
        with self.assertRaises(ScannerExecutionError):
            self.args(prepared)
        self.now = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        (self.trivy / "db" / "trivy.db").write_bytes(b"changed original")
        with self.assertRaises(ScannerExecutionError):
            self.args(prepared)

    def test_incompatible_native_metadata_and_retained_failed_attempt(self):
        """Reject a pinned but incompatible native DB declaration; retain failed copies."""
        value = json.loads(self.selections[1].record)
        self.native["Version"] = 3
        data = canonical(self.native)
        (self.trivy / "db" / "metadata.json").write_bytes(data)
        row = next(row for row in value["inventory"] if row["path"] == "db/metadata.json")
        row.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        record = canonical(value)
        self.selections = (self.selections[0], replace(self.selections[1], record=record,
                                                      sha256=hashlib.sha256(record).hexdigest()))
        with self.assertRaises(ScannerExecutionError):
            self.prepare()
        self.assertTrue((self.attempt / "prepared-intelligence").is_dir())
        with self.assertRaises(ScannerExecutionError):
            self.prepare()

    def test_copy_failure_and_unsafe_selection(self):
        """Never reuse partial copy or admit unsafe aliases or analyzer substitutions."""
        valid = self.selections
        self.selections = (valid[0], valid[0])
        with self.assertRaises(ScannerExecutionError):
            self.prepare()
        self.selections = valid
        with patch.object(offline, "_copy_file", side_effect=OSError("synthetic copy failure")):
            with self.assertRaises(ScannerExecutionError):
                self.prepare()
        self.assertTrue((self.attempt / "prepared-intelligence").is_dir())
        self.assertTrue((self.rules / "rules" / "fixture.yml").is_file())
        with self.assertRaises(ScannerExecutionError):
            self.prepare()

    def test_mount_argument_injection_and_changed_permissions(self):
        """Reject delimiter injection and a copy with altered private permissions."""
        prepared = self.prepare()
        with self.assertRaises(ScannerExecutionError):
            offline.offline_create_arguments(prepared, "noctis-scan---privileged",
                                             image_volumes=b"null", **self.options())
        target = prepared.location(self.analyzers[0]) / "rules" / "fixture.yml"
        target.chmod(0o644)
        with self.assertRaises(ScannerExecutionError):
            self.args(prepared)
