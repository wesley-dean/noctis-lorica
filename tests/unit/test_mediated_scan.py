"""Exercise one restricted attempt with real fixture authority and inert effects.

The independently controlled request read and operational controls are
synthetic collaborators. No privileged installation or real daemon
operation occurs in these tests.
"""

import os
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from noctis_lorica import mediated_scan as mediator
from noctis_lorica.adapters import megalinter_intelligence as offline
from noctis_lorica.errors import ApplicationError
from noctis_lorica.local_supervision import _document
from noctis_lorica.run_header import _canonical, _hash
import test_megalinter_supervised as supervised

CONTAINER, START, END = supervised.CONTAINER, supervised.START, supervised.END


@unittest.skipIf(not os.geteuid() or not os.getegid(), "non-root fixture identity required")
class RestrictedAttemptTests(unittest.TestCase):
    """Check actual fixed operation selection and conservative effect state."""

    def setUp(self):
        """Reuse the existing bounded request and independently issued fixtures."""
        fixture = supervised.SupervisedScannerTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.raw = _canonical(fixture.request)
        config = fixture.request["configuration"]
        self.path = Path("/run/noctis/selected-request.json")
        self.session = _canonical({"schema_version": 1, "session_id": str(uuid4()),
            "scope": config["offline_handoff"]["scope"], "authority_sha256": config["offline_handoff"]["authority_sha256"],
            "supervisor_id": "supervisor", "execution_identity": config["policy"]["execution_identity"],
            "socket_path": "/run/noctis/session.sock", "record_directory": str(fixture.supervision),
            "image_reference": config["policy"]["image"] + "@" + config["repository_digest"],
            "local_image_id": config["local_image_id"], "scanner_instance_id": fixture.request["instance_id"],
            "issued_at": START, "expires_at": END})
        self.read = patch.object(mediator, "_root_read", side_effect=lambda path: self.raw)
        self.read.start()
        self.addCleanup(self.read.stop)
        root = patch.object(mediator, "_root_identity", return_value=(1, 2))
        root.start()
        self.addCleanup(root.stop)
        self.attempt = self.load()
        self.calls = []
        self.volume = b"null"
        self.mounts = fixture.mounts
        self.control = Mock(return_value=True)
        self.daemon = Mock(side_effect=self.command)
        self.scan = mediator.RestrictedScan(self.attempt, daemon=self.daemon, control=self.control,
                                           deadline=time.monotonic() + 60, clock=lambda: fixture.now)

    def load(self):
        """Load the fixture request from independently selected exact bytes."""
        return mediator.load_mediated_attempt(self.session, self.path, _hash(self.raw), clock=lambda: self.fixture.now)

    def command(self, arguments, deadline):
        """Return inert daemon observations only for expected fixed operations."""
        self.calls.append(arguments)
        plan = self.attempt.plan
        if arguments[:2] == ("image", "inspect"):
            if arguments[3] == offline.IMAGE_VOLUMES_FORMAT:
                return self.volume
            return _canonical({"Id": plan.local_image_id, "RepoTags": [],
                               "RepoDigests": [plan.policy.image + "@" + plan.repository_digest],
                               "Version": plan.declared_version})
        if arguments[:2] == ("container", "create"):
            return CONTAINER.encode()
        if arguments[:2] == ("container", "inspect"):
            if arguments[3] == offline.CONTAINER_MOUNTS_FORMAT:
                return _canonical(self.mounts)
            return (plan.local_image_id + "\t" + plan.policy.execution_identity.docker_user).encode()
        if arguments[:2] in (("container", "start"), ("container", "rm")):
            return CONTAINER.encode()
        if arguments[:2] == ("container", "wait"):
            return b"1"
        self.fail("unexpected fixed command")

    def raw_request(self, operation, parameters):
        """Construct one exact correlated synthetic ADR-176 request."""
        selection = _document(self.session)
        return _canonical({"schema_version": 1, "session_id": selection["session_id"],
                           "selection_sha256": _hash(self.session), "request_id": str(uuid4()),
                           "operation": operation, "parameters": parameters})

    def run_command(self, operation, container=None):
        """Dispatch a bound typed command within the fixture deadline."""
        return self.scan.dispatch(self.raw_request(operation, {"attempt": _document(self.attempt.binding),
                                "container_id": container}), time.monotonic() + 30)

    def observe(self, claim, container=None, digest=None):
        """Request one exact child stage; no actual evidence is issued."""
        value = self.attempt.authority._query(claim, container, digest)
        return self.scan.dispatch(self.raw_request("observe", value), time.monotonic() + 30)

    def prepare(self):
        """Admit the fictional prepared attempt before creation."""
        self.run_command("image_identity")
        self.run_command("image_volumes")
        self.observe("offline_prepare")
        self.observe("offline_prepare")

    def created(self):
        """Establish the fictional actual full container identity."""
        self.prepare()
        self.assertEqual(self.run_command("create"), CONTAINER)

    def launch(self):
        """Verify actual projected metadata and exact launch observation."""
        self.created()
        self.run_command("inspect_identity", CONTAINER)
        self.run_command("inspect_mounts", CONTAINER)
        digest = _hash(_canonical(self.mounts))
        self.observe("offline_launch", CONTAINER, digest)
        self.observe("offline_launch", CONTAINER, digest)
        self.run_command("start", CONTAINER)

    def test_fixed_lifecycle(self):
        """Use fixed offline vector and exact ID through independent quiescence."""
        self.launch()
        create, = (item for item in self.calls if item[:2] == ("container", "create"))
        self.assertIn("--network=none", create)
        self.assertIn("--cap-drop=ALL", create)
        self.assertIn("--security-opt=no-new-privileges", create)
        self.assertIn("--user", create)
        self.assertIn(self.attempt.plan.policy.execution_identity.docker_user, create)
        self.assertEqual(create[-1], self.attempt.plan.local_image_id)
        self.assertEqual(self.run_command("wait", CONTAINER), 1)
        self.assertEqual(self.run_command("remove", CONTAINER), CONTAINER)
        self.assertEqual(self.scan.state, "removed")
        self.observe("offline_quiescent", CONTAINER, _hash(_canonical(self.mounts)))
        self.assertEqual(self.calls[-1], ("container", "rm", "--force", "--volumes", "--", CONTAINER))
        with self.assertRaises(ApplicationError):
            self.run_command("remove", CONTAINER)

    def test_wrong_request_digest_and_binding(self):
        """Reject substituted independently selected bytes and client binding."""
        with self.assertRaises(ApplicationError):
            mediator.load_mediated_attempt(self.session, self.path, "1" * 64, clock=lambda: self.fixture.now)
        bound = dict(_document(self.attempt.binding), request_sha256="1" * 64)
        with self.assertRaises(ApplicationError):
            self.scan.dispatch(self.raw_request("image_identity", {"attempt": bound, "container_id": None}),
                               time.monotonic() + 30)
        self.daemon.assert_not_called()

    def test_unsafe_selected_workspace(self):
        """Deny a selected request that overlaps protected storage or roles."""
        request = self.fixture.request
        request["parameters"]["output_root"] = request["parameters"]["source_workspace"]
        self.raw = _canonical(request)
        with self.assertRaises(ApplicationError):
            self.load()
        self.daemon.assert_not_called()

    def test_denied_stability_prevents_create(self):
        """Do not issue any mutation when actual stable sources are unavailable."""
        self.prepare()
        self.control.side_effect = lambda claim, *_: claim != "create"
        with self.assertRaises(ApplicationError):
            self.run_command("create")
        self.assertFalse(any(item[:2] == ("container", "create") for item in self.calls))

    def test_declared_volumes_prevent_create(self):
        """Reinspect volume metadata immediately before mutation."""
        self.prepare()
        self.volume = b'{"/unexpected":{}}'
        with self.assertRaises(ApplicationError):
            self.run_command("create")
        self.assertFalse(any(item[:2] == ("container", "create") for item in self.calls))

    def test_bad_mounts_and_exact_cleanup(self):
        """Reject changed mount roles and allow only exact identified cleanup."""
        self.created()
        self.mounts = self.mounts + [{"Type": "bind", "Source": "/unrelated", "Destination": "/extra",
                                      "RW": True, "Propagation": "rprivate"}]
        with self.assertRaises(ApplicationError):
            self.run_command("inspect_mounts", CONTAINER)
        with self.assertRaises(ApplicationError):
            self.run_command("remove", "a" * 64)
        self.assertEqual(self.scan.cleanup(time.monotonic() + 30), CONTAINER)
        self.assertFalse(any(item[:2] == ("container", "start") for item in self.calls))

    def test_reordered_start_is_refused(self):
        """Creation alone cannot authorize start."""
        self.created()
        with self.assertRaises(ApplicationError):
            self.run_command("start", CONTAINER)
        self.assertFalse(any(item[:2] == ("container", "start") for item in self.calls))
        self.scan.cleanup(time.monotonic() + 30)

    def test_replayed_request(self):
        """Refuse the same request identifier even for a read operation."""
        raw = self.raw_request("image_identity", {"attempt": None, "container_id": None})
        self.scan.dispatch(raw, time.monotonic() + 30)
        with self.assertRaises(ApplicationError):
            self.scan.dispatch(raw, time.monotonic() + 30)
        self.assertEqual(len(self.calls), 1)

    def test_uncertain_create_no_blind_cleanup(self):
        """A lost create response must not permit another create or guessed removal."""
        self.prepare()
        original = self.command

        def lost(arguments, deadline):
            """Simulate a lost response to one actual mutation."""
            if arguments[:2] == ("container", "create"):
                raise OSError("lost")
            return original(arguments, deadline)

        self.daemon.side_effect = lost
        with self.assertRaises(ApplicationError):
            self.run_command("create")
        self.assertEqual(self.scan.state, "unresolved")
        self.assertIsNone(self.scan.container_id)
        with self.assertRaises(ApplicationError):
            self.run_command("create")
        with self.assertRaises(ApplicationError):
            self.scan.cleanup(time.monotonic() + 30)

    def test_revocation_blocks_effect_but_allows_independent_cleanup(self):
        """Loss of ordinary authority cannot grant start or prevent exact safe stop."""
        self.created()
        self.raw += b"\n"
        with self.assertRaises(ApplicationError):
            self.run_command("inspect_identity", CONTAINER)
        self.assertEqual(self.scan.cleanup(time.monotonic() + 30), CONTAINER)

    def test_failed_cleanup_is_unresolved(self):
        """Never claim quiescence or repeat an uncertain removal."""
        self.created()
        self.daemon.side_effect = OSError("lost")
        with self.assertRaises(ApplicationError):
            self.scan.cleanup(time.monotonic() + 30)
        self.assertEqual(self.scan.state, "unresolved")
        with self.assertRaises(ApplicationError):
            self.scan.cleanup(time.monotonic() + 30)
