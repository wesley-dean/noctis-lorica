"""Exercise explicit configuration loading using only temporary operator files."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.deployment_configuration import DeploymentConfiguration
from noctis_lorica.deployment_loader import (
    MAX_CONFIGURATION_BYTES, MAX_CONFIGURATION_DEPTH, MAX_INTEGER_DIGITS,
    DeploymentLoadError, JsonDeploymentLoader,
)
from noctis_lorica.deployment_schema import DeploymentCompatibilityError, DeploymentSchemaError


class DeploymentLoaderTests(unittest.TestCase):
    """Verify the read-only filesystem and strict decoding contract."""

    def setUp(self) -> None:
        """Create an isolated configuration location and load the published fixture."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.location = self.base / "deployment.json"
        root = Path(__file__).resolve().parents[2]
        self.settings = json.loads((root / "doc/deployment-v1.minimal.json").read_bytes())
        self.loader = JsonDeploymentLoader()

    def write_settings(self) -> bytes:
        """Write the synthetic settings as JSON for one loader invocation.

        :returns: Exact written bytes, for read-only assertions.
        """
        document = json.dumps(self.settings).encode("utf-8")
        self.location.write_bytes(document)
        return document

    def test_valid_read_only_and_fresh_result(self) -> None:
        """Return a typed record without editing files or sharing mutable settings."""
        original = self.write_settings()
        loaded = self.loader.load(self.location)
        self.assertIsInstance(loaded, DeploymentConfiguration)
        self.assertEqual(loaded.source, self.location)
        self.assertEqual(loaded.base_directory, self.base)
        self.assertEqual(loaded.settings, self.settings)
        loaded.settings["enabled"] = True
        self.assertEqual(self.loader.load(self.location).settings, self.settings)
        self.assertEqual(self.location.read_bytes(), original)
        self.assertEqual(list(self.base.iterdir()), [self.location])
        self.assertNotIn(str(self.base), repr(loaded))
        self.assertNotIn(self.settings["deployment_id"], repr(loaded))

    def test_relative_core_paths_and_symlink_base(self) -> None:
        """Resolve clean relative paths against the target file, not link or CWD."""
        self.settings["storage"]["root"] = "state"
        self.settings["storage"]["workspace_root"] = "work"
        self.settings["plugins"]["search_paths"] = ["plugins"]
        self.settings["plugins"]["excluded_roots"] = ["reports"]
        original = self.write_settings()
        aliases = self.base / "aliases"
        aliases.mkdir()
        link = aliases / "selected.json"
        link.symlink_to(self.location)
        result = self.loader.load(link)
        self.assertEqual(result.source, self.location)
        self.assertEqual(result.settings["storage"]["root"], str(self.base / "state"))
        self.assertEqual(result.settings["storage"]["workspace_root"], str(self.base / "work"))
        self.assertEqual(result.settings["plugins"]["search_paths"], [str(self.base / "plugins")])
        self.assertEqual(result.settings["plugins"]["excluded_roots"], [str(self.base / "reports")])
        self.assertEqual(self.location.read_bytes(), original)
        self.assertFalse((self.base / "state").exists())

    def test_invalid_relative_and_overlapping_paths(self) -> None:
        """Reject unsafe components and recheck overlap after anchoring."""
        for path in ("../outside", "a/./b", "a//b", "a/", "a\\b", " a", "a "):
            with self.subTest(path=path), self.assertRaises(DeploymentLoadError):
                self.settings["storage"]["root"] = path
                self.write_settings()
                self.loader.load(self.location)
        self.settings["storage"]["root"] = "state"
        self.settings["plugins"]["search_paths"] = [str(self.base / "state" / "plugins")]
        self.write_settings()
        with self.assertRaisesRegex(DeploymentSchemaError, "overlapping"):
            self.loader.load(self.location)

    def test_missing_nonregular_and_unreadable_files(self) -> None:
        """Fail safely on missing files, directories, FIFOs and read errors."""
        with self.assertRaisesRegex(DeploymentLoadError, "not found"):
            self.loader.load(self.location)
        with self.assertRaisesRegex(DeploymentLoadError, "regular file"):
            self.loader.load(self.base)
        os.mkfifo(self.location)
        with self.assertRaisesRegex(DeploymentLoadError, "regular file"):
            self.loader.load(self.location)
        self.location.unlink()
        self.write_settings()
        with patch("noctis_lorica.deployment_loader.os.open", side_effect=PermissionError("sentinel")):
            with self.assertRaisesRegex(DeploymentLoadError, "cannot read") as caught:
                self.loader.load(self.location)
        self.assertNotIn("sentinel", str(caught.exception))
        self.assertNotIn(str(self.base), str(caught.exception))

    def test_strict_json_and_safe_errors(self) -> None:
        """Reject malformed, ambiguous, nonfinite and invalid Unicode inputs."""
        invalid = (
            b'{"sentinel":', b'{"sentinel":1,"sentinel":2}',
            b'{"nested":{"sentinel":1,"sentinel":2}}', b'{} {}',
            b'\xff', b'\xef\xbb\xbf{}', b'{"sentinel":NaN}',
            b'{"sentinel":Infinity}', b'{"sentinel":-Infinity}',
            b'{"sentinel":1e999}', b'{"sentinel":"\\ud800"}',
            b'{"\\ud800":1}',
        )
        for index, document in enumerate(invalid):
            self.location.write_bytes(document)
            with self.subTest(index=index), self.assertRaises(DeploymentLoadError) as caught:
                self.loader.load(self.location)
            self.assertNotIn("sentinel", str(caught.exception))
            self.assertNotIn(str(self.base), str(caught.exception))

    def test_raw_bounds(self) -> None:
        """Enforce byte, container-depth and integer limits before schema checks."""
        original = self.write_settings()
        self.location.write_bytes(original + b" " * (MAX_CONFIGURATION_BYTES - len(original)))
        self.loader.load(self.location)
        for document, diagnostic in (
            (b" " * (MAX_CONFIGURATION_BYTES + 1), "byte limit"),
            (b"[" * (MAX_CONFIGURATION_DEPTH + 1) + b"0" + b"]" * (MAX_CONFIGURATION_DEPTH + 1), "nesting"),
            (b"1" * (MAX_INTEGER_DIGITS + 1), "integer exceeds limit"),
        ):
            self.location.write_bytes(document)
            with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(DeploymentLoadError, diagnostic):
                self.loader.load(self.location)

    def test_schema_and_collaborator_boundary(self) -> None:
        """Retain schema categories and require trusted nonempty plugin validation."""
        self.settings["schema_version"] = 2
        self.write_settings()
        with self.assertRaises(DeploymentCompatibilityError):
            self.loader.load(self.location)
        self.settings["schema_version"] = 1
        self.settings["instances"] = [{
            "id": "scanner-one", "plugin": "example-scanner", "kind": "scanner",
            "enabled": True, "required_capabilities": [],
            "configuration": {"config_path": "central.yml"},
        }]
        self.write_settings()
        with self.assertRaisesRegex(DeploymentSchemaError, "validation required"):
            self.loader.load(self.location)
        seen = []

        def validate(plugin: str, kind: str, settings: dict) -> None:
            """Observe the unchanged integration payload and mutate only its copy.

            :param plugin: Synthetic implementation ID.
            :param kind: Synthetic plugin kind.
            :param settings: Independent plugin settings copy.
            """
            seen.append((plugin, kind, dict(settings)))
            settings.clear()

        result = JsonDeploymentLoader(validate_plugin_settings=validate).load(self.location)
        self.assertEqual(seen, [("example-scanner", "scanner", {"config_path": "central.yml"})])
        self.assertEqual(result.settings["instances"][0]["configuration"], {"config_path": "central.yml"})
        del self.settings["storage"]
        self.write_settings()
        with self.assertRaises(DeploymentSchemaError):
            self.loader.load(self.location)
