"""Verify checkout composition using the existing real registry fixture."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.checkout import CheckoutError, checkout_workspace
from noctis_lorica.checkout_selection import CheckoutAccess
from noctis_lorica.credentials import CredentialGrant, OperationContext, build_child_environment
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.registry_mutation import LifecycleCommand
from test_project_eligibility import ProjectEligibilityTests


class CheckoutTests(unittest.TestCase):
    """Exercise guarded invocation, independent verification and cleanup."""

    def setUp(self) -> None:
        """Use the real initialized registry and synthetic trusted plugin boundary."""
        fixture = ProjectEligibilityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.work = fixture.work("checkout", "forge-one")
        self.context = OperationContext(
            "deployment", "forge-one", "forge", "checkout", self.work.request_id,
            forge_instance_id="forge", account_id="personal", namespace="org", native_id="42",
        )
        self.access = CheckoutAccess(self.context, "reference")
        observed = fixture.observation
        self.source = ConsolidatedSource(
            observed.source, observed.metadata, observed.clone_url, observed.default_branch,
            "resolved", "sha1", "a" * 40, observed.fork, observed.private, (fixture.context,),
        )
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.scratch, self.control = root / "scratch", root / "control"
        self.scratch.mkdir(mode=0o700)
        self.control.mkdir(mode=0o700)
        self.registry = Mock()
        selected = self.registry.select.return_value
        selected.binding.plugin_id = selected.registration.manifest.plugin_id = "synthetic"
        selected.registration.manifest.contract_version = 1
        self.identity = Mock()
        self.provider = Mock()
        self.authorize = Mock(return_value=CredentialGrant(self.context, "reference"))

    def checkout(self):
        """Compose the real eligibility guard with trusted synthetic collaborators."""
        return checkout_workspace(
            self.fixture.writer, self.work, self.source, self.access,
            current_configuration=lambda record: ForgeConfiguration(self.fixture.settings),
            current_observation=lambda record: (self.fixture.context, self.fixture.observation),
            authorize=self.authorize, registry=self.registry, run_identity=self.identity,
            provider=self.provider, scratch_root=self.scratch, working_directory=self.control,
            nonsecret={"PATH": os.defpath},
        )

    def test_verified_workspace_and_cleanup(self) -> None:
        """Yield only after exact verification; remove attempt even on caller error."""
        with patch("noctis_lorica.checkout.invoke_plugin", return_value={"outcome": "success"}) as invoke, \
                patch("noctis_lorica.checkout.GitWorkspace") as git:
            with self.assertRaisesRegex(RuntimeError, "caller failure"):
                with self.checkout() as source:
                    self.assertTrue(source.is_dir())
                    invoke.assert_called_once()
                    request = invoke.call_args.args[2]
                    self.assertEqual(request["parameters"]["revision"], {"algorithm": "sha1", "oid": "a" * 40})
                    self.assertEqual(request["parameters"]["workspace"], str(source))
                    self.assertEqual(invoke.call_args.kwargs["grant"], CredentialGrant(self.context, "reference"))
                    git.return_value.verify.assert_called_once_with(request["parameters"]["revision"])
                    git.return_value.discard_metadata.assert_called_once()
                    scanner = OperationContext("deployment", "scanner", "scanner", "scan", "scan-1",
                                               project_id=self.work.project_id,
                                               generation_id="aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa")
                    self.assertNotIn("NOCTIS_CREDENTIAL", build_child_environment(scanner, nonsecret={}))
                    raise RuntimeError("caller failure")
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_inactive_and_revoked_reference(self) -> None:
        """Current registry lifecycle and exact configured reference gate invocation."""
        with patch("noctis_lorica.checkout.invoke_plugin") as invoke:
            self.fixture.settings["instances"][0]["accounts"][0]["credential_id"] = "rotated"
            with self.assertRaises(CheckoutError), self.checkout():
                self.fail("revoked selection yielded a workspace")
            self.fixture.settings["instances"][0]["accounts"][0]["credential_id"] = "reference"
            with self.fixture.writer.transaction() as transaction:
                transaction.transition(
                    self.fixture.original, LifecycleCommand("deployment", self.work.project_id,
                                                            "archive", "actor", "fixture"),
                    authorize=lambda *args: True,
                )
            with self.assertRaises(CheckoutError), self.checkout():
                self.fail("inactive project yielded a workspace")
            invoke.assert_not_called()
        self.assertEqual(list(self.scratch.iterdir()), [])

    def test_plugin_failure_and_verification_failure(self) -> None:
        """Never expose unsuccessful or unverified checkout; discard attempt."""
        with patch("noctis_lorica.checkout.invoke_plugin", return_value={"outcome": "failure"}):
            with self.assertRaises(CheckoutError), self.checkout():
                self.fail("failed checkout yielded a workspace")
        with patch("noctis_lorica.checkout.invoke_plugin", return_value={"outcome": "success"}), \
                patch("noctis_lorica.checkout.GitWorkspace") as git:
            git.return_value.verify.side_effect = CheckoutError("revision mismatch")
            with self.assertRaises(CheckoutError), self.checkout():
                self.fail("unverified checkout yielded a workspace")
        self.assertEqual(list(self.scratch.iterdir()), [])
