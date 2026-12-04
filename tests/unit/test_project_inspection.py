"""Verify UUID-keyed inspection against protected synthetic local storage."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.project_inspection import locate_project_paths
from noctis_lorica.registry_cli import AmbiguousProjectError, ProjectNotFoundError, _select
from noctis_lorica.registry_reader import JsonRegistryReader, RegistryReadError, RegistrySnapshot
from noctis_lorica.storage_preflight import preflight_storage, storage_marker
from test_registry_cli import RegistryFixture, _FIRST, _SECOND, _STORAGE, _REGISTRY


class ProjectPathTests(RegistryFixture):
    """Exercise actual filesystem presence checks and source path selection."""

    def selected(self):
        """Return a verified storage observation and current record fixture."""
        identity = preflight_storage(self.root, deployment_id="deployment", storage_id=_STORAGE)
        record = JsonRegistryReader(identity, registry_id=_REGISTRY).read().by_id(_FIRST)
        return identity, record

    def test_uuid_paths_survive_rename_and_absence(self):
        """A display or source rename cannot change the UUID-keyed locations."""
        self.write_record(_FIRST, "name")
        identity, record = self.selected()
        before = self.contents()
        result = locate_project_paths(identity, record)
        renamed = replace(record, allocated_name="new", metadata=replace(record.metadata, name="new"))
        self.assertEqual(locate_project_paths(identity, renamed), result)
        paths = result["paths"]
        self.assertTrue(paths["registry_record"]["present"])
        self.assertFalse(paths["project_settings"]["present"])
        self.assertFalse(paths["reports"]["present"])
        self.assertEqual(paths["project_settings"]["path"], str(self.root / "config/projects" / (_FIRST + ".json")))
        self.assertEqual(self.contents(), before)
        settings = Path(paths["project_settings"]["path"])
        settings.parent.mkdir(parents=True)
        settings.write_text("{}", encoding="utf-8")
        settings.chmod(0o600)
        Path(paths["reports"]["path"]).mkdir(parents=True)
        self.assertTrue(all(item["present"] for item in locate_project_paths(identity, record)["paths"].values()))

    def test_unsafe_or_missing_required_path(self):
        """Do not follow linked ancestors or accept lost registry records."""
        path = self.write_record(_FIRST, "name")
        identity, record = self.selected()
        (self.root / "config").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(RegistryReadError):
            locate_project_paths(identity, record)
        (self.root / "config").unlink()
        path.unlink()
        with self.assertRaises(RegistryReadError):
            locate_project_paths(identity, record)

    def test_source_path_union(self):
        """Exact path selection must reject cross-installation and name ambiguity."""
        self.write_record(_FIRST, "name")
        identity, record = self.selected()
        self.assertEqual(_select(RegistrySnapshot((record,)), "org/repo", include_path=True), record)
        with self.assertRaises(ProjectNotFoundError):
            _select(RegistrySnapshot((record,)), "org/repo")
        for other in (replace(record, project_id=_SECOND, allocated_name="other"),
                      replace(record, project_id=_SECOND, allocated_name="org/repo",
                              metadata=replace(record.metadata, name="other"))):
            with self.assertRaises(AmbiguousProjectError):
                _select(RegistrySnapshot((record, other)), "org/repo", include_path=True)


class ProjectInspectionDispatchTests(RegistryFixture):
    """Exercise the public console with actual configuration and registry fixtures."""

    def setUp(self):
        """Provide an explicit minimal deployment and UUID-keyed project settings."""
        super().setUp()
        self.write_record(_FIRST, "name")
        root = Path(__file__).resolve().parents[2]
        deployment = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        deployment["deployment_id"] = "deployment"
        deployment["storage"]["root"] = str(self.root)
        deployment["storage"]["workspace_root"] = str(self.root.parent / (self.root.name + "-workspace"))
        self.config = self.root / "deployment.json"
        self.config.write_text(json.dumps(deployment), encoding="utf-8")
        self.settings = self.root / "config/projects" / (_FIRST + ".json")
        self.settings.parent.mkdir(parents=True)
        self.document = {"schema_version": 1, "deployment_id": "deployment", "project_id": _FIRST,
                         "overrides": {"workers": 2, "preferred_name": "synthetic-secret"}}
        self.write_settings(self.document)

    def write_settings(self, document):
        """Write one protected operator fixture document."""
        self.settings.write_text(json.dumps(document), encoding="utf-8")
        self.settings.chmod(0o600)

    def invoke(self, *args, environment=None):
        """Dispatch with controlled environment and capture console result."""
        from noctis_lorica.cli import main

        out, err = io.StringIO(), io.StringIO()
        with patch.dict("os.environ", environment or {}, clear=True), redirect_stdout(out), redirect_stderr(err):
            try:
                status = main(["projects", *args, "--config", str(self.config),
                               "--storage-id", _STORAGE, "--registry-id", _REGISTRY])
            except SystemExit as error:
                status = error.code
        return status, out.getvalue(), err.getvalue()

    def test_effective_settings_and_no_mutation(self):
        """Apply inheritance and override precedence without exposing opaque strings."""
        before = self.contents()
        status, out, err = self.invoke("config", "org/repo")
        self.assertEqual((status, err), (0, ""))
        result = json.loads(out)
        self.assertTrue(result["redacted"])
        self.assertTrue(result["project_selected"])
        self.assertTrue(result["preferred_name_requested"])
        self.assertEqual(result["execution"], {"workers": 2, "timeout_seconds": 600})
        self.assertNotIn("synthetic-secret", out)
        self.assertNotIn(str(self.root), out)
        self.assertNotIn(_FIRST, out)
        status, out, err = self.invoke("config", "name", "--workers", "4", environment={"NOCTIS_WORKERS": "3"})
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(json.loads(out)["execution"]["workers"], 4)
        self.assertEqual(self.contents(), before)

    def test_locate_and_missing_settings(self):
        """Report absent paths successfully, but reject missing settings on resolution."""
        self.settings.unlink()
        before = self.contents()
        status, out, err = self.invoke("locate", _FIRST, "--format", "json")
        self.assertEqual((status, err), (0, ""))
        self.assertFalse(json.loads(out)["paths"]["project_settings"]["present"])
        status, out, err = self.invoke("config", _FIRST)
        self.assertEqual((status, out), (3, ""))
        self.assertEqual(self.contents(), before)

    def test_invalid_settings_and_selection(self):
        """Fail closed on wrong UUID, duplicate JSON members and unknown selectors."""
        self.write_settings(dict(self.document, project_id=_SECOND))
        self.assertEqual(self.invoke("config", _FIRST)[:2], (3, ""))
        self.settings.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
        self.assertEqual(self.invoke("config", _FIRST)[:2], (3, ""))
        status, out, err = self.invoke("locate", "synthetic-secret")
        self.assertEqual((status, out), (1, ""))
        self.assertNotIn("synthetic-secret", err)


if __name__ == "__main__":
    unittest.main()
