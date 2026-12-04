"""Exercise the read-only configuration command with temporary local files."""

import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from noctis_lorica.configuration_cli import add_configuration_command, show_configuration
from noctis_lorica.errors import ConfigurationError

SECRET = "synthetic-secret-value"


class ConfigurationCommandTests(unittest.TestCase):
    """Exercise the command adapter independently of unrelated CLI commands."""

    def setUp(self) -> None:
        """Create a temporary configuration with empty integration payloads."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.location = Path(directory.name) / "deployment.json"
        root = Path(__file__).resolve().parents[2] / "doc"
        self.settings = json.loads((root / "deployment-v1.multi.json").read_bytes())
        self.settings["enabled"] = True
        for item in self.settings["instances"]:
            item["configuration"] = {}
        self.parser = argparse.ArgumentParser()
        add_configuration_command(self.parser.add_subparsers(dest="command"))

    def invoke(self, *args: str, environment=None) -> dict:
        """Write a synthetic configuration and invoke the read-only adapter.

        :param args: Explicit command overrides.
        :param environment: Injected environment mapping.
        :returns: Parsed complete redacted output.
        """
        original = json.dumps(self.settings)
        self.location.write_text(original, encoding="utf-8")
        parsed = self.parser.parse_args(["config", "show", "--config", str(self.location), *args])
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(show_configuration(parsed, environment={} if environment is None else environment), 0)
        self.assertEqual(self.location.read_text(encoding="utf-8"), original)
        self.assertEqual(list(self.location.parent.iterdir()), [self.location])
        self.assertNotIn(SECRET, output.getvalue())
        return json.loads(output.getvalue())

    def test_explicit_overrides_and_no_secret_output(self) -> None:
        """Honor absent arguments, numeric precedence and explicit list denial."""
        result = self.invoke(environment={"NOCTIS_WORKERS": "3", "NOCTIS_CREDENTIAL": SECRET})
        self.assertEqual(result["execution"]["workers"], 3)
        result = self.invoke("--workers", "5", "--allowed-consumers", "[]", "--enabled", "true",
                             environment={"NOCTIS_WORKERS": "3", "NOCTIS_ENABLED": "false",
                                          "NOCTIS_CREDENTIAL": SECRET})
        self.assertEqual(result["execution"]["workers"], 5)
        self.assertFalse(result["enabled"])
        self.assertEqual(result["policy"]["allowed_consumer_count"], 0)

    def test_fail_closed(self) -> None:
        """Reject invalid overrides and unknown integration settings before output."""
        with self.assertRaises(ConfigurationError) as caught:
            self.invoke("--allowed-consumers", SECRET)
        self.assertNotIn(SECRET, str(caught.exception))
        self.settings["instances"][3]["configuration"] = {"config_path": SECRET}
        with self.assertRaises(ConfigurationError) as caught:
            self.invoke()
        self.assertNotIn(SECRET, str(caught.exception))
