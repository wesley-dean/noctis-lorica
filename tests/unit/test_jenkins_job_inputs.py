"""Verify the external Jenkins input boundary with synthetic protected files."""

import copy
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

_ROOT = Path(__file__).resolve().parents[2]
_HELPER = runpy.run_path(str(_ROOT / "jenkins/job_inputs.py"))
load_configuration = _HELPER["load_configuration"]
select_phase_job = _HELPER["select_phase_job"]
JenkinsInputError = _HELPER["JenkinsInputError"]


class JenkinsInputTests(unittest.TestCase):
    """Exercise strict read-only validation, routing and exact original selectors."""

    def setUp(self):
        """Establish an independently selected synthetic configuration and run."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.path = self.base / "jenkins.json"
        self.run_id = str(uuid4())
        self.config = {
            "schema_version": 1, "enabled": True,
            "deployment_id": "nightly",
            "deployment_config_path": "/etc/noctis/deployment.json",
            "expected_storage_id": str(uuid4()),
            "expected_registry_id": str(uuid4()),
            "schedule": {"cron": "H 2 * * *", "timezone": "UTC"},
            "jobs": {phase: "security/" + phase for phase in ("parent", "discovery", "scan", "consume")},
            "runner_labels": {"discovery": "trusted && forge", "scan": "scanner", "consume": "trusted-dd"},
            "credential_bindings": [
                {"credential_id": "forge-a", "jenkins_credential_id": "forge-a-token",
                 "environment_name": "NOCTIS_SECRET_FORGE_A"},
                {"credential_id": "forge-b", "jenkins_credential_id": "forge-b-token",
                 "environment_name": "NOCTIS_SECRET_FORGE_B"},
            ],
        }
        self.write()

    def write(self, config=None):
        """Write synthetic operator data at the test-only selected location."""
        self.path.write_text(json.dumps(self.config if config is None else config), encoding="utf-8")
        self.path.chmod(0o600)

    def selection(self, phase="discovery"):
        """Return a fictional exact input projection, not real authority."""
        row = {
            "phase": phase, "mode": "new" if phase == "discovery" else "original",
            "deployment_id": self.config["deployment_id"],
            "storage_id": self.config["expected_storage_id"],
            "registry_id": self.config["expected_registry_id"],
            "run_id": self.run_id, "header_sha256": None if phase == "discovery" else "a" * 64,
            "authority_path": "/etc/noctis/control/authority.json", "authority_sha256": "b" * 64,
            "evidence_directory": "/etc/noctis/control/evidence",
            "implementations": ["forge-a=github", "scanner=megalinter"],
        }
        if phase == "scan":
            row["supervision_directory"] = "/etc/noctis/control/supervision"
        elif phase == "consume":
            row.update(consumer_id="dd", plan_path="/etc/noctis/control/plan.json",
                       plan_sha256="c" * 64, project_id=None)
        return row

    def test_protected_configuration_and_exact_discovery_arguments(self):
        """Retain exact placement and argv without mutation or authority manufacture."""
        before = self.path.read_bytes()
        config = load_configuration(str(self.path))
        self.assertEqual(config, self.config)
        config["jobs"]["discovery"] = "changed"
        row = self.selection()
        unchanged = copy.deepcopy(row)
        job = select_phase_job(str(self.path), "discovery", self.run_id, row)
        self.assertEqual(job.job_name, "security/discovery")
        self.assertEqual(job.runner_label, "trusted && forge")
        self.assertEqual(job.arguments, (
            "discover", "--config", self.config["deployment_config_path"],
            "--deployment-id", "nightly", "--storage-id", self.config["expected_storage_id"],
            "--registry-id", self.config["expected_registry_id"], "--run-id", self.run_id,
            "--new-run", "--authority", row["authority_path"], "--authority-sha256", "b" * 64,
            "--evidence-directory", row["evidence_directory"],
            "--implementation", "forge-a=github", "--implementation", "scanner=megalinter",
            "--format", "json",
        ))
        self.assertEqual(row, unchanged)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.base.iterdir()), [self.path])
        self.assertNotIn(self.run_id, repr(job))

    def test_exact_pending_scan_and_consume_arguments(self):
        """Preserve explicit original headers, scan supervision and named plan pins."""
        for phase in ("discovery", "scan", "consume"):
            with self.subTest(phase=phase):
                row = self.selection(phase)
                if phase == "discovery":
                    row.update(mode="pending", header_sha256="a" * 64)
                if phase == "consume":
                    row["project_id"] = str(uuid4())
                args = select_phase_job(str(self.path), phase, self.run_id, row).arguments
                self.assertEqual(args[0], "discover" if phase == "discovery" else phase)
                self.assertNotIn("--new-run", args)
                self.assertEqual(args[args.index("--header-sha256") + 1], "a" * 64)
                self.assertEqual("--supervision-directory" in args, phase == "scan")
                self.assertEqual("--plan-sha256" in args, phase == "consume")
                self.assertEqual("--project" in args, phase == "consume")
                self.assertNotIn("--credential", args)

    def test_disabled_and_invalid_configuration(self):
        """Reject unknown fields, types, placeholders and ambiguous metadata."""
        changes = (
            ("enabled", False), ("enabled", 1), ("schema_version", True),
            ("schema_version", 2), ("deployment_id", "example-deployment"),
            ("deployment_config_path", "/etc/../noctis.json"),
            ("expected_storage_id", "00000000-0000-0000-0000-000000000000"),
            ("expected_registry_id", None), ("storage_root", "/tmp/state"),
            ("schedule", {"cron": "TZ=UTC\nH 2 * * *", "timezone": "UTC"}),
            ("schedule", {"cron": "H 2 * * *", "timezone": "Not/A_Real_Zone"}),
            ("schedule", {"cron": "", "timezone": "UTC"}),
            ("jobs", dict.fromkeys(self.config["jobs"], "security/same")),
            ("jobs", dict(self.config["jobs"], scan="security/../scan")),
            ("runner_labels", dict(self.config["runner_labels"], scan="example-scan")),
        )
        for field, value in changes:
            with self.subTest(field=field, value=value):
                self.write(dict(self.config, **{field: value}))
                with self.assertRaisesRegex(JenkinsInputError, "^invalid or unavailable Jenkins configuration$"):
                    load_configuration(str(self.path))
        for key in ("credential_id", "jenkins_credential_id", "environment_name"):
            with self.subTest(duplicate=key):
                config = copy.deepcopy(self.config)
                config["credential_bindings"][1][key] = config["credential_bindings"][0][key]
                self.write(config)
                with self.assertRaises(JenkinsInputError):
                    load_configuration(str(self.path))
        config = copy.deepcopy(self.config)
        config["credential_bindings"][0]["secret"] = "synthetic-secret"
        self.write(config)
        with self.assertRaises(JenkinsInputError) as failure:
            load_configuration(str(self.path))
        self.assertNotIn("synthetic-secret", str(failure.exception))

    def test_protected_loader_rejects_unsafe_files_and_ambiguous_json(self):
        """Reject duplicate nested members, writable files, aliases and missing files."""
        self.path.write_text('{"schedule":{"cron":"x","cron":"y"}}', encoding="utf-8")
        with self.assertRaises(JenkinsInputError):
            load_configuration(str(self.path))
        self.write()
        self.path.chmod(0o660)
        with self.assertRaises(JenkinsInputError):
            load_configuration(str(self.path))
        self.path.chmod(0o600)
        alias = self.base / "alias.json"
        alias.symlink_to(self.path)
        with self.assertRaises(JenkinsInputError):
            load_configuration(str(alias))
        with self.assertRaises(JenkinsInputError):
            load_configuration(str(self.base / "missing.json"))
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaises(JenkinsInputError):
            load_configuration(str(self.path))

    def test_phase_rejects_mismatch_unsafe_and_extra_parameters(self):
        """Deny substitution and arbitrary flags instead of broadening admission."""
        changes = (
            ("phase", "scan"), ("deployment_id", "other"),
            ("storage_id", str(uuid4())), ("registry_id", str(uuid4())),
            ("run_id", str(uuid4())), ("mode", "replay"),
            ("header_sha256", "a" * 64), ("authority_sha256", "0" * 64),
            ("authority_path", "/etc/../secret.json"),
            ("evidence_directory", "relative"), ("implementations", ["a=github", "a=gitea"]),
            ("implementations", ["a=unknown"]), ("runner_label", "untrusted"),
            ("command", "sh"), ("new_run", True), ("credential", "synthetic-secret"),
        )
        for key, value in changes:
            with self.subTest(key=key):
                row = dict(self.selection(), **{key: value})
                with self.assertRaisesRegex(JenkinsInputError, "^invalid or unavailable Jenkins phase selection$"):
                    select_phase_job(str(self.path), "discovery", self.run_id, row)
        for field in self.selection():
            with self.subTest(missing=field):
                row = self.selection()
                del row[field]
                with self.assertRaises(JenkinsInputError):
                    select_phase_job(str(self.path), "discovery", self.run_id, row)
        with self.assertRaises(JenkinsInputError):
            select_phase_job(str(self.path), "parent", self.run_id, self.selection())
        for phase in ("scan", "consume"):
            row = self.selection(phase)
            row["header_sha256"] = None
            with self.assertRaises(JenkinsInputError):
                select_phase_job(str(self.path), phase, self.run_id, row)
        row = self.selection("consume")
        row["plan_sha256"] = "invalid"
        with self.assertRaises(JenkinsInputError):
            select_phase_job(str(self.path), "consume", self.run_id, row)
