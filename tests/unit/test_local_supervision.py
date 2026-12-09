"""Verify the ADR-175 client with synthetic local peers and records.

No Docker daemon, privileged server, credential, root account change,
or genuine independent authority is exercised by these fixtures.
"""

import os
import socket
import struct
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from noctis_lorica import local_supervision as local
from noctis_lorica.errors import ApplicationError
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_supervision import ProtectedScanSupervisor

SESSION = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
RUN = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
PROJECT = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
GENERATION = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
ATTEMPT = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
REQUEST = "ffffffff-ffff-4fff-8fff-ffffffffffff"
IMAGE = "sha256:" + "a" * 64
CONTAINER = "b" * 64
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def clock():
    """Return a fixed synthetic current UTC instant."""
    return NOW


def selection():
    """Return a complete fictional independently selected session."""
    return {"schema_version": 1, "session_id": SESSION,
            "scope": {"deployment_id": "deployment", "storage_id": SESSION,
                      "registry_id": REQUEST, "run_id": RUN, "phase": "scan",
                      "header_sha256": "c" * 64},
            "authority_sha256": "d" * 64, "supervisor_id": "supervisor",
            "execution_identity": {"uid": 1000, "gid": 1000},
            "socket_path": "/run/noctis/session.sock",
            "record_directory": "/run/noctis/records",
            "image_reference": local.REFERENCE_IMAGE + "@" + IMAGE,
            "local_image_id": IMAGE, "scanner_instance_id": "scanner",
            "issued_at": "2026-12-08T11:00:00Z", "expires_at": "2026-12-08T13:00:00Z"}


def generation():
    """Return the exact fictional selected generation mapping."""
    return {"deployment_id": "deployment", "run_id": RUN, "project_id": PROJECT,
            "scanner_instance_id": "scanner", "generation_id": GENERATION}


def attempt():
    """Return a complete fictional started scanner attempt binding."""
    return {"generation": generation(), "attempt_id": ATTEMPT,
            "workspace": "/home/executor/workspaces/attempt", "request_sha256": "e" * 64}


def query(*, child):
    """Construct the existing parent or executable stage query shape."""
    selected = selection()
    value = {"authority_sha256": selected["authority_sha256"], "scope": selected["scope"],
             "supervisor_id": selected["supervisor_id"], "generation": generation(),
             "attempt_id": ATTEMPT, "workspace": attempt()["workspace"],
             "execution_identity": selected["execution_identity"]}
    if child:
        value.update(claim="offline_launch", request_sha256="e" * 64,
                     intelligence_selection_sha256="f" * 64, container_id=CONTAINER,
                     mounts_sha256="a" * 64)
    else:
        value.update(claim="execution_identity", project_id=PROJECT, related_generation=None)
    return value


def request(operation, parameters):
    """Construct the exact unframed version-one synthetic request."""
    return _canonical({"schema_version": 1, "session_id": SESSION,
                       "selection_sha256": _hash(_canonical(selection())),
                       "request_id": REQUEST, "operation": operation, "parameters": parameters})


def response(raw, result, *, outcome="success"):
    """Return a correlated synthetic response, not independent evidence."""
    selected = local._document(raw)
    return _canonical({"schema_version": 1, "session_id": selected["session_id"],
                       "selection_sha256": selected["selection_sha256"],
                       "request_id": selected["request_id"], "request_sha256": _hash(raw),
                       "outcome": outcome, "result": result})


class LocalWireTests(unittest.TestCase):
    """Check closed session, operation and response representations."""

    def test_exact_parent_and_child_queries(self):
        """Retain both existing query versions without expanding members."""
        selected = _canonical(selection())
        for child in (False, True):
            value = query(child=child)
            raw = request("observe", value)
            self.assertEqual(local.parse_request(raw, selected, clock=clock)["parameters"], value)
            ack = response(raw, {"record_sha256": "f" * 64})
            self.assertEqual(local.parse_response(ack, raw, selected, clock=clock)["outcome"], "success")
            for key, invalid in (("supervisor_id", "another"), ("authority_sha256", "a" * 64),
                                 ("execution_identity", {"uid": 0, "gid": 0}), ("extra", True)):
                changed = dict(value, **{key: invalid})
                with self.assertRaises(ApplicationError):
                    local.parse_request(request("observe", changed), selected, clock=clock)

    def test_typed_operations_and_results(self):
        """Validate exact operation parameters and the corresponding result shape."""
        selected = _canonical(selection())
        rows = [
            ("image_identity", None, None, {"Id": IMAGE, "RepoTags": [],
                "RepoDigests": [selection()["image_reference"]], "Version": "v10.2.0"}),
            ("image_volumes", attempt(), None, None),
            ("create", attempt(), None, CONTAINER),
            ("inspect_identity", attempt(), CONTAINER, {"image_id": IMAGE, "user": "1000:1000"}),
            ("inspect_mounts", attempt(), CONTAINER, [{"Type": "bind", "Source": "/source",
                 "Destination": "/tmp/lint", "RW": False, "Propagation": "rprivate"}]),
            ("start", attempt(), CONTAINER, CONTAINER),
            ("wait", attempt(), CONTAINER, 1),
            ("remove", attempt(), CONTAINER, CONTAINER),
        ]
        for operation, bound, container, result in rows:
            with self.subTest(operation=operation):
                raw = request(operation, {"attempt": bound, "container_id": container})
                reply = response(raw, result)
                self.assertEqual(local.parse_response(reply, raw, selected, clock=clock)["result"], result)
                with self.assertRaises(ApplicationError):
                    local.parse_request(request(operation, {"attempt": bound, "container_id": container,
                                                           "arguments": ["--privileged"]}), selected, clock=clock)

    def test_denials_and_correlation(self):
        """Refuse arbitrary operations, missing bindings and substituted replies."""
        selected = _canonical(selection())
        for operation, params in (("exec", {"attempt": attempt(), "container_id": CONTAINER}),
                                  ("create", {"attempt": None, "container_id": None}),
                                  ("remove", {"attempt": attempt(), "container_id": "short"}),
                                  ("create", {"attempt": dict(attempt(), workspace="/../bad"), "container_id": None})):
            with self.assertRaises(ApplicationError):
                local.parse_request(request(operation, params), selected, clock=clock)
        raw = request("wait", {"attempt": attempt(), "container_id": CONTAINER})
        self.assertEqual(local.parse_response(response(raw, None, outcome="denied"), raw, selected,
                                              clock=clock)["outcome"], "denied")
        for result in (True, 256, -1, "0"):
            with self.assertRaises(ApplicationError):
                local.parse_response(response(raw, result), raw, selected, clock=clock)
        with self.assertRaises(ApplicationError):
            local.parse_response(response(raw, 0, outcome="denied"), raw, selected, clock=clock)
        wrong = local._document(response(raw, 0))
        wrong["request_sha256"] = "a" * 64
        with self.assertRaises(ApplicationError):
            local.parse_response(_canonical(wrong), raw, selected, clock=clock)

    def test_session_is_closed_and_current(self):
        """Reject unsafe selection and malformed or noncanonical JSON."""
        for key, value in (("schema_version", True), ("expires_at", "2026-12-08T11:30:00Z"),
                           ("execution_identity", {"uid": 0, "gid": 0}),
                           ("socket_path", "/run/../socket"), ("scope", {}),
                           ("image_reference", local.REFERENCE_IMAGE + ":latest")):
            with self.assertRaises(ApplicationError):
                local.parse_session(_canonical(dict(selection(), **{key: value})), clock=clock)
        with self.assertRaises(ApplicationError):
            local.parse_session(_canonical(selection()) + b"\n", clock=clock)
        with self.assertRaises(ApplicationError):
            local.parse_session(b'{"schema_version":1,"schema_version":1}', clock=clock)
        with self.assertRaises(ApplicationError):
            local.parse_session(b" " * (local.MAX_RECORD_BYTES + 1), clock=clock)


@unittest.skipUnless(hasattr(socket, "SO_PEERCRED"), "Linux peer credential contract required")
class LocalTransportTests(unittest.TestCase):
    """Exercise real Unix stream framing and peer credentials without root."""

    def setUp(self):
        """Bind one temporary local fixture socket."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.endpoint = Path(temporary.name) / "s"
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(self.listener.close)
        self.listener.bind(str(self.endpoint))
        self.listener.listen(1)
        self.listener.settimeout(2)

    def serve(self, reply, *, expect_request=True):
        """Run one bounded fake peer, collecting the actual received bytes."""
        observed = []
        errors = []

        def worker():
            """Receive exactly one request and return the selected fixture bytes."""
            try:
                peer, _ = self.listener.accept()
                with peer:
                    peer.settimeout(2)
                    received = bytearray()
                    while chunk := peer.recv(4096):
                        received.extend(chunk)
                    observed.append(bytes(received))
                    if expect_request:
                        peer.sendall(reply)
            except OSError as error:
                errors.append(error)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        return thread, observed, errors

    def test_real_framing_and_credentials(self):
        """Authenticate actual same-UID fixture peer and receive framed bytes."""
        thread, observed, errors = self.serve(struct.pack("!I", 2) + b"{}")
        self.assertEqual(local.exchange(self.endpoint, b"{}", time.monotonic() + 2,
                                        peer_uid=os.geteuid()), b"{}")
        thread.join(3)
        self.assertEqual(errors, [])
        self.assertEqual(observed, [struct.pack("!I", 2) + b"{}"])

    def test_wrong_peer_receives_no_request(self):
        """Reject a different expected UID before sending any bytes."""
        thread, observed, errors = self.serve(b"", expect_request=False)
        with self.assertRaises(ApplicationError):
            local.exchange(self.endpoint, b"{}", time.monotonic() + 2, peer_uid=os.geteuid() + 1)
        thread.join(3)
        self.assertEqual(errors, [])
        self.assertEqual(observed, [b""])

    def test_trailing_frame_rejected(self):
        """Reject extra bytes even when the first frame is complete."""
        self.serve(struct.pack("!I", 2) + b"{}x")
        with self.assertRaises(ApplicationError):
            local.exchange(self.endpoint, b"{}", time.monotonic() + 2, peer_uid=os.geteuid())

    def test_oversized_frame_rejected(self):
        """Reject a frame length before allocating its claimed contents."""
        self.serve(struct.pack("!I", local.MAX_FRAME_BYTES + 1))
        with self.assertRaises(ApplicationError):
            local.exchange(self.endpoint, b"{}", time.monotonic() + 2, peer_uid=os.geteuid())

    def test_truncated_frame_rejected(self):
        """Reject premature EOF instead of accepting partial JSON."""
        self.serve(struct.pack("!I", 3) + b"{}")
        with self.assertRaises(ApplicationError):
            local.exchange(self.endpoint, b"{}", time.monotonic() + 2, peer_uid=os.geteuid())

    def test_elapsed_deadline(self):
        """Reject an elapsed deadline without connecting."""
        with self.assertRaises(ApplicationError):
            local.exchange(self.endpoint, b"{}", time.monotonic() - 1, peer_uid=os.geteuid())


class LocalClientTests(unittest.TestCase):
    """Exercise exact record corroboration with fictional protected storage."""

    def setUp(self):
        """Inject only root-owned filesystem and root-peer collaborators."""
        self.path = Path("/run/noctis/selection.json")
        self.raw = _canonical(selection())
        self.pin = _hash(self.raw)
        self.files = {self.path: self.raw}
        for target, options in (
                ("_root_read", {"side_effect": lambda path: self.files[Path(path)]}),
                ("_root_identity", {"return_value": (1, 2)}),
                ("os.geteuid", {"return_value": 1000}), ("os.getegid", {"return_value": 1000})):
            patcher = patch("noctis_lorica.local_supervision." + target, **options)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = local.LocalSessionClient(self.path, self.pin, clock=clock)

    def publish(self, value, *, child):
        """Prepare a fictional external record at its exact digest-keyed path."""
        proof = {"schema_version": 2 if child else 1, "query": value,
                 "record_id": "external-record", "observed_at": "2026-12-08T11:59:00Z",
                 "expires_at": "2026-12-08T12:04:00Z", "established": True}
        path = self.client.directory / (_hash(_canonical(value)) + ".json")
        self.files[path] = _canonical(proof)
        return proof, path

    def test_current_parent_and_child_record(self):
        """Require an exact separately retained record, not a returned assertion."""
        for child in (False, True):
            value = query(child=child)
            proof, path = self.publish(value, child=child)
            with patch.object(local, "exchange", side_effect=lambda _, raw, __:
                              response(raw, {"record_sha256": _hash(self.files[path])})) as peer:
                self.assertEqual(self.client(value), proof)
                self.assertEqual(peer.call_count, 1)
                self.assertEqual(self.client.corroborate(value, proof, current=True), proof)
                self.assertEqual(peer.call_count, 1)

    def test_ack_cannot_replace_missing_or_changed_record(self):
        """A successful wire exchange does not establish publication."""
        value = query(child=True)
        proof, path = self.publish(value, child=True)
        digest = _hash(self.files[path])
        with patch.object(local, "exchange", side_effect=lambda _, raw, __:
                          response(raw, {"record_sha256": digest})):
            self.files[path] = _canonical(dict(proof, record_id="another"))
            with self.assertRaises(ApplicationError):
                self.client(value)
            del self.files[path]
            with self.assertRaises(ApplicationError):
                self.client(value)

    def test_denial_no_fallback(self):
        """Even an existing affirmative record cannot override wire denial."""
        value = query(child=False)
        self.publish(value, child=False)
        with patch.object(local, "exchange", side_effect=lambda _, raw, __:
                          response(raw, None, outcome="denied")) as peer:
            with self.assertRaises(ApplicationError):
                self.client(value)
            self.assertEqual(peer.call_count, 1)

    def test_expiry_and_changed_session(self):
        """Reject stale current records and changed independent session bytes."""
        value = query(child=True)
        proof, path = self.publish(value, child=True)
        proof["expires_at"] = "2026-12-08T11:59:30Z"
        self.files[path] = _canonical(proof)
        with self.assertRaises(ApplicationError):
            self.client.corroborate(value, proof, current=True)
        # Existing ADR-174 verifier applies historical stage interval checks.
        self.assertEqual(self.client.corroborate(value, proof, current=False), proof)
        self.files[self.path] = _canonical(dict(selection(), supervisor_id="changed"))
        with patch.object(local, "exchange") as peer:
            with self.assertRaises(ApplicationError):
                self.client(value)
            peer.assert_not_called()


class FileModeCompatibilityTests(unittest.TestCase):
    """Retain the existing immediate protected-file observation transport."""

    def test_existing_reader_does_not_contact_peer(self):
        """Read the original record using the unchanged file-only reader."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            value = query(child=False)
            proof = {"schema_version": 1, "query": value, "record_id": "fixture",
                     "observed_at": "2026-12-08T11:59:00Z",
                     "expires_at": "2026-12-08T12:04:00Z", "established": True}
            path = root / (_hash(_canonical(value)) + ".json")
            path.write_bytes(_canonical(proof))
            path.chmod(0o600)
            with patch.object(local, "exchange") as peer:
                self.assertEqual(ProtectedScanSupervisor(root)(value), proof)
                peer.assert_not_called()
