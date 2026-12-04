"""Exercise immutable local run reservation and protected original inputs."""

import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import ConfigurationSnapshot, capture_configuration_snapshot
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.run_header import RunHeaderError, build_run_header, new_run_id, parse_run_header
from noctis_lorica.run_store import IndeterminateRunPublicationError, RunAlreadyReservedError, RunStore, RunStoreError
from noctis_lorica.storage_preflight import MARKER_NAME, preflight_storage, storage_marker

STORAGE = "7c5fb5ce-8f34-4be7-a06d-87a4fd74bc51"
CREATED = "2026-12-04T02:00:00.000000Z"


def canonical(value: dict) -> bytes:
    """Encode synthetic metadata using the governed canonical representation."""
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


class RunStoreTests(unittest.TestCase):
    """Verify original-input preservation, interruption and concurrent reservation."""

    def setUp(self) -> None:
        """Provision existing protected local storage and synthetic resolved inputs."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / "locks").mkdir(mode=0o700)
        (self.root / "runs").mkdir(mode=0o700)
        fixture = Path(__file__).resolve().parents[2] / "doc/deployment-v1.multi.json"
        settings = json.loads(fixture.read_bytes())
        settings["storage"]["root"] = str(self.root)
        for item in settings["instances"]:
            item["configuration"] = {}
        self.effective = resolve_configuration(settings)
        self.deployment = settings["deployment_id"]
        self.configuration = capture_configuration_snapshot(self.effective, base_directory=Path("/etc/noctis"))
        self.marker = self.root / MARKER_NAME
        self.marker.write_bytes(storage_marker(self.deployment, STORAGE))
        self.identity = preflight_storage(self.root, deployment_id=self.deployment, storage_id=STORAGE)
        self.store = RunStore(self.identity)

    def header(self, run_id=None, **kwargs):
        """Build a new fictional original run with exact configured bindings."""
        run_id = new_run_id() if run_id is None else run_id
        instances = tuple(sorted((InstanceIdentity(item["id"], item["plugin"], item["kind"], "1", 1,
            tuple(item["required_capabilities"]), f"/opt/noctis/{item['plugin']}/plugin.json",
            "plugin", "a" * 64, "b" * 64, 0o600, 0o700)
            for item in self.effective.settings["instances"]), key=lambda item: item.instance_id))
        inputs = {"storage_id": STORAGE, "configuration": self.configuration,
                  "plugins": RunPluginIdentity(self.deployment, run_id, instances),
                  "created_at": CREATED, "phases": ("discovery", "scan", "consume"),
                  "inventory_run_id": run_id, "inventory_sha256": None}
        inputs.update(kwargs)
        return build_run_header(**inputs)

    def test_original_bytes_and_no_overwrite(self) -> None:
        """Reload the exact original snapshots and reject any reuse of a run ID."""
        header = self.header()
        self.assertEqual(self.store.create(header), header)
        path = self.root / "runs" / header.run_id / "header.json"
        self.assertEqual(path.read_bytes(), header.record)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for _ in range(2):
            self.assertEqual(self.store.load(header.run_id, expected_sha256=header.sha256), header)
        self.assertEqual(header.configuration_snapshot(), self.configuration)
        self.assertEqual(json.loads(header.plugin_record())["run_id"], header.run_id)
        self.assertNotIn(header.run_id, repr(header))
        with self.assertRaises(RunAlreadyReservedError):
            self.store.create(header)
        with self.assertRaises(RunAlreadyReservedError):
            self.store.create(self.header(header.run_id, created_at="2026-12-04T03:00:00.000000Z"))
        self.assertEqual(path.read_bytes(), header.record)
        with self.assertRaises(RunStoreError):
            self.store.load(header.run_id, expected_sha256="0" * 64)
        with self.assertRaises(RunStoreError):
            self.store.load("latest")

    def test_invalid_provenance(self) -> None:
        """Reject mismatched nested digest, schema, scope and original phase intent."""
        header = self.header()
        for member, change in (("schema_version", 2), ("schema_version", True),
                               ("phases", ["consume", "scan"]), ("run_id", new_run_id())):
            with self.subTest(member=member, change=change), self.assertRaises(RunHeaderError):
                parse_run_header(canonical(dict(header.document(), **{member: change})))
        candidate = header.document()
        candidate["configuration"]["snapshot"]["deployment"]["execution"]["workers"] = 4
        with self.assertRaises(RunHeaderError):
            parse_run_header(canonical(candidate))
        candidate = header.document()
        snapshot = candidate["plugins"]["snapshot"]
        snapshot["instances"][0]["plugin_id"] = "different"
        candidate["plugins"]["sha256"] = hashlib.sha256(canonical(snapshot)).hexdigest()
        with self.assertRaises(RunHeaderError):
            parse_run_header(canonical(candidate))
        with self.assertRaises(RunHeaderError):
            parse_run_header(header.record + b"\n")
        with self.assertRaises(RunHeaderError):
            self.header(configuration=ConfigurationSnapshot(self.configuration.record, "0" * 64))
        with self.assertRaises(RunHeaderError):
            self.header(phases=("scan",))
        selected = self.header(phases=("scan",), inventory_run_id=new_run_id(), inventory_sha256="c" * 64)
        self.assertEqual(selected.document()["inventory"]["sha256"], "c" * 64)
        with self.assertRaises(RunHeaderError):
            parse_run_header(header.record, known_credentials=("forge-personal",))

    def test_interrupted_reservation_and_missing_header(self) -> None:
        """Leave reservation for reconciliation; never reuse or invent a header."""
        header = self.header()
        with patch("noctis_lorica.run_store.publish_record", side_effect=OSError("private failure")):
            with self.assertRaisesRegex(IndeterminateRunPublicationError, "^run reservation or publication outcome uncertain$"):
                self.store.create(header)
        directory = self.root / "runs" / header.run_id
        self.assertTrue(directory.is_dir())
        self.assertFalse((directory / "header.json").exists())
        with self.assertRaises(RunStoreError):
            self.store.load(header.run_id)
        with self.assertRaises(RunAlreadyReservedError):
            self.store.create(header)

    def test_concurrent_distinct_and_colliding_reservations(self) -> None:
        """Contend using independent store instances and actual local lock descriptors."""
        first, second = self.header(), self.header()
        self.assertNotEqual(first.run_id, second.run_id)

        def create(candidate):
            """Use a fresh independent local lock acquisition for each attempt."""
            try:
                return RunStore(self.identity).create(candidate).run_id
            except RunAlreadyReservedError:
                return "collision"

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(create, (first, first, second)))
        self.assertCountEqual(results, [first.run_id, second.run_id, "collision"])
        self.assertEqual(self.store.load(first.run_id), first)
        self.assertEqual(self.store.load(second.run_id), second)

    def test_unsafe_or_changed_storage(self) -> None:
        """Reject missing or linked run headers and changed storage identity."""
        header = self.header()
        self.store.create(header)
        path = self.root / "runs" / header.run_id / "header.json"
        path.unlink()
        external = self.root / "external.json"
        external.write_bytes(header.record)
        path.symlink_to(external)
        with self.assertRaises(RunStoreError):
            self.store.load(header.run_id)
        self.marker.write_bytes(storage_marker(self.deployment, new_run_id()))
        with self.assertRaises(RunStoreError):
            self.store.create(self.header())
