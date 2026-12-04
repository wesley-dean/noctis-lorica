"""Verify local image provenance and YAML checksums using synthetic runtime evidence."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from noctis_lorica.adapters.megalinter_identity import (
    ImageIdentityError, parse_image_observation, resolve_scanner_identity, verify_scanner_identity,
)
from noctis_lorica.configuration_resolution import resolve_configuration

DIGEST = "sha256:" + "a" * 64
LOCAL = "sha256:" + "b" * 64
IMAGE = "example/scanner"
TAG = IMAGE + ":reviewed-tag"
PIN = IMAGE + "@" + DIGEST


def observation(*, image_id=LOCAL, tags=None, digests=None, version="1.2.3"):
    """Construct fictional projected runtime evidence without invoking Docker."""
    return json.dumps({"Id": image_id, "RepoTags": [TAG] if tags is None else tags,
                       "RepoDigests": [PIN] if digests is None else digests,
                       "Version": version}).encode()


class ScannerIdentityTests(unittest.TestCase):
    """Exercise image association, explicit pin verification and exact YAML bytes."""

    def setUp(self):
        """Prepare trusted synthetic configuration and local file bytes."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.yaml = root / "central.yml"
        self.yaml.write_bytes(b"fixture: true\r\n")
        self.yaml.chmod(0o600)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        self.deployment = json.loads(fixture.read_bytes())
        self.deployment["enabled"] = True
        self.deployment["storage"].update(root=str(root / "storage"), workspace_root=str(root / "work"))
        self.deployment["instances"][3]["configuration"] = {
            "image": IMAGE, "tag": "reviewed-tag", "config_path": str(self.yaml)}
        self.inspect = Mock(return_value=observation())

    def effective(self):
        """Return current resolved synthetic policy."""
        return resolve_configuration(self.deployment)

    def resolve(self):
        """Resolve the explicitly selected reference scanner."""
        return resolve_scanner_identity(self.effective(), instance_id="scanner-one",
                                       plugin_id="example-scanner", inspect=self.inspect)

    def test_tag_resolution_and_original_pin(self):
        """Require independent pin lookup and preserve distinct image identifiers."""
        identity = self.resolve()
        self.assertEqual([call.args[0] for call in self.inspect.call_args_list], [TAG, PIN])
        self.assertEqual(identity.repository_digest, DIGEST)
        self.assertEqual(identity.local_image_id, LOCAL)
        self.assertEqual(identity.pinned_reference, PIN)
        self.assertEqual(identity.manifest_image_digest, "a" * 64)
        self.assertEqual(identity.declared_version, "1.2.3")
        self.assertEqual(identity.configuration_sha256, hashlib.sha256(b"fixture: true\r\n").hexdigest())
        self.inspect.reset_mock()
        verify_scanner_identity(identity, self.effective(), inspect=self.inspect)
        self.inspect.assert_called_once_with(PIN)
        self.assertNotIn(LOCAL, repr(identity))

    def test_digest_selection_and_unknown_version(self):
        """Respect an exact digest selector and explicit unavailable version."""
        config = self.deployment["instances"][3]["configuration"]
        del config["tag"]
        config["digest"] = DIGEST
        self.inspect.return_value = observation(version=None)
        identity = self.resolve()
        self.assertIsNone(identity.declared_version)
        self.assertEqual([call.args[0] for call in self.inspect.call_args_list], [PIN, PIN])
        config["digest"] = "sha256:" + "c" * 64
        with self.assertRaises(ImageIdentityError):
            self.resolve()

    def test_missing_ambiguous_or_changed_image(self):
        """Reject tag-only evidence and mismatched digest or local identity."""
        for data in (observation(tags=[]), observation(digests=[]),
                     observation(digests=[PIN, IMAGE + "@sha256:" + "c" * 64]),
                     observation(digests=["other/scanner@" + DIGEST]), b"{}"):
            self.inspect.return_value = data
            with self.subTest(data=data), self.assertRaises(ImageIdentityError):
                self.resolve()
        self.inspect.side_effect = [observation(), observation(image_id="sha256:" + "c" * 64)]
        with self.assertRaises(ImageIdentityError):
            self.resolve()
        self.inspect.side_effect = OSError("private runtime detail")
        with self.assertRaisesRegex(ImageIdentityError, "^scanner identity unavailable or inconsistent$"):
            self.resolve()

    def test_yaml_changes_and_size_limit(self):
        """Reject changes, unavailable bytes and unsafe central policy."""
        identity = self.resolve()
        self.yaml.write_bytes(b"fixture: false\n")
        with self.assertRaises(ImageIdentityError):
            verify_scanner_identity(identity, self.effective(), inspect=self.inspect)
        self.yaml.write_bytes(b"fixture: true\r\n")
        self.yaml.chmod(0o666)
        with self.assertRaises(ImageIdentityError):
            self.resolve()
        self.yaml.chmod(0o600)
        with self.yaml.open("wb") as stream:
            stream.truncate(16 * 1024 * 1024 + 1)
        with self.assertRaises(ImageIdentityError):
            self.resolve()

    def test_projected_response_rejects_untrusted_metadata(self):
        """Reject duplicate fields, secret-shaped metadata and malformed identity."""
        for data in (b'{"Id":1,"Id":2}', observation(image_id="sha256:" + "0" * 64),
                     observation(version="https://user:secret@example.invalid"),
                     observation(digests=[PIN, PIN])):
            with self.subTest(data=data), self.assertRaises(ImageIdentityError):
                parse_image_observation(data)
