"""Exercise historical CLI inspection against actually published local fixtures."""

import io
import json
import os
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from uuid import uuid4
from unittest.mock import patch

from noctis_lorica.cli import main
from noctis_lorica.generation_publication import MANIFEST_NAME
from noctis_lorica.registry_reader import registry_marker
from noctis_lorica.report_staging import REPORT_NAME
from noctis_lorica.scan_manifest import build_manifest
import test_generation_publication
import test_report_staging


class GenerationCliTests(unittest.TestCase):
    """Use synthetic provenance and real publication under protected storage."""

    def setUp(self):
        """Publish a fixture and register its project as a historical tombstone."""
        self.fixture = test_generation_publication.GenerationPublicationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.publish()
        self.f = self.fixture.f
        self.generation = self.f.generation
        self.manifest = self.fixture.manifest
        self.final = self.fixture.final
        registry_id = str(uuid4())
        registry = self.f.storage / "registry"
        projects = registry / "projects"
        projects.mkdir(parents=True, mode=0o700)
        marker = registry / "identity"
        marker.write_bytes(registry_marker(self.f.identity, registry_id))
        marker.chmod(0o600)
        record = projects / (self.generation.project_id + ".json")
        record.write_text(json.dumps({
            "schema_version": 1, "deployment_id": self.generation.deployment_id,
            "project_id": self.generation.project_id, "allocated_name": "historical",
            "source": {"forge_instance_id": "forge", "native_id": "old-source"},
            "metadata": {"namespace": "org", "name": "repo", "archived": False},
            "lifecycle": "deleted", "consumer_bindings": [], "historical_sources": [],
            "historical_consumers": [], "historical_names": [],
        }), encoding="utf-8")
        record.chmod(0o600)
        self.options = ["--storage-root", str(self.f.storage), "--deployment-id",
                        self.generation.deployment_id, "--storage-id", self.f.identity.storage_id,
                        "--registry-id", registry_id, "--project-id", self.generation.project_id,
                        "--run-id", self.generation.run_id, "--confirm-quiescent", "--format", "json"]

    def invoke(self, action, *args, options=None):
        """Capture the actual console boundary, including parser exits."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = main(["generations", action, *(self.options if options is None else options), *args])
            except SystemExit as failure:
                status = failure.code
        return status, out.getvalue(), err.getvalue()

    def selected(self, action, *args):
        """Select one exact immutable generation for a console action."""
        return self.invoke(action, "--generation-id", self.generation.generation_id, *args)

    def verify(self, digest=None):
        """Supply the separately retained fixture manifest digest."""
        return self.selected("verify", "--expected-manifest-sha256",
                             self.manifest.sha256 if digest is None else digest)

    def test_read_only_listing_show_and_verification(self):
        """Distinguish presence, declaration and independently verified bytes."""
        before = test_report_staging.contents(self.f.storage)
        with patch("noctis_lorica.storage_preflight._probe", side_effect=AssertionError("write probe")), \
                patch("noctis_lorica.coordination.FilesystemCoordinator.acquire",
                      side_effect=AssertionError("lock acquisition")):
            status, out, err = self.invoke("list")
            self.assertEqual((status, err), (0, ""))
            self.assertEqual(json.loads(out)["candidate_generation_ids"], [self.generation.generation_id])
            status, out, err = self.selected("show")
            self.assertEqual((status, err), (0, ""))
            view = json.loads(out)["generation"]
            self.assertEqual(view["integrity"], "not_verified")
            self.assertEqual(view["analyzers"][0]["findings_count"], 0)
            self.assertNotIn("inventory", view)
            self.assertNotIn("synthetic individual", out)
            status, out, err = self.verify()
            self.assertEqual((status, err), (0, ""))
            self.assertEqual(json.loads(out)["generation"]["integrity"], "verified")
        self.assertEqual(test_report_staging.contents(self.f.storage), before)

    def test_multiple_generations_no_implicit_selection(self):
        """List multiple candidates, omit private staging, and require exact selection."""
        other_id = str(uuid4())
        other = self.f.parent / other_id
        shutil.copytree(self.final, other)
        value = self.manifest.document()
        value["generation_id"] = other_id
        (other / MANIFEST_NAME).write_bytes(build_manifest(value).record)
        (self.f.parent / (".noctis-stage-" + str(uuid4()))).mkdir(mode=0o700)
        status, out, err = self.invoke("list")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(out)["candidate_generation_ids"],
                         sorted([self.generation.generation_id, other_id]))
        self.assertEqual(self.invoke("show")[0], 2)
        self.assertEqual(self.invoke("show", "--generation-id", other_id)[0], 0)
        self.assertNotEqual(self.invoke("show", "--generation-id", "latest")[0], 0)
        self.assertEqual(self.invoke("show", "--generation-id", str(uuid4()))[0], 1)

    def test_integrity_failures_preserve_bytes(self):
        """Reject wrong digest, tampering, and incomplete inventory without repair."""
        self.assertEqual(self.verify("0" * 64)[0], 1)
        file = self.final / REPORT_NAME / ".hidden"
        file.write_bytes(b"tampered report")
        before = test_report_staging.contents(self.f.storage)
        self.assertEqual(self.selected("show")[0], 0)
        status, out, err = self.verify()
        self.assertEqual((status, out), (1, ""))
        self.assertNotIn("tampered report", err)
        self.assertEqual(test_report_staging.contents(self.f.storage), before)
        file.unlink()
        self.assertEqual(self.verify()[0], 1)

    def test_manifest_failures_and_unsafe_objects(self):
        """Reject missing, incomplete, wrong-scope and unsafe manifest objects."""
        manifest = self.final / MANIFEST_NAME
        manifest.unlink()
        self.assertEqual(self.selected("show")[0], 1)
        manifest.write_bytes(b"{}")
        manifest.chmod(0o600)
        self.assertEqual(self.selected("show")[0], 1)
        wrong = self.manifest.document()
        wrong["generation_id"] = str(uuid4())
        manifest.write_bytes(build_manifest(wrong).record)
        self.assertEqual(self.selected("show")[0], 1)
        manifest.write_bytes(self.manifest.record)
        hidden = self.final / REPORT_NAME / ".hidden"
        hidden.unlink()
        hidden.symlink_to(self.f.source / ".hidden")
        self.assertEqual(self.verify()[0], 1)
        manifest.unlink()
        os.mkfifo(manifest, mode=0o600)
        self.assertEqual(self.selected("show")[0], 1)
        manifest.unlink()
        manifest.symlink_to(self.f.source / ".hidden")
        self.assertEqual(self.selected("show")[0], 1)

    def test_noncanonical_and_terminal_safe_output(self):
        """Show escaped declared metadata without calling it verified evidence."""
        value = self.manifest.document()
        value["source"]["name"] = "historical-\u00e9"
        manifest = self.final / MANIFEST_NAME
        manifest.write_bytes(json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))
        status, out, err = self.selected("show")
        self.assertEqual((status, err), (0, ""))
        self.assertIn("\\u00e9", out)
        self.assertFalse(json.loads(out)["generation"]["canonical_manifest"])
        self.assertEqual(self.verify(build_manifest(value).sha256)[0], 1)

    def test_independent_identity_and_quiescence(self):
        """Require registry membership, expected identities and explicit protection."""
        for option in ("--project-id", "--run-id", "--storage-id", "--registry-id"):
            with self.subTest(option=option):
                options = self.options.copy()
                options[options.index(option) + 1] = str(uuid4())
                status, out, _ = self.invoke("list", options=options)
                self.assertNotEqual(status, 0)
                self.assertEqual(out, "")
        options = [option for option in self.options if option != "--confirm-quiescent"]
        self.assertEqual(self.invoke("list", options=options)[0], 2)
        self.assertEqual(self.selected("verify")[0], 2)
