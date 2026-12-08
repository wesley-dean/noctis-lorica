"""Verify the raw reference scanner boundary without a real Docker daemon."""

import copy
import hashlib
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.megalinter_scanner import (
    DockerScanRuntime, RAW_EVIDENCE_NAME, REPORT_NAME, ScannerExecutionError,
    ScannerExecutionIdentity, create_arguments, create_offline_arguments,
    execute_request, parse_execution_identity, prepare_scan, verify_configured_user,
    verify_local_execution_identity,
)
from noctis_lorica.observation_protocol import parse_observation_response
from noctis_lorica.plugin_manifest import parse_manifest
from noctis_lorica.plugin_runner import InvocationTimeout
from noctis_lorica.scanner_execution_identity import ScannerExecutionIdentityError
from test_intelligence_selection import trivy_selection

IMAGE = "example/scanner"
DIGEST = "sha256:" + "a" * 64
LOCAL = "sha256:" + "b" * 64
CONTAINER = "c" * 64
GENERATION = "b7f9303f-28e0-4c44-8fa4-a3e7d85238ca"
PROJECT = "f5ca3918-ea18-43d3-b5ba-05031525f35a"


class ScannerAdapterTests(unittest.TestCase):
    """Capture fixed runtime vectors and verify conservative raw evidence."""

    def setUp(self):
        """Allocate protected sibling source/output roots and fake runtime metadata."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.storage, self.workspace = self.root / "storage", self.root / "workspace"
        self.attempt = self.workspace / "attempt"
        self.source, self.output = self.attempt / "source", self.attempt / "output"
        self.yaml = self.root / "central.yml"
        self.runtime_config = self.root / "docker-config"
        self.executable = self.root / "docker"
        self.socket = self.root / "docker.sock"
        for directory in (self.storage, self.workspace, self.attempt, self.source, self.output,
                          self.runtime_config):
            directory.mkdir(mode=0o700)
        self.yaml.write_bytes(b"fixture: true\n")
        self.yaml.chmod(0o600)
        (self.source / ".mega-linter.yml").write_text("untrusted: true\n", encoding="utf-8")
        self.executable.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.executable.chmod(0o700)
        self.server = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.server.close)
        self.server.bind(str(self.socket))
        self.request = {
            "contract_version": 1, "request_id": "request-one", "instance_id": "scanner-one",
            "operation": "scan",
            "configuration": {
                "policy": {"image": IMAGE, "tag": "reviewed-tag", "config_path": str(self.yaml),
                           "execution_identity": {"uid": 1000, "gid": 1000}},
                "repository_digest": DIGEST, "local_image_id": LOCAL, "declared_version": "fixture-version",
                "runtime": {"executable": str(self.executable), "socket": str(self.socket),
                            "config_directory": str(self.runtime_config)},
                "storage_root": str(self.storage), "workspace_root": str(self.workspace),
                "excluded_roots": [], "timeout_seconds": 60,
            },
            "parameters": {
                "project_id": PROJECT, "generation_id": GENERATION,
                "revision": {"algorithm": "sha1", "oid": "d" * 40},
                "source_workspace": str(self.source), "output_root": str(self.output),
                "configuration_digest": hashlib.sha256(self.yaml.read_bytes()).hexdigest(),
                "expected_analyzers": ["SEMGREP"],
            },
        }
        self.runtime = Mock()
        self.factory = Mock(return_value=self.runtime)
        self.runtime.command.side_effect = self.command
        self.exit_code = 1
        self.create_failure = False
        self.wait_timeout = False
        self.cleanup_failure = False
        self.image_mismatch = False
        self.user_mismatch = False
        self.produce_reports = True

    def command(self, args, deadline):
        """Simulate explicit Docker commands and produce fictional report bytes."""
        if args[:2] == ("image", "inspect"):
            return json.dumps({"Id": LOCAL, "RepoTags": [IMAGE + ":reviewed-tag"],
                               "RepoDigests": [IMAGE + "@" + DIGEST],
                               "Version": "fixture-version"}).encode()
        if args[:2] == ("container", "create"):
            if self.create_failure:
                raise InvocationTimeout("private diagnostic")
            return (CONTAINER + "\n").encode()
        if args[:2] == ("container", "inspect"):
            image = "sha256:" + "e" * 64 if self.image_mismatch else LOCAL
            user = "1000:1001" if self.user_mismatch else "1000:1000"
            return (image + "\t" + user + "\n").encode()
        if args[:2] == ("container", "start"):
            if self.produce_reports:
                (self.output / REPORT_NAME / "fixture.sarif").write_bytes(b"fictional")
            return (CONTAINER + "\n").encode()
        if args[:2] == ("container", "wait"):
            if self.wait_timeout:
                raise InvocationTimeout("private diagnostic")
            return str(self.exit_code).encode() + b"\n"
        if args[:2] == ("container", "rm"):
            if self.cleanup_failure:
                raise InvocationTimeout("private diagnostic")
            return (CONTAINER + "\n").encode()
        raise AssertionError("unexpected fake runtime command")

    def invoke(self, environment=None):
        """Call the actual wire adapter and validate its correlated failure response."""
        raw = json.dumps(self.request).encode()
        with patch("noctis_lorica.adapters.megalinter_scanner.verify_local_execution_identity"):
            data, status = execute_request(raw, {} if environment is None else environment,
                                           runtime_factory=self.factory)
        self.assertEqual(status, 1)
        result = parse_observation_response(data, request=raw)
        self.assertEqual(result["outcome"], "failure")
        self.assertIsNone(result["result"])
        return result

    def evidence(self):
        """Load the protected raw workspace evidence for synthetic assertions."""
        path = self.output / RAW_EVIDENCE_NAME
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return json.loads(path.read_bytes())

    def test_execution_identity_closed_numeric_selection(self):
        """Reject missing, coerced, reserved and root identities without defaults."""
        identity = parse_execution_identity({"uid": 1000, "gid": 1001})
        self.assertEqual(identity, ScannerExecutionIdentity(1000, 1001))
        self.assertEqual(identity.docker_user, "1000:1001")
        for value in (None, {}, {"uid": 1000}, {"uid": 1000, "gid": 1000, "home": "/host"},
                      {"uid": 0, "gid": 1000}, {"uid": 1000, "gid": 0},
                      {"uid": True, "gid": 1000}, {"uid": 1000, "gid": "1000"},
                      {"uid": -1, "gid": 1000}, {"uid": 1000, "gid": 4294967295},
                      {"uid": 4294967296, "gid": 1000}):
            with self.subTest(value=value), self.assertRaises(ScannerExecutionError):
                parse_execution_identity(value)
        with self.assertRaises(ScannerExecutionIdentityError):
            ScannerExecutionIdentity(0, 1000)
        self.assertEqual(ScannerExecutionIdentity(4294967294, 1).docker_user, "4294967294:1")

    def test_configured_user_requires_exact_numeric_pair(self):
        """Docker Config.User comparison does not accept aliases or missing groups."""
        identity = ScannerExecutionIdentity(1000, 1001)
        verify_configured_user(identity, "1000:1001")
        for observed in ("", "root", "1000", "1000:1000", "01000:1001", "1000:1001\n", None, 1000):
            with self.subTest(observed=observed), self.assertRaises(ScannerExecutionError):
                verify_configured_user(identity, observed)

    def candidate_plan(self):
        """Allocate the actual report child for a non-root local fixture."""
        if os.geteuid() == 0 or os.getegid() == 0:
            self.skipTest("candidate requires non-root local UID and GID")
        self.request["configuration"]["policy"]["execution_identity"] = {
            "uid": os.geteuid(), "gid": os.getegid(),
        }
        plan = prepare_scan(self.request)
        plan.reports.mkdir(mode=0o700)
        return plan, ScannerExecutionIdentity(os.geteuid(), os.getegid())

    def test_candidate_vector_preserves_original_isolation(self):
        """Only numeric identity and fixed container HOME/cache extend the baseline."""
        plan, identity = self.candidate_plan()
        name = "noctis-scan-" + GENERATION
        legacy = create_arguments(plan, name)
        expected = list(legacy)
        expected[4:4] = ["--user", identity.docker_user]
        workdir = expected.index("--workdir")
        expected[workdir + 2:workdir + 2] = ["--env", "HOME=/tmp", "--env", "XDG_CACHE_HOME=/tmp/noctis-cache"]
        verify_local_execution_identity(plan, identity)
        self.assertEqual(create_offline_arguments(plan, name, identity), tuple(expected))
        self.assertEqual([p.stat().st_mode & 0o777 for p in (plan.source, plan.output, plan.reports)],
                         [0o700, 0o700, 0o700])
        self.assertNotIn("--group-add", expected)

    def test_candidate_identity_mismatch_and_unsafe_permissions(self):
        """Reject changed identity, missing/private report child and unreadable policy."""
        plan, identity = self.candidate_plan()
        name = "noctis-scan-" + GENERATION
        for selected in (None, ScannerExecutionIdentity(1 if identity.uid != 1 else 2, identity.gid),
                         ScannerExecutionIdentity(identity.uid, 1 if identity.gid != 1 else 2)):
            with self.subTest(selected=selected), self.assertRaises(ScannerExecutionError):
                create_offline_arguments(plan, name, selected)
        for path, mode in ((plan.source, 0o755), (plan.reports, 0o750), (plan.output, 0o500),
                           (self.yaml, 0o200)):
            original = path.stat().st_mode & 0o777
            try:
                path.chmod(mode)
                with self.subTest(path=path), self.assertRaises(ScannerExecutionError):
                    create_offline_arguments(plan, name, identity)
            finally:
                path.chmod(original)
        plan.reports.rmdir()
        with self.assertRaises(ScannerExecutionError):
            create_offline_arguments(plan, name, identity)
        plan.reports.symlink_to(plan.source, target_is_directory=True)
        with self.assertRaises(ScannerExecutionError):
            create_offline_arguments(plan, name, identity)

    def test_prepared_intelligence_wire_is_dormant(self):
        """Exact compact selection is validated, but no legacy invocation is allowed."""
        pins = trivy_selection(self.root)
        self.request["configuration"]["policy"].update(
            image="ghcr.io/oxsecurity/megalinter-security", prepared_intelligence=pins)
        self.request["parameters"]["expected_analyzers"] = ["REPOSITORY_TRIVY"]
        self.assertIsNotNone(prepare_scan(self.request).policy.prepared_intelligence)
        self.invoke()
        self.runtime.command.assert_not_called()
        self.assertFalse((self.output / REPORT_NAME).exists())
        self.request["parameters"]["expected_analyzers"] = ["REPOSITORY_SEMGREP"]
        with self.assertRaises(ScannerExecutionError):
            prepare_scan(self.request)

    def test_candidate_cannot_be_activated_by_legacy_request(self):
        """The existing closed wire envelope cannot select the staged corrected profile."""
        self.request["configuration"]["execution_identity"] = {"uid": 1000, "gid": 1000}
        self.assertEqual(self.invoke()["errors"][0]["code"], "invalid_configuration")
        self.factory.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_raw_exit_and_fixed_vector(self):
        """Use pinned image, isolated mounts and fixed policy; do not classify findings."""
        result = self.invoke()
        self.assertEqual(result["errors"][0]["code"], "incomplete")
        commands = [call.args[0] for call in self.runtime.command.call_args_list]
        self.assertEqual([args[:2] for args in commands], [
            ("image", "inspect"), ("container", "create"), ("container", "inspect"),
            ("container", "start"), ("container", "wait"), ("container", "rm")])
        self.assertEqual(commands[0][-1], IMAGE + "@" + DIGEST)
        create = commands[1]
        mount_prefix = ",bind-recursive=disabled,bind-propagation=rprivate"
        self.assertEqual(create, (
            "container", "create", "--name", "noctis-scan-" + GENERATION,
            "--user", "1000:1000", "--pull=never", "--restart=no", "--network=none", "--ipc=private",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--log-driver=none",
            "--cpus", "2", "--memory", "4096m", "--memory-swap", "4096m",
            "--pids-limit", "256",
            "--mount", "type=bind,src=" + str(self.source) + ",dst=/tmp/lint" + mount_prefix + ",readonly",
            "--mount", "type=bind,src=" + str(self.yaml) + ",dst=/etc/noctis/central.yml" + mount_prefix + ",readonly",
            "--mount", "type=bind,src=" + str(self.output / REPORT_NAME) + ",dst=/tmp/noctis-reports" + mount_prefix,
            "--workdir", "/tmp/lint",
            "--env", "HOME=/tmp", "--env", "XDG_CACHE_HOME=/tmp/noctis-cache",
            "--env", "DEFAULT_WORKSPACE=/tmp/lint",
            "--env", "MEGALINTER_CONFIG=/etc/noctis/central.yml",
            "--env", "REPORT_OUTPUT_FOLDER=/tmp/noctis-reports",
            "--env", "APPLY_FIXES=none", "--env", "CLEAR_REPORT_FOLDER=false",
            "--", LOCAL,
        ))
        self.assertIn("--pull=never", create)
        self.assertIn("--network=none", create)
        self.assertIn("--cap-drop=ALL", create)
        self.assertIn("--security-opt=no-new-privileges", create)
        self.assertIn("--pids-limit", create)
        mounts = [create[index + 1] for index, item in enumerate(create) if item == "--mount"]
        self.assertEqual(len(mounts), 3)
        self.assertIn("src=" + str(self.source) + ",dst=/tmp/lint,", mounts[0])
        self.assertTrue(mounts[0].endswith(",readonly"))
        self.assertIn("src=" + str(self.yaml) + ",dst=/etc/noctis/central.yml,", mounts[1])
        self.assertTrue(mounts[1].endswith(",readonly"))
        self.assertIn("src=" + str(self.output / REPORT_NAME) + ",dst=/tmp/noctis-reports,", mounts[2])
        self.assertNotIn("readonly", mounts[2])
        self.assertTrue(all("bind-recursive=disabled" in item for item in mounts))
        self.assertNotIn(str(self.storage), " ".join(create))
        self.assertNotIn(str(self.socket), " ".join(create))
        self.assertNotIn(str(self.source / ".mega-linter.yml"), " ".join(create))
        self.assertIn("MEGALINTER_CONFIG=/etc/noctis/central.yml", create)
        self.assertIn("APPLY_FIXES=none", create)
        record = self.evidence()
        self.assertEqual(record["process"]["exit_code"], 1)
        self.assertEqual(record["process"]["cleanup"], "confirmed")
        self.assertEqual(record["process"]["report_state"], "present")
        self.assertEqual(record["report_path"], REPORT_NAME)
        self.assertEqual(record["execution_identity"], {"uid": 1000, "gid": 1000})
        self.assertEqual((self.output / REPORT_NAME / "fixture.sarif").read_bytes(), b"fictional")

    def test_exit_zero_without_report_not_success(self):
        """An empty report root and exit zero are only raw observations."""
        self.exit_code = 0
        self.produce_reports = False
        self.assertEqual(self.invoke()["errors"][0]["code"], "incomplete")
        self.assertEqual(self.evidence()["process"]["exit_code"], 0)
        self.assertEqual(self.evidence()["process"]["report_state"], "empty")

    def test_timeout_cleanup(self):
        """Wait timeout still attempts exact-ID removal under an independent budget."""
        self.wait_timeout = True
        self.assertEqual(self.invoke()["errors"][0]["code"], "operation_failed")
        process = self.evidence()["process"]
        self.assertTrue(process["timed_out"])
        self.assertIsNone(process["exit_code"])
        self.assertEqual(process["cleanup"], "confirmed")
        self.assertEqual(self.runtime.command.call_args.args[0],
                         ("container", "rm", "--force", "--volumes", "--", CONTAINER))

    def test_uncertain_creation_no_remove_by_name(self):
        """Uncertain create cannot establish ownership; do not delete by guessed name."""
        self.create_failure = True
        self.invoke()
        process = self.evidence()["process"]
        self.assertTrue(process["timed_out"])
        self.assertEqual(process["cleanup"], "uncertain")
        self.assertEqual(process["report_state"], "unobserved")
        self.assertEqual(process["container_name"], "noctis-scan-" + GENERATION)
        self.assertIsNone(process["container_id"])
        self.assertEqual(self.runtime.command.call_count, 2)

    def test_cleanup_failure_blocks_report_observation(self):
        """A known exit status is insufficient if removal remains uncertain."""
        self.cleanup_failure = True
        self.invoke()
        process = self.evidence()["process"]
        self.assertEqual(process["cleanup"], "uncertain")
        self.assertEqual(process["report_state"], "unobserved")
        self.assertIsNone(process["configuration_unchanged"])

    def test_created_image_mismatch_never_starts(self):
        """Check actual created image before executing and remove only the returned ID."""
        self.image_mismatch = True
        self.invoke()
        commands = [call.args[0][:2] for call in self.runtime.command.call_args_list]
        self.assertNotIn(("container", "start"), commands)
        self.assertEqual(commands[-1], ("container", "rm"))
        self.assertEqual(self.evidence()["process"]["stage"], "verify_container")

    def test_created_user_mismatch_never_starts(self):
        """Reject a created container whose configured numeric user differs."""
        self.user_mismatch = True
        self.invoke()
        commands = [call.args[0][:2] for call in self.runtime.command.call_args_list]
        self.assertNotIn(("container", "start"), commands)
        self.assertEqual(commands[-1], ("container", "rm"))
        self.assertEqual(self.evidence()["process"]["stage"], "verify_container")

    def test_preparation_refusals(self):
        """Reject changed YAML, nonempty output and credentials before runtime access."""
        self.assertEqual(self.invoke({"NOCTIS_CREDENTIAL": "fixture-value"})["errors"][0]["code"], "unauthorized")
        self.yaml.write_bytes(b"changed\n")
        self.assertEqual(self.invoke()["errors"][0]["code"], "invalid_configuration")
        self.yaml.write_bytes(b"fixture: true\n")
        (self.output / "occupied").touch()
        self.assertEqual(self.invoke()["errors"][0]["code"], "invalid_configuration")
        self.factory.assert_not_called()

    def test_untrusted_launch_overrides_denied(self):
        """Reject executable, config, mount and argument overrides before runtime use."""
        original = copy.deepcopy(self.request)
        for field, value in (
            ("runtime.executable", str(self.source / "docker")),
            ("runtime.config_directory", str(self.storage)),
            ("policy.config_path", str(self.source / ".mega-linter.yml")),
            ("policy.network", "host"),
            ("policy.mounts", {"source": "read-write", "configuration": "read-only",
                               "reports": "read-write"}),
            ("extra_arguments", ["--privileged"]),
        ):
            with self.subTest(field=field):
                self.request = copy.deepcopy(original)
                target = self.request["configuration"]
                parts = field.split(".")
                if len(parts) == 2:
                    target = target[parts[0]]
                target[parts[-1]] = value
                self.assertEqual(self.invoke()["errors"][0]["code"], "invalid_configuration")
                self.factory.assert_not_called()
                self.assertEqual(list(self.output.iterdir()), [])

    def test_failure_diagnostics_do_not_reflect_synthetic_secrets(self):
        """Keep a fake runtime's sensitive diagnostic out of response and raw evidence."""
        sentinel = "synthetic-dojo-diagnostic-value"
        self.runtime.command.side_effect = InvocationTimeout(sentinel)
        response = self.invoke()
        self.assertNotIn(sentinel, json.dumps(response))
        self.assertNotIn(sentinel, (self.output / RAW_EVIDENCE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(self.evidence()["process"]["cleanup"], "not_attempted")

    def test_local_cli_uses_explicit_environment(self):
        """Validate actual local endpoint selection and capture direct subprocess arguments."""
        runtime = DockerScanRuntime(self.executable, self.socket, self.runtime_config)
        with patch("noctis_lorica.adapters.megalinter_scanner.subprocess.Popen") as popen, \
                patch("noctis_lorica.adapters.megalinter_scanner._exchange", return_value=b"fixture"), \
                patch("noctis_lorica.adapters.megalinter_scanner._cleanup", return_value=0), \
                patch.dict(os.environ, {"DOCKER_HOST": "tcp://untrusted.invalid", "NOCTIS_CREDENTIAL": "fixture",
                                        "NOCTIS_SECRET_PERSONAL": "synthetic-forge-value",
                                        "NOCTIS_SECRET_DD": "synthetic-dojo-value",
                                        "DOCKER_CONFIG": str(self.source)}):
            import time
            self.assertEqual(runtime.command(("image", "inspect", LOCAL), time.monotonic() + 30), b"fixture")
        args, kwargs = popen.call_args
        self.assertEqual(args[0][:5], [str(self.executable), "--host", "unix://" + str(self.socket),
                                      "--config", str(self.runtime_config)])
        self.assertEqual(kwargs["env"], {"PATH": "/usr/bin:/bin", "HOME": str(self.runtime_config),
                                        "LANG": "C", "LC_ALL": "C"})
        self.assertTrue(kwargs["close_fds"])
        self.assertTrue(kwargs["start_new_session"])
        self.assertFalse(kwargs["shell"])
        self.executable.unlink()
        with self.assertRaises(Exception):
            DockerScanRuntime(self.executable, self.socket, self.runtime_config)

    def test_manifest(self):
        """The checked-in inert installation example declares only the scan capability."""
        path = Path(__file__).resolve().parents[2] / "doc/megalinter-scanner-plugin.example.json"
        manifest = parse_manifest(path.read_bytes())
        self.assertEqual(manifest.kind, "scanner")
        self.assertEqual(manifest.capabilities, ("scan",))
        self.assertEqual(manifest.required_executables, ("docker",))
