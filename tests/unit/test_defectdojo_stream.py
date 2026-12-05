"""Verify exact analyzer stream identity and deterministic title candidates."""

import unittest
from dataclasses import replace

from noctis_lorica.adapters.defectdojo_stream import (
    StreamIdentityError, StreamKey, megalinter_test_title, validate_megalinter_titles,
)
from noctis_lorica.coordination import LockKey
from noctis_lorica.project_registry import ConsumerBinding

_PROJECT = "11111111-1111-4111-8111-111111111111"
_OTHER = "22222222-2222-4222-8222-222222222222"


class StreamIdentityTests(unittest.TestCase):
    """Keep display normalization separate from exact native identity."""

    def setUp(self):
        """Declare one independently selected fictional MegaLinter stream."""
        self.semgrep = StreamKey("dojo", _PROJECT, "scanner", "REPOSITORY_SEMGREP")

    def test_exact_identity_and_existing_contracts(self):
        """Use the same slot and lock scope as the existing application."""
        key = self.semgrep
        binding = ConsumerBinding("dojo", "stream", "42", "scanner", "REPOSITORY_SEMGREP")
        self.assertEqual(key.slot, binding.slot)
        self.assertEqual(key.lock_key, LockKey("destination-stream",
                        ("dojo", _PROJECT, "scanner", "REPOSITORY_SEMGREP")))
        self.assertEqual(key, replace(key))
        self.assertEqual(hash(key), hash(replace(key)))
        self.assertNotEqual(key, replace(key, analyzer_id="repository_semgrep"))
        self.assertNotEqual(key, replace(key, scanner_instance_id="other-scanner"))

    def test_observed_and_historical_naming_examples(self):
        """Preserve the original native IDs including the distinct SBOM identity."""
        for native, title in (
                ("REPOSITORY_SEMGREP", "megalinter-semgrep"),
                ("REPOSITORY_TRIVY", "megalinter-trivy"),
                ("REPOSITORY_TRIVY_SBOM", "megalinter-trivy-sbom"),
                ("REPOSITORY_CHECKOV", "megalinter-checkov"),
                ("REPOSITORY_DEVSKIM", "megalinter-devskim"),
                ("REPOSITORY_DUSTILOCK", "megalinter-dustilock"),
                ("REPOSITORY_GITLEAKS", "megalinter-gitleaks"),
                ("REPOSITORY_GRYPE", "megalinter-grype"),
                ("REPOSITORY_KICS", "megalinter-kics"),
                ("REPOSITORY_KINGFISHER", "megalinter-kingfisher"),
                ("REPOSITORY_SECRETLINT", "megalinter-secretlint"),
                ("REPOSITORY_SYFT", "megalinter-syft")):
            with self.subTest(native=native):
                key = replace(self.semgrep, analyzer_id=native)
                self.assertEqual(megalinter_test_title(key), title)
                self.assertEqual(key.analyzer_id, native)
        trivy = replace(self.semgrep, analyzer_id="REPOSITORY_TRIVY")
        sbom = replace(trivy, analyzer_id="REPOSITORY_TRIVY_SBOM")
        self.assertNotEqual(trivy, sbom)
        self.assertEqual(validate_megalinter_titles((trivy, sbom)),
                         ((trivy, "megalinter-trivy"), (sbom, "megalinter-trivy-sbom")))

    def test_distinct_stream_collisions(self):
        """Reject scanner-instance, category, case and punctuation collisions."""
        trivy = replace(self.semgrep, analyzer_id="REPOSITORY_TRIVY_SBOM")
        for first, second in (
                (self.semgrep, replace(self.semgrep, scanner_instance_id="other-scanner")),
                (self.semgrep, replace(self.semgrep, analyzer_id="PYTHON_SEMGREP")),
                (self.semgrep, replace(self.semgrep, analyzer_id="REPOSITORY_semgrep")),
                (trivy, replace(trivy, analyzer_id="REPOSITORY_TRIVY-SBOM"))):
            with self.subTest(first=first, second=second):
                self.assertNotEqual(first, second)
                self.assertEqual(megalinter_test_title(first), megalinter_test_title(second))
                with self.assertRaises(StreamIdentityError):
                    validate_megalinter_titles((first, second))

    def test_repeat_and_independent_contexts(self):
        """Collapse repeated exact keys only, not distinct native associations."""
        other_project = replace(self.semgrep, project_id=_OTHER)
        other_consumer = replace(self.semgrep, consumer_instance_id="other-dojo")
        title = "megalinter-semgrep"
        self.assertEqual(validate_megalinter_titles(
            (self.semgrep, other_project, self.semgrep, other_consumer, other_project)),
            ((self.semgrep, title), (other_project, title), (other_consumer, title)))
        self.assertEqual(validate_megalinter_titles(()), ())

    def test_invalid_inputs_and_unsupported_titles(self):
        """Reject invalid identities and labels without lossy truncation or fallback."""
        for changes in ({"consumer_instance_id": "UPPER"}, {"project_id": "invalid"},
                        {"scanner_instance_id": "scanner/other"}, {"analyzer_id": " bad"},
                        {"analyzer_id": "bad\nid"}, {"analyzer_id": True}):
            with self.subTest(changes=changes), self.assertRaises(StreamIdentityError):
                replace(self.semgrep, **changes)
        for native in ("REPOSITORY_", "REPOSITORY_!!!", "REPOSITORY_" + "x" * 128):
            with self.subTest(native=native), self.assertRaises(StreamIdentityError):
                megalinter_test_title(replace(self.semgrep, analyzer_id=native))
        with self.assertRaises(StreamIdentityError):
            validate_megalinter_titles([self.semgrep])
        with self.assertRaises(StreamIdentityError):
            validate_megalinter_titles((self.semgrep, "REPOSITORY_SEMGREP"))
