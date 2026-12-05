"""Verify the protected consumer input boundary without credential or remote I/O."""

import copy
import hashlib
import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock, patch

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.configuration_resolution import resolve_configuration
from noctis_lorica.consumer_authority import ConsumerAuthorityError, ConsumerAuthorityPlan, ConsumerScope
from noctis_lorica.run_header import _canonical, new_run_id
from test_defectdojo_client import settings

import test_consumer_phase

_PROOF = "c" * 64


class ConsumerAuthorityTests(unittest.TestCase):
    """Validate exact protected plan selection independently of runtime execution."""

    def setUp(self):
        """Use a real protected header and local original-generation fixture."""
        self.f = test_consumer_phase.ConsumerPhaseTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        source = self.f.new_source()
        work = self.f.consumer(source, "REPOSITORY_TRIVY")
        ref = work.unit.artifact
        header = self.header = self.f.header
        self.current = resolve_configuration(self.f.settings).settings
        selected = next(row for row in self.current["instances"] if row["id"] == "dd")
        installed = next(row for row in header.document()["plugins"]["snapshot"]["instances"]
                         if row["instance_id"] == "dd")
        self.scope = ConsumerScope(header.deployment_id, header.storage_id,
                                   "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
                                   header.run_id, header.sha256, "dd")
        fixture = self.f.f.fixture
        context = fixture.context
        observed = fixture.observation
        self.value = {
            "schema_version": 1, "scope": asdict(self.scope),
            "consumer": {
                "plugin_id": selected["plugin"], "implementation": "defectdojo",
                "observed_version": "3.5.400", "manifest_sha256": installed["manifest_sha256"],
                "executable_sha256": installed["executable_sha256"],
                "credential_id": selected["credential_id"], "environment_name": "NOCTIS_SECRET_DD",
                "settings": parse_defectdojo_settings(settings()),
            },
            "current_deployment_sha256": hashlib.sha256(_canonical(self.current)).hexdigest(),
            "evidence": dict.fromkeys(("operation_authority", "expected_coverage", "installation",
                                        "provider_qualification", "protection", "containment_policy"), _PROOF),
            "projects": [{
                "project_id": work.unit.key.project_id, "source_context": asdict(context),
                "observation": {"native_id": observed.source.native_id,
                                "namespace": observed.metadata.namespace, "name": observed.metadata.name,
                                "canonical_path": observed.metadata.canonical_path,
                                "clone_url": observed.clone_url, "default_branch": observed.default_branch,
                                "source_state": "resolved", "revision": {"algorithm": "sha1", "oid": "b" * 40},
                                "archived": observed.metadata.archived, "fork": observed.fork,
                                "private": observed.private},
                "product_type_id": 2, "product_id": 42, "engagement_id": 7,
                "target_start": "2026-12-04", "target_end": "2027-01-03",
                "inventory": [{"scanner_instance_id": "scanner", "analyzer_id": "REPOSITORY_TRIVY"},
                              {"scanner_instance_id": "scanner", "analyzer_id": "REPOSITORY_SEMGREP"}],
                "evidence": dict.fromkeys(("current_source", "native_parent_scope", "stream_inventory"), _PROOF),
                "initialize": {"product": None, "engagement": None},
            }],
            "streams": [{
                "project_id": work.unit.key.project_id, "scanner_instance_id": "scanner",
                "analyzer_id": "REPOSITORY_TRIVY", "required": True,
                "checkpoint_sha256": work.checkpoint_sha256, "artifact": {
                    "run_id": ref.generation.run_id, "generation_id": ref.generation.generation_id,
                    "source_header_sha256": ref.source_header_sha256,
                    "source_checkpoint_sha256": ref.source_checkpoint_sha256,
                    "manifest_sha256": ref.manifest_sha256, "artifact_path": ref.artifact_path,
                    "artifact_sha256": ref.artifact_sha256},
                "test_type_id": 395, "native_test_id": None,
                "evidence": {"stream_authority": _PROOF, "freshness": _PROOF},
                "initialize": {"checkpoint": None, "ordering": None},
            }],
        }
        self.verify = Mock(return_value=True)
        self.f.f.factory.reset_mock()

    def parse(self, value=None, **overrides):
        """Pin exact independently selected fixture bytes, unless testing a mismatch."""
        raw = json.dumps(self.value if value is None else value).encode()
        options = dict(expected_sha256=hashlib.sha256(raw).hexdigest(), expected_scope=self.scope)
        options.update(overrides)
        return ConsumerAuthorityPlan.parse(raw, **options)

    def select(self, plan, **overrides):
        """Revalidate against current resolved settings and separate fictional proof verifier."""
        options = dict(expected_scope=self.scope, expected_sha256=plan.sha256,
                       header=self.header, current_deployment=self.current,
                       verify_evidence=self.verify, validate_plugin_settings=self.f.validate)
        options.update(overrides)
        return plan.select(**options)

    def test_protected_load_and_exact_evidence_selection(self):
        """Require every precise claim and never resolve credentials or call a provider."""
        raw = json.dumps(self.value, indent=2).encode()
        digest = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_bytes(raw)
            path.chmod(0o600)
            with patch("noctis_lorica.environment_credentials.EnvironmentCredentialProvider.resolve") as resolve:
                plan = ConsumerAuthorityPlan.load(path, expected_sha256=digest, expected_scope=self.scope)
                self.assertEqual(self.select(plan), plan)
                resolve.assert_not_called()
            self.assertEqual(plan.record, raw)
            self.assertEqual(len(plan.references), 11)
            self.assertEqual([call.args[1] for call in self.verify.call_args_list], list(plan.references))
            self.assertTrue(all(call.args[0] == plan for call in self.verify.call_args_list))
            copy_value = plan.document()
            copy_value["streams"].clear()
            self.assertEqual(len(plan.document()["streams"]), 1)
            path.chmod(0o666)
            with self.assertRaises(ConsumerAuthorityError):
                ConsumerAuthorityPlan.load(path, expected_sha256=digest, expected_scope=self.scope)
        self.f.f.factory.assert_not_called()

    def test_scope_digest_and_strict_input(self):
        """Reject malformed, duplicate, unsafe or independently mismatched bytes."""
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(expected_sha256="0" * 64)
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(expected_scope=replace(self.scope, run_id=new_run_id()))
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(expected_scope=replace(self.scope, registry_id=new_run_id()))
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(expected_scope=replace(self.scope, consumer_instance_id="another"))
        for raw in (b'{"schema_version":1,"schema_version":1}', b"\xff", b"{}"):
            with self.subTest(raw=raw), self.assertRaises(ConsumerAuthorityError):
                ConsumerAuthorityPlan.parse(raw, expected_sha256=hashlib.sha256(raw).hexdigest(),
                                            expected_scope=self.scope)
        value = copy.deepcopy(self.value)
        value["consumer"]["token"] = "unrelated"
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(value)
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(known_credentials=("NOCTIS_SECRET_DD",))

    def test_duplicate_and_cross_scope_inputs(self):
        """Reject duplicate streams, mismatched original run and invalid native selections."""
        def invalid(edit):
            value = copy.deepcopy(self.value)
            edit(value)
            with self.assertRaises(ConsumerAuthorityError):
                self.parse(value)

        invalid(lambda v: v["streams"].append(copy.deepcopy(v["streams"][0])))
        invalid(lambda v: v["projects"].append(copy.deepcopy(v["projects"][0])))
        invalid(lambda v: v["streams"][0].update(project_id=new_run_id()))
        invalid(lambda v: v["streams"][0]["artifact"].update(source_header_sha256="0" * 64))
        invalid(lambda v: v["streams"][0]["artifact"].update(artifact_path="sarif/aggregate.sarif"))
        invalid(lambda v: v["projects"][0].update(product_id=None))
        invalid(lambda v: v["projects"][0]["initialize"].update(product=_PROOF))
        invalid(lambda v: v["streams"][0]["initialize"].update(checkpoint=_PROOF))
        invalid(lambda v: v["streams"][0]["evidence"].update(freshness=None))
        invalid(lambda v: v["projects"][0]["source_context"].update(deployment_id="other"))
        invalid(lambda v: v["consumer"].update(environment_name="UNSCOPED"))
        self.f.f.factory.assert_not_called()

    def test_missing_and_initialization_are_distinct(self):
        """Explicit absence does not generate an initialization reference."""
        value = copy.deepcopy(self.value)
        row = value["streams"][0]
        row["checkpoint_sha256"] = None
        plan = self.parse(value)
        self.assertFalse(any(ref.path[-1] == "checkpoint" for ref in plan.references))
        row["initialize"]["checkpoint"] = _PROOF
        selected = self.parse(value)
        self.assertIn(("streams", "0", "initialize", "checkpoint"),
                      [ref.path for ref in selected.references])
        with self.assertRaises(ConsumerAuthorityError):
            self.select(selected, verify_evidence=lambda _, ref: ref.path[-1] != "checkpoint")
        row["artifact"] = None
        with self.assertRaises(ConsumerAuthorityError):
            self.parse(value)
        self.f.f.factory.assert_not_called()

    def test_current_authority_and_evidence_refusal(self):
        """A declaration cannot authorize its own endpoint, credential or evidence."""
        plan = self.parse()
        for verify in (None, lambda *_: False, lambda *_: 1):
            with self.subTest(verify=verify), self.assertRaises(ConsumerAuthorityError):
                self.select(plan, verify_evidence=verify)
        with self.assertRaises(ConsumerAuthorityError):
            self.select(plan, verify_evidence=Mock(side_effect=RuntimeError("synthetic denied")))
        for field, changed in (("credential_id", "another-reference"),
                               ("manifest_sha256", "0" * 64)):
            value = copy.deepcopy(self.value)
            value["consumer"][field] = changed
            with self.assertRaises(ConsumerAuthorityError):
                self.select(self.parse(value))
        current = copy.deepcopy(self.current)
        current["policy"]["allowed_consumers"] = []
        value = copy.deepcopy(self.value)
        value["current_deployment_sha256"] = hashlib.sha256(_canonical(current)).hexdigest()
        with self.assertRaises(ConsumerAuthorityError):
            self.select(self.parse(value), current_deployment=current)
        value = copy.deepcopy(self.value)
        value["consumer"]["settings"]["server_url"] = "https://unapproved.example.invalid"
        with self.assertRaises(ConsumerAuthorityError):
            self.select(self.parse(value))
        self.f.f.factory.assert_not_called()
