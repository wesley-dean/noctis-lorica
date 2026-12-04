"""Exercise bounded disclosure rejection with exclusively synthetic values."""

import unittest

from noctis_lorica.disclosure_guard import CredentialDisclosureError, guard_nonsecret_json

SECRET = "synthetic-credential-value"


class DisclosureGuardTests(unittest.TestCase):
    """Verify explicit known-value and conventional HTTP credential checks."""

    def test_known_values_and_member_names(self) -> None:
        """Reject literal occurrences including decoded JSON member names."""
        for value in ({"native_id": "prefix-" + SECRET}, {SECRET: 1}, ["prefix" + SECRET]):
            with self.subTest(shape=type(value)), self.assertRaises(CredentialDisclosureError) as caught:
                guard_nonsecret_json(value, known_credentials=(SECRET,))
            self.assertNotIn(SECRET, str(caught.exception))

    def test_conventional_http_metadata(self) -> None:
        """Reject credential header fields, userinfo and named URL credentials."""
        for value in ({"Authorization": "Bearer " + SECRET}, {"X-API-Key": SECRET},
                      "Authorization: Bearer " + SECRET,
                      "prefix https://user:synthetic@host.invalid/path",
                      "https://host.invalid/path?access%5Ftoken=synthetic",
                      "https://host.invalid/path#api-key=synthetic",
                      "https://host.invalid/path?x-amz-signature=synthetic",
                      "https://host.invalid/" + SECRET.replace("-", "%2D")):
            with self.subTest(shape=type(value)), self.assertRaises(CredentialDisclosureError) as caught:
                guard_nonsecret_json(value, known_credentials=(SECRET,))
            self.assertNotIn("synthetic", str(caught.exception))

    def test_nonsecret_metadata_is_preserved(self) -> None:
        """Allow validated references, ordinary HTTPS metadata and numeric fields."""
        value = {"credential_id": "reference-one", "url": "https://host.invalid/path?page=1",
                 "items": [None, True, 5, "plain metadata"]}
        guard_nonsecret_json(value, known_credentials=(SECRET,))
        self.assertEqual(value["credential_id"], "reference-one")

    def test_bad_inputs_and_cycles(self) -> None:
        """Reject non-JSON types, invalid explicit credentials and excessive nesting."""
        cycle = []
        cycle.append(cycle)
        for value in (cycle, object(), {1: "value"}):
            with self.assertRaises(CredentialDisclosureError):
                guard_nonsecret_json(value)
        for known in (("",), [SECRET], (None,), (SECRET,) * 65):
            with self.assertRaises(CredentialDisclosureError):
                guard_nonsecret_json({}, known_credentials=known)
