"""Exercise recurring imports against exact local bindings and synthetic HTTPS."""

import unittest
from dataclasses import replace

from noctis_lorica.adapters.defectdojo_recurring import RecurringImporter, RecurringImportError
from noctis_lorica.checkpoint import new_attempt_id, CheckpointKey
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.plugin_identity import InstanceIdentity, RunPluginIdentity
from noctis_lorica.run_header import build_run_header, new_run_id
from noctis_lorica.run_store import RunStore
from test_defectdojo_client import response, settings
from test_defectdojo_empirical import _events
import test_defectdojo_initial
from test_defectdojo_test import _TIME, _DIGEST
from pathlib import Path
import copy


def _page(rows):
    """Return a synthetic complete scoped page."""
    return {"count": len(rows), "next": None, "previous": None, "results": rows}


class RecurringImportTests(unittest.TestCase):
    """Exercise first then recurring deliveries, with no new binding publication."""

    def setUp(self):
        """Confirm first import and prepare a newer reserved scan generation."""
        self.initial = test_defectdojo_initial.InitialImportTests()
        self.initial.setUp()
        self.addCleanup(self.initial.doCleanups)
        first = self.initial.execute()
        self.assertEqual(first.state, "success")
        self.t = self.initial.t
        self.f = self.initial.f
        self.plan = self.initial.plan
        self.recurring = RecurringImporter(self.t.bindings, self.t.wrapper)
        self.records = self.f.fixture.reader.read().records
        self.history = [{"id": 9, "test": 30, "build_id": first.current["attempt_id"],
                         "type": "import", "findings_affected": [4]}]
        self.first_key = first.key
        self.first_selection = self.initial.selected
        self.first = first
        journal = _events("reconciliation.jsonl")
        self.original = next(row["response"] for row in journal
                             if row["event"] == "import_response" and row["label"] == "positive-async-wait")
        self.posts = 0
        self.failure = None
        self.new_generation()
        self.f.connection.getresponse.side_effect = self.reply

    def new_generation(self):
        """Create a new original run and confirmed scan under the same ordering."""
        identity = self.f.identity
        cfg = copy.deepcopy(self.f.fixture.settings)
        cfg["storage"]["root"] = str(identity.root)
        effective = resolve_configuration(cfg)
        snapshot = capture_configuration_snapshot(effective, base_directory=Path("/etc/noctis"))
        instances = tuple(sorted((InstanceIdentity(
            item["id"], item["plugin"], item["kind"], "1", 1,
            tuple(item["required_capabilities"]), f"/opt/noctis/{item['plugin']}/plugin.json",
            "plugin", _DIGEST, _DIGEST, 0o600, 0o700)
            for item in effective.settings["instances"]), key=lambda item: item.instance_id))
        run = new_run_id()
        header = RunStore(identity).create(build_run_header(
            storage_id=identity.storage_id, configuration=snapshot,
            plugins=RunPluginIdentity(identity.deployment_id, run, instances),
            created_at=_TIME, phases=("discovery", "scan", "consume"),
            inventory_run_id=run, inventory_sha256=None))
        self.key = replace(self.first_key, run_id=run)
        self.pending = self.t.store.create(self.key, header_sha256=header.sha256, timestamp=_TIME)
        generation = replace(self.first_selection.generation, run_id=run, generation_id=new_run_id())
        self.selected = replace(self.first_selection, generation=generation)
        scan_key = CheckpointKey(identity.deployment_id, run, "scan", "scan",
                                 project_id=self.key.project_id, instance_id=self.key.scanner_instance_id)
        pending = self.t.store.create(scan_key, header_sha256=header.sha256, timestamp=_TIME)
        evidence = {"run_id": run, "generation_id": generation.generation_id,
                    "manifest_sha256": None, "artifact_path": None, "artifact_sha256": None}
        running = self.t.store.update(scan_key, expected_sha256=pending.sha256,
            event=dict(pending.current, state="running", reason="started",
                       attempt_id=new_attempt_id(), generation=evidence))
        self.t.store.update(scan_key, expected_sha256=running.sha256,
            event=dict(running.current, state="success", reason="confirmed",
                       generation=dict(evidence, manifest_sha256=self.selected.manifest_sha256)))

    def reply(self):
        """Route exact mock reads and reimport; reject any creation or other mutation."""
        call = self.f.connection.request.call_args
        method, target = call.args
        path = target.split("?", 1)[0]
        if method == "POST":
            self.assertTrue(path.endswith("/reimport/"))
            running = self.t.store.load(self.key)
            self.assertEqual(running.state, "running")
            self.assertEqual(running.current["bindings"]["stream"], "30")
            self.assertIn(self.selected.data, call.kwargs["body"])
            self.assertIn(running.current["attempt_id"].encode(), call.kwargs["body"])
            self.assertIn(b'name="do_not_reactivate"\r\n\r\ntrue', call.kwargs["body"])
            self.posts += 1
            if self.failure == "rejected":
                return response({}, status=400)
            if self.failure == "timeout":
                raise TimeoutError("synthetic transport failure")
            attempt = running.current["attempt_id"]
            new_id = max(row["id"] for row in self.history) + 1
            self.history.append({"id": new_id, "test": 30, "build_id": attempt,
                                 "type": "reimport", "findings_affected": [4]})
            if self.failure == "extra-history":
                self.history.append(dict(self.history[-1], id=new_id + 1, build_id="other"))
            payload = dict(self.original, build_id=attempt, product_id=42, engagement_id=7,
                           test=30, test_id=30)
            if self.failure == "incomplete":
                payload["deduplication_complete"] = False
            if self.failure == "wrong-test":
                payload["test_id"] = 31
            return response(payload, status=201)
        if path.endswith("/product_types/2/"):
            return response(self.f.type_row)
        if path.endswith("/products/42/"):
            return response(self.f.product_row)
        if path.endswith("/engagements/7/"):
            return response(self.t.e.row)
        if path.endswith("/tests/30/"):
            if self.failure == "missing":
                return response({}, status=404)
            return response(dict(self.t.row, title="renamed", build_id="prior-build"))
        if path.endswith("/test_imports/"):
            return response(_page(self.history))
        if path.endswith("/findings/"):
            return response(_page([{"id": 4, "test": 30, "active": False, "duplicate": False,
                                    "false_p": True, "is_mitigated": True, "out_of_scope": False,
                                    "risk_accepted": False, "verified": True}]))
        raise AssertionError("unexpected recurring endpoint")

    def execute(self, **changes):
        """Run with exact independently selected evidence and synthetic authorities."""
        args = dict(expected_sha256=self.pending.sha256, settings=settings(),
                    selected=self.selected, generation=self.selected.generation,
                    observed_version="3.5.400", test_type_id=395,
                    authorize=self.initial.authorize, freshness=self.initial.freshness,
                    authorize_candidate=self.initial.candidate,
                    verify_submission=self.initial.authenticate)
        args.update(changes)
        return self.recurring.execute(self.plan, self.key, **args)

    def tearDown(self):
        """Recurring execution must never mutate or substitute registry associations."""
        self.assertEqual(self.f.fixture.reader.read().records, self.records)

    def test_repeat_and_completed_skip(self):
        """New generations update the same Test, completed retry never posts."""
        first = self.execute()
        self.assertEqual(first.state, "success")
        self.assertEqual(first.current["bindings"]["stream"], "30")
        self.assertEqual(first.current["remote_operation_id"], "10")
        calls = self.f.connection.request.call_count
        self.assertEqual(self.execute(expected_sha256=first.sha256, retry=True), first)
        self.assertEqual(self.f.connection.request.call_count, calls)
        self.new_generation()
        second = self.execute()
        self.assertEqual(second.state, "success")
        self.assertEqual(second.current["bindings"]["stream"], "30")
        self.assertEqual(second.current["remote_operation_id"], "11")
        self.assertEqual(self.posts, 2)

    def assert_uncertain(self, failure):
        """Preserve unresolved intent after attempted remote mutation."""
        self.failure = failure
        result = self.execute()
        self.assertEqual(result.state, "indeterminate")
        self.assertEqual(self.posts, 1)
        with self.assertRaises(RecurringImportError):
            self.execute(expected_sha256=result.sha256, retry=True)
        self.assertEqual(self.posts, 1)

    def test_rejected(self):
        """Observed rejection cannot establish no-effect."""
        self.assert_uncertain("rejected")

    def test_timeout(self):
        """Lost response remains unresolved."""
        self.assert_uncertain("timeout")

    def test_incomplete(self):
        """Acceptance alone does not establish completion."""
        self.assert_uncertain("incomplete")

    def test_wrong_test(self):
        """Reject mismatched returned native identity."""
        self.assert_uncertain("wrong-test")

    def test_extra_history(self):
        """Reject additional unrelated history during the attempt."""
        self.assert_uncertain("extra-history")

    def test_missing_bound_test(self):
        """Do not create another Test when the existing Test is absent."""
        self.failure = "missing"
        self.assertEqual(self.execute().state, "failed")
        self.assertEqual(self.posts, 0)

    def test_stale_generation(self):
        """Do not submit an already-delivered older generation in a new run."""
        result = self.execute(selected=self.first_selection, generation=self.first_selection.generation)
        self.assertEqual(result.state, "failed")
        self.assertEqual(self.posts, 0)
