"""Exercise the inert plugin manifest boundary with synthetic JSON documents."""

import json
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from noctis_lorica.plugin_manifest import (
    MAX_MANIFEST_BYTES, ManifestCompatibilityError, ManifestValidationError,
    parse_manifest,
)


def _fixture(**overrides: object) -> bytes:
    """Encode a fresh, valid manifest with explicitly overridden fields.

    :param overrides: Synthetic replacements or additional JSON members.
    :returns: UTF-8 JSON bytes independent of the filesystem or environment.
    """
    document = {
        "schema_version": 1, "id": "example-forge", "name": "Example Forge",
        "version": "1.0.0+test", "type": "forge", "contract_version": 1,
        "entrypoint": "bin/example-forge", "capabilities": ["discover", "checkout"],
        "requirements": {"executables": ["git", "python3.11"]},
    }
    document.update(overrides)
    return json.dumps(document).encode("utf-8")


class ManifestTests(unittest.TestCase):
    """Protect manifest data validation independently of plugin execution."""

    def test_unknown_implementations_and_kinds(self) -> None:
        """Accept unknown IDs and capability tokens for every supported kind."""
        for kind in ("forge", "scanner", "consumer"):
            with self.subTest(kind=kind):
                manifest = parse_manifest(_fixture(type=kind, id="unknown.plugin"))
                self.assertEqual(manifest.kind, kind)
                self.assertEqual(manifest.plugin_id, "unknown.plugin")
                self.assertEqual(manifest.name, "Example Forge")
                self.assertEqual(manifest.version, "1.0.0+test")
                self.assertEqual(manifest.schema_version, 1)
                self.assertEqual(manifest.contract_version, 1)
                self.assertEqual(manifest.entrypoint, "bin/example-forge")
                self.assertEqual(manifest.capabilities, ("discover", "checkout"))
                self.assertEqual(manifest.required_executables, ("git", "python3.11"))

    def test_immutable_and_no_dependency_lookup(self) -> None:
        """Accept inert names without resolving executables; freeze the result."""
        manifest = parse_manifest(_fixture(
            entrypoint="missing/not-installed", requirements={"executables": []},
        ))
        self.assertEqual(manifest.required_executables, ())
        with self.assertRaises(FrozenInstanceError):
            setattr(manifest, "entrypoint", "replacement")

    def test_required_and_unknown_fields(self) -> None:
        """Reject every missing required member and unknown member at any level."""
        fixture = json.loads(_fixture())
        for field in fixture:
            with self.subTest(field=field):
                incomplete = dict(fixture)
                del incomplete[field]
                with self.assertRaises(ManifestValidationError):
                    parse_manifest(json.dumps(incomplete).encode())
        for document in (_fixture(extra=True), _fixture(requirements={}),
                         _fixture(requirements={"executables": [], "extra": 1})):
            with self.assertRaises(ManifestValidationError):
                parse_manifest(document)

    def test_versions(self) -> None:
        """Distinguish unsupported versions from invalid types and values."""
        for field in ("schema_version", "contract_version"):
            for version in (2, 999):
                with self.subTest(field=field, version=version):
                    with self.assertRaises(ManifestCompatibilityError):
                        parse_manifest(_fixture(**{field: version}))
            for version in (True, False, 1.0, "1", None, 0, -1):
                with self.subTest(field=field, version=version):
                    with self.assertRaises(ManifestValidationError) as result:
                        parse_manifest(_fixture(**{field: version}))
                    self.assertNotIsInstance(result.exception, ManifestCompatibilityError)

    def test_bad_scalar_values(self) -> None:
        """Reject invalid field types, unsafe characters, and overlong strings."""
        for field, values in {
            "id": ("", "UPPER", "a..b", "-name", "a/b", "x\n", "x" * 129, 7),
            "name": ("", " name", "name ", "a\n", "a\x1b", "\u202e", None),
            "version": ("", "1 2", "../a", "x" * 129, 1),
            "type": ("storage", "Forge", {}, [], 1),
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ManifestValidationError):
                        parse_manifest(_fixture(**{field: value}))

    def test_unsafe_lexical_paths(self) -> None:
        """Reject paths that could escape or be silently normalized later."""
        for path in ("", "/bin/tool", "../tool", "bin/../tool", "./tool",
                     "bin/./tool", "bin//tool", "bin/tool/", "C:/tool",
                     "bin\\tool", "bin/tool\x00", "bin/tool\n", "x" * 1025):
            with self.subTest(path=path):
                with self.assertRaises(ManifestValidationError):
                    parse_manifest(_fixture(entrypoint=path))

    def test_invalid_declaration_arrays(self) -> None:
        """Reject duplicates, invalid element types, and invalid array sizes."""
        for entries in ([], "discover", [True], ["a", "a"], ["a b"],
                        ["a\n"], [f"a{i}" for i in range(129)]):
            with self.subTest(entries=entries):
                with self.assertRaises(ManifestValidationError):
                    parse_manifest(_fixture(capabilities=entries))
        for entries in ("git", [None], ["git", "git"], ["/bin/git"],
                        ["-git"], ["git\n"], [f"a{i}" for i in range(129)]):
            with self.subTest(entries=entries):
                with self.assertRaises(ManifestValidationError):
                    parse_manifest(_fixture(requirements={"executables": entries}))
        for requirements in (None, [], "git"):
            with self.assertRaises(ManifestValidationError):
                parse_manifest(_fixture(requirements=requirements))

    def test_strict_json_and_bounded_input(self) -> None:
        """Reject ambiguous, malformed, non-UTF-8 and oversized documents."""
        raw = _fixture()
        for document in (b"", b"[]", b"null", b"{", b"\xff", b"\xef\xbb\xbf" + raw,
                         raw.decode().encode("utf-16"), raw + b"{}",
                         raw.replace(b'"id":', b'"id":"other", "id":', 1),
                         raw.replace(b'"executables":', b'"executables":[], "executables":'),
                         raw.replace(b'"schema_version": 1', b'"schema_version": NaN'),
                         b"[" * 10000 + b"]" * 10000):
            with self.subTest(document=document[:80]):
                with self.assertRaises(ManifestValidationError):
                    parse_manifest(document)
        padded = raw.ljust(MAX_MANIFEST_BYTES, b" ")
        self.assertEqual(parse_manifest(padded), parse_manifest(raw))
        with self.assertRaises(ManifestValidationError):
            parse_manifest(padded + b" ")

    def test_diagnostics_do_not_echo_input(self) -> None:
        """Keep malformed input values out of application error messages."""
        for document in (_fixture(id="synthetic secret"), b'{"synthetic secret":',
                         _fixture(extra="synthetic secret")):
            with self.assertRaises(ManifestValidationError) as result:
                parse_manifest(document)
            self.assertNotIn("synthetic secret", str(result.exception))

    def test_published_example(self) -> None:
        """Validate the actual documented example instead of a duplicate copy."""
        root = Path(__file__).resolve().parents[2]
        example = root / "doc" / "plugin-manifest-v1.example.json"
        manifest = parse_manifest(example.read_bytes())
        self.assertEqual(manifest.plugin_id, "example-forge")
        self.assertEqual(manifest.kind, "forge")
