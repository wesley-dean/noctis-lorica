"""Execute a prepared immutable replay through the governed named-consumer runtime."""

from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.consumer_runtime import ConsumerRuntime, ConsumerRuntimeError
from noctis_lorica.discovery_inventory_store import InventoryStore
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_registry import InMemoryPluginRegistry, InstanceBinding
from noctis_lorica.project_eligibility import EligibilityStatus
from noctis_lorica.run_header import _canonical, _hash


def replay_selection_sha256(value: dict) -> str:
    """Hash the independently selected replay mapping before header publication.

    The scope excludes only the new header digest. Evidence reference digests
    and initialization proof digests are issued after publication selection;
    initialization intent itself is pinned as a Boolean. All native mappings,
    source observations, artifact references and current consumer settings
    remain part of the projection. This is not an authorization grant.

    :param value: Exact decoded named-consumer plan selection.
    :returns: SHA-256 of the canonical version-one replay selection projection.
    """
    def selection(row):
        """Retain substantive selection, excluding only later evidence digests."""
        result = {key: item for key, item in row.items() if key not in ("evidence", "initialize")}
        result["initialize"] = {key: item is not None for key, item in row["initialize"].items()}
        return result

    projection = {
        "schema_version": 1, "mode": "replay",
        "scope": {key: item for key, item in value["scope"].items() if key != "header_sha256"},
        "consumer": value["consumer"],
        "current_deployment_sha256": value["current_deployment_sha256"],
        "projects": [selection(row) for row in value["projects"]],
        "streams": [selection(row) for row in value["streams"]],
    }
    return _hash(_canonical(projection))


class ReplayRuntime(ConsumerRuntime):
    """Admit only the exact independently authorized, prepared consume-only replay.

    Preparation is a separate explicit application operation. Neither the
    immutable header nor its existence authorizes execution. The selected
    current issuer records authorize the entire scoped consumer invocation.
    No original evidence is overwritten or source access attempted.
    """

    def __init__(self, plan, *, current_project, base_directory: Path, **options):
        """Compose the current project configuration and existing named runtime.

        :param plan: Independently selected protected named-consumer plan.
        :param current_project: Fresh resolved actual UUID project configuration.
        :param base_directory: Actual independently selected loader directory.
        :param options: Existing named-consumer runtime composition arguments.
        :raises ConsumerRuntimeError: Unavailable or contradictory selection.
        """
        self._current_project = current_project
        self._base_directory = base_directory
        super().__init__(plan, **options)

    def _delivery_operation(self):
        """Use explicit replay work for current eligibility and scoped transport."""
        return "replay"

    def _installation(self):
        """Reobserve the complete configured installation, without plugin execution."""
        current = self._current_deployment()
        roots = current["plugins"]
        registry = InMemoryPluginRegistry(
            discover_plugins([Path(path) for path in roots["search_paths"]],
                             excluded_roots=[Path(path) for path in roots["excluded_roots"]]),
            [InstanceBinding(row["id"], row["plugin"], row["kind"], tuple(row["required_capabilities"]))
             for row in current["instances"]])
        return capture_run_identity(registry, deployment_id=self._scope.deployment_id,
                                    run_id=self._scope.run_id).record() == self._header.plugin_record()

    def _select_header(self):
        """Correlate the exact protected replay header, plan and original inventory."""
        document = self._header.document()
        if document["schema_version"] != 2 or document["derived"]["mode"] != "replay":
            raise ConsumerRuntimeError("explicit prepared replay required")
        intent, inventory = document["derived"], document["inventory"]
        self._replay_intent = intent
        project, = self._value["projects"]
        stream, = self._value["streams"]
        expected_artifact = {
            "run_id": intent["source_run_id"], "generation_id": intent["generation_id"],
            "source_header_sha256": intent["source_header_sha256"],
            "source_checkpoint_sha256": intent["source_checkpoint_sha256"],
            "manifest_sha256": intent["manifest_sha256"], "artifact_path": intent["artifact_path"],
            "artifact_sha256": intent["artifact_sha256"],
        }
        if (self._scope.registry_id != intent["registry_id"]
                or self._scope.consumer_instance_id != intent["target_instance_id"]
                or (project["project_id"], stream["project_id"], stream["scanner_instance_id"], stream["analyzer_id"])
                != (intent["project_id"], intent["project_id"], intent["scanner_instance_id"], intent["analyzer_id"])
                or stream["artifact"] != expected_artifact or stream["required"] is not True
                or stream["test_type_id"] is None or stream["checkpoint_sha256"] is not None
                or stream["initialize"]["checkpoint"] is None
                or replay_selection_sha256(self._value) != intent["selection_sha256"]
                or not self._shared() or not self._installation()):
            raise ConsumerRuntimeError("replay selection differs")
        record = self._reader.read().by_id(intent["project_id"])
        self._configuration(record)
        source = self._runs.load(intent["source_run_id"], expected_sha256=intent["source_header_sha256"],
                                 known_credentials=self._known)
        original = self._runs.load(inventory["run_id"], expected_sha256=intent["inventory_header_sha256"],
                                   known_credentials=self._known)
        same_run = source.run_id == original.run_id
        source_doc = source.document()
        if (("discovery" in source_doc["phases"]) != same_run
                or (not same_run and source_doc["inventory"] != inventory)):
            raise ConsumerRuntimeError("original replay inventory selection differs")
        discovery = self._store.load(CheckpointKey(original.deployment_id, original.run_id, "discovery", "phase"),
                                     known_credentials=self._known)
        events = [event for event in discovery.document()["history"]
                  if event["attempt_id"] == intent["inventory_attempt_id"] and event["state"] in ("success", "failed")]
        event, = events
        if (discovery.header_sha256 != original.sha256 or discovery.schema_version != 3
                or (same_run and event != discovery.current)
                or event["discovery_evidence"]["publication"] != "published"
                or event["discovery_evidence"]["inventory_sha256"] != inventory["sha256"]):
            raise ConsumerRuntimeError("original replay discovery evidence differs")
        observed = InventoryStore(self._identity, validate_plugin_settings=self._validator).load(
            original, intent["inventory_attempt_id"], expected_sha256=inventory["sha256"],
            authorize=lambda header, attempt: (header == original and attempt == intent["inventory_attempt_id"]
                and self._shared() and self._claim("streams", "0", "evidence", "freshness")),
            known_credentials=self._known)
        if (observed.document()["disposition"] != event["discovery_evidence"]["disposition"]
                or self._store.load(discovery.key, known_credentials=self._known) != discovery):
            raise ConsumerRuntimeError("original replay discovery changed")
        self._inventory_row, = (row for row in observed.document()["eligible"]
                                if row["project_id"] == intent["project_id"])

    def _configuration(self, record):
        """Require actual current deployment and effective project snapshot pins."""
        super()._configuration(record)
        current = self._current_deployment()
        snapshot = capture_configuration_snapshot(EffectiveConfiguration(current, None, None),
            base_directory=self._base_directory, validate_plugin_settings=self._validator,
            known_credentials=self._known)
        if snapshot != self._header.configuration_snapshot():
            raise ConsumerRuntimeError("current replay deployment snapshot differs")
        effective = self._current_project(record)
        project = capture_configuration_snapshot(effective, base_directory=self._base_directory,
            validate_plugin_settings=self._validator, known_credentials=self._known)
        if (record is None or record.project_id != self._replay_intent["project_id"]
                or effective.project_id != record.project_id
                or project.sha256 != self._replay_intent["project_configuration_sha256"]):
            raise ConsumerRuntimeError("current replay project snapshot differs")
        return ForgeConfiguration(effective.settings, validate_plugin_settings=self._validator)

    def _adapter(self, header, old, new):
        """Require unchanged actual configured installation at phase admission."""
        return super()._adapter(header, old, new) and self._installation()

    def _build(self):
        """Verify the original inventory source, revision and required current work."""
        super()._build()
        work, = self._works.values()
        evidence, = self._source_map.values()
        source = evidence.manifest.document()["source"]
        original = self._inventory_row
        if ({field: source[field] for field in ("forge_instance_id", "native_id")} != original["source"]
                or source["revision"] != original["observation"]["revision"]
                or source["branch"] != original["observation"]["default_branch"]
                or work.unit.eligibility is not EligibilityStatus.ALLOWED
                or not work.unit.fresh or not work.unit.independent or work.plan is None):
            raise ConsumerRuntimeError("original replay source or current work differs")
