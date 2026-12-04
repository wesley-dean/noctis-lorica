"""Verify portable slug rules and first-free selection using offline fixtures."""

import unittest

from noctis_lorica.name_allocation import (
    MAX_AUTOMATIC_NAME_LENGTH, NameAllocationError, default_slug,
    select_automatic_name, select_explicit_name,
)


class NameAllocationTests(unittest.TestCase):
    """Exercise deterministic candidates, conflicts and fixed input boundaries."""

    def test_slug_normalization(self):
        """Normalize ASCII case and separators without Unicode transliteration."""
        for name, expected in (("Example", "example"), ("A__B..C+ D", "a-b-c-d"),
                               ("caf\u00e9-app", "caf-app"), ("\u00e9\u00f1", "project"),
                               ("\u6771\u4eac", "project"), ("!!!", "project"),
                               ("--x--", "x"), ("123", "123")):
            with self.subTest(name=name):
                self.assertEqual(default_slug(name), expected)

    def test_invalid_source_components(self):
        """Reject invalid source names rather than interpreting them as paths."""
        for name in (None, "", " ", " x", ".", "..", "a/b", "a\\b", "x\n", "a" * 256):
            with self.subTest(name=name), self.assertRaises(NameAllocationError):
                default_slug(name)

    def test_first_free_and_gaps(self):
        """Choose base first, then the lowest positive free suffix."""
        for occupied, expected in (((), "example"), (("example",), "example-1"),
                                   (("example-1", "example"), "example-2"),
                                   (("example-3", "example", "example-1"), "example-2"),
                                   (("example-1",), "example")):
            with self.subTest(occupied=occupied):
                self.assertEqual(select_automatic_name("Example", occupied=occupied), expected)
                self.assertEqual(select_automatic_name("Example", occupied=frozenset(occupied)), expected)

    def test_occupied_case_and_history(self):
        """Treat current, historical and destination names as equal reservations."""
        current, historical, remote = "EXAMPLE", "Example-1", "example-2"
        occupied = (current, historical, remote, "example-2")
        self.assertEqual(select_automatic_name("example", occupied=occupied), "example-3")
        self.assertEqual(select_automatic_name("a-b", occupied=("a_b",)), "a-b")
        self.assertEqual(select_automatic_name("example", occupied=("\u00e9xample",)), "example")
        self.assertEqual(select_automatic_name("!!!", occupied=("project",)), "project-1")

    def test_length_and_suffix_boundaries(self):
        """Preserve the length bound as suffixes grow and avoid doubled separators."""
        maximum = MAX_AUTOMATIC_NAME_LENGTH
        name = "a" * (maximum - 2) + "-xyz"
        base = default_slug(name)
        self.assertEqual(len(base), maximum)
        occupied = (base, *("a" * (maximum - 2) + f"-{n}" for n in range(1, 10)))
        self.assertEqual(select_automatic_name(name, occupied=occupied), "a" * (maximum - 3) + "-10")
        self.assertEqual(default_slug("a" * (maximum - 1) + "-z"), "a" * (maximum - 1))
        self.assertEqual(len(default_slug("z" * 255)), maximum)

    def test_explicit_preserves_spelling_and_never_suffixes(self):
        """Return exact unoccupied requests; conflicts fail even with free suffixes."""
        self.assertEqual(select_explicit_name("My Project", occupied=()), "My Project")
        self.assertEqual(select_explicit_name("a_b", occupied=("a-b",)), "a_b")
        for requested in ("Example", "EXAMPLE", "example"):
            with self.subTest(requested=requested), self.assertRaises(NameAllocationError):
                select_explicit_name(requested, occupied=("example",))
        for requested in (None, "", " x", "\x00", "x" * 1025):
            with self.subTest(requested=requested), self.assertRaises(NameAllocationError):
                select_explicit_name(requested, occupied=())

    def test_invalid_occupancy(self):
        """Do not mistake strings, mutable collections or malformed entries for an inventory."""
        for occupied in (None, "example", ["example"], (1,), frozenset({1})):
            with self.subTest(occupied=occupied), self.assertRaises(NameAllocationError):
                select_automatic_name("example", occupied=occupied)
            with self.assertRaises(NameAllocationError):
                select_explicit_name("example", occupied=occupied)


if __name__ == "__main__":
    unittest.main()
