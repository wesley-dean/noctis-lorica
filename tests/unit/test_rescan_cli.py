"""Exercise the explicit prepared rescan command through actual offline runtime."""

import json
import shutil
import unittest
from pathlib import Path

from noctis_lorica.run_header import _hash
import test_phase_cli
import test_rescan_runtime


class RescanCliTests(unittest.TestCase):
    """Use prepared original and derived fixtures, not a substituted runtime."""

    def setUp(self):
        """Publish protected prepared state and the actual selected deployment file."""
        self.r = test_rescan_runtime.RescanRuntimeTests()
        self.addCleanup(self.r.doCleanups)
        self.r.setUp()
        self.c = test_phase_cli.PhaseCliTests()
        self.c.fixture_state, self.c.f = self.r.fixture, self.r.f
        self.c.config = self.r.f.root / "deployment.json"
        self.r.f.write(self.c.config, self.r.f.f.settings)

    def arguments(self):
        """Publish independent fictional issuer records and select exact prepared run."""
        self.r.f.build(publish_only=True)
        scope = self.r.f.scope
        return ["rescan", "--config", str(self.c.config), "--deployment-id", scope.deployment_id,
                "--storage-id", scope.storage_id, "--registry-id", scope.registry_id,
                "--run-id", scope.run_id, "--header-sha256", scope.header_sha256,
                "--authority", str(self.r.f.authority),
                "--authority-sha256", _hash(self.r.f.authority.read_bytes()),
                "--evidence-directory", str(self.r.f.evidence),
                "--supervision-directory", str(self.r.fixture.supervision),
                "--implementation", "example-scanner=megalinter"]

    def test_success_preserves_original_and_distinct_cli(self):
        """Execute only explicit rescan, publish the new generation and preserve original bytes."""
        args = self.arguments()
        for argv in (["resume", *args], ["rescan"], [*args, "--new-run"]):
            self.assertEqual(self.c.invoke(argv)[0], 2)
        self.assertNotEqual(self.c.invoke(["scan", *args[1:]], scan=True)[0], 0)
        self.assertIsNone(self.r.checkpoint())
        status, output, diagnostic = self.c.invoke(args, scan=True)
        self.assertEqual((status, diagnostic), (0, ""), output)
        value = json.loads(output)
        self.assertEqual((value["phase"], value["mode"], value["status"]), ("scan", "rescan", "success"))
        self.assertEqual(value["run_id"], self.r.header.run_id)
        self.assertEqual(value["original"]["source_run_id"], self.r.d.original.run_id)
        self.assertEqual(value["original"]["generation_id"],
                         self.r.d.scan.current["generation"]["generation_id"])
        project, = value["projects"]
        self.assertEqual(project["generation_id"], self.r.row["generation_id"])
        self.assertEqual(project["checkpoint_sha256"], self.r.checkpoint().sha256)
        self.assertEqual(self.r.d.original_bytes(), self.r.before)
        directory = self.r.d.identity.root / "runs" / self.r.header.run_id
        self.assertEqual({p.name for p in directory.iterdir()}, {"header.json", self.r.key.filename})
        self.assertNotEqual(self.c.invoke(args, scan=True)[0], 0)

    def test_denied_then_unavailable_revision(self):
        """Fail closed when protection is withdrawn or the exact source disappears."""
        args = self.arguments()
        self.r.fixture.deny.add("rescan_original")
        status, output, _ = self.c.invoke(args, scan=True)
        self.assertNotEqual(status, 0)
        self.assertEqual(output, "")
        self.assertIsNone(self.r.checkpoint())
        self.r.fixture.deny.clear()
        shutil.rmtree(Path(self.r.fixture.origins["42"][0]))
        status, output, diagnostic = self.c.invoke([*args, "--format", "text"], scan=True)
        self.assertEqual(status, 1)
        self.assertIn('mode: "rescan"', output)
        self.assertIn('status: "failure"', output)
        self.assertIn("rescan incomplete", diagnostic)
        self.assertNotEqual(self.r.checkpoint().state, "success")
        self.assertEqual(self.r.d.original_bytes(), self.r.before)
