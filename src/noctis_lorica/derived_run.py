"""Prepare one independently authorized immutable replay or rescan run."""

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, _check
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_reader import JsonRegistryReader
from noctis_lorica.resume_evidence import verify_resume_evidence
from noctis_lorica.run_header import RunHeader, parse_run_header
from noctis_lorica.run_store import IndeterminateRunPublicationError, RunStore
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.storage_preflight import StorageIdentity


class DerivedRunError(ApplicationError):
    """Indicate unavailable or unauthorized derived-run preparation."""


def prepare_derived_run(
    identity: StorageIdentity, candidate: RunHeader, *, expected_sha256: str,
    current_configuration, current_project, current_registry, current_observation,
    authorize_run, authorize_inventory, authorize_generation, authorize_candidate,
    integrity_verified, quiescent, validate_plugin_settings=None, known_credentials=(),
) -> RunHeader:
    """Verify exact original and current evidence, then reserve the new run once.

    The trusted controller independently selects and authenticates the complete
    candidate header, including the exact external mapping or scanner selection
    digest, and verifies its substantive current permission. No caller may
    derive the expected pin from untrusted candidate bytes. Independent read
    and operation callbacks are bounded local observations; external writer,
    retention and policy stability must hold across all lock acquisitions.
    No remote observation is initiated. A failure after reservation is not
    evidence of absence or authority to repeat.

    :param identity: Independently verified protected storage identity.
    :param candidate: Exact proposed version-two header with all original pins.
    :param expected_sha256: Independently retained exact new header digest.
    :param current_configuration: Fresh resolved deployment and actual loader directory.
    :param current_project: Fresh resolved effective project configuration.
    :param current_registry: Fresh independently discovered configured plugin registry.
    :param current_observation: Independently established current scoped source observation.
    :param authorize_run: Independent exact original run read authority.
    :param authorize_inventory: Independent original inventory read authority.
    :param authorize_generation: Independent original generation read authority.
    :param authorize_candidate: Verify full candidate, evidence, owner, work and current
        source context/observation, including the exact mapping or configuration
        selection and independent candidate reservation permission.
    :param integrity_verified: Current independently enforced shared integrity.
    :param quiescent: Current writer/retention protection for involved namespaces.
    :param validate_plugin_settings: Trusted integration schema validation.
    :param known_credentials: Already-known disclosure sentinels, no lookup.
    :returns: Exact reread new header, not an execution grant.
    :raises DerivedRunError: Invalid or unauthorized preparation.
    :raises RunStoreError: Reservation collision or uncertain publication.
    """
    def protected():
        """Require independently maintained protection, without obtaining locks."""
        return integrity_verified() is True and quiescent() is True

    try:
        if type(identity) is not StorageIdentity or type(candidate) is not RunHeader:
            raise DerivedRunError("invalid derived run inputs")
        checked = parse_run_header(candidate.record, validate_plugin_settings=validate_plugin_settings,
                                   known_credentials=known_credentials)
        document = checked.document()
        if (checked != candidate or candidate.sha256 != expected_sha256 or document["schema_version"] != 2
                or (candidate.deployment_id, candidate.storage_id) != (identity.deployment_id, identity.storage_id)
                or not protected()):
            raise DerivedRunError("derived run selection differs")
        intent, pin = document["derived"], document["inventory"]
        source_run = intent["source_run_id"]
        same = pin["run_id"] == source_run
        key = CheckpointKey(candidate.deployment_id, source_run, "scan", "scan",
                            project_id=intent["project_id"], instance_id=intent["scanner_instance_id"])
        evidence = verify_resume_evidence(identity, source_run, header_sha256=intent["source_header_sha256"],
            expected_keys=(key,), historical_headers={} if same else {pin["run_id"]: intent["inventory_header_sha256"]},
            inventory_attempt_id=None if same else intent["inventory_attempt_id"],
            authorize_run=authorize_run, authorize_inventory=authorize_inventory,
            authorize_generation=authorize_generation, integrity_verified=integrity_verified,
            quiescent=quiescent, validate_plugin_settings=validate_plugin_settings,
            known_credentials=known_credentials)
        inventory = evidence.inventory
        if (inventory is None or (inventory.run_id, inventory.attempt_id, inventory.sha256,
                inventory.document()["header_sha256"]) != (pin["run_id"], intent["inventory_attempt_id"],
                pin["sha256"], intent["inventory_header_sha256"])):
            raise DerivedRunError("original inventory selection differs")
        original, = (row for row in inventory.document()["eligible"] if row["project_id"] == key.project_id)
        checkpoint, = (row for row in evidence.checkpoints if row.key == key)
        generation = GenerationIdentity(key.deployment_id, source_run, key.project_id,
                                        key.instance_id, intent["generation_id"])
        manifest, = (row for row in evidence.manifests if row.identity == generation)
        event = checkpoint.current
        if (checkpoint.sha256 != intent["source_checkpoint_sha256"] or checkpoint.state not in ("success", "failed")
                or event["generation"]["generation_id"] != generation.generation_id
                or manifest.sha256 != intent["manifest_sha256"]
                or event["generation"]["manifest_sha256"] != manifest.sha256
                or event["scan_evidence"]["publication"] != "published"):
            raise DerivedRunError("original scan selection differs")
        source = manifest.document()["source"]
        observation = original["observation"]
        if ({field: source[field] for field in ("forge_instance_id", "native_id")} != original["source"]
                or source["revision"] != observation["revision"] or source["branch"] != observation["default_branch"]):
            raise DerivedRunError("original source or revision differs")
        if intent["mode"] == "replay":
            if checkpoint.state != "success" or not any(
                    row["analyzer_id"] == intent["analyzer_id"] and row["status"] == "complete"
                    and row["artifact"] == {"path": intent["artifact_path"], "sha256": intent["artifact_sha256"]}
                    for row in event["scan_evidence"]["analyzers"]):
                raise DerivedRunError("replay source is not a complete individual artifact")

        reader = JsonRegistryReader(identity, registry_id=intent["registry_id"])
        work = ProjectWork(candidate.deployment_id, key.project_id, SourceBinding(**original["source"]),
                           "replay" if intent["mode"] == "replay" else "scan",
                           intent["target_instance_id"], candidate.run_id, True)

        def current():
            """Reobserve current exact deployment, installation and eligible owner."""
            effective, directory = current_configuration()
            snapshot = capture_configuration_snapshot(effective, base_directory=directory,
                validate_plugin_settings=validate_plugin_settings, known_credentials=known_credentials)
            if (snapshot != candidate.configuration_snapshot()
                    or effective.settings["storage"]["root"] != str(identity.root)):
                raise DerivedRunError("current derived deployment differs")
            installed = capture_run_identity(current_registry(), deployment_id=candidate.deployment_id,
                                             run_id=candidate.run_id)
            if installed.record() != candidate.plugin_record():
                raise DerivedRunError("current derived installation differs")
            owner = reader.read().by_id(key.project_id)

            def configuration(record):
                """Check exact current effective project snapshot."""
                project = current_project(record)
                selected = capture_configuration_snapshot(project, base_directory=directory,
                    validate_plugin_settings=validate_plugin_settings, known_credentials=known_credentials)
                if project.project_id != key.project_id or selected.sha256 != intent["project_configuration_sha256"]:
                    raise DerivedRunError("current derived project configuration differs")
                return ForgeConfiguration(project.settings, validate_plugin_settings=validate_plugin_settings)

            def permitted(record, request, context, observed):
                """Require separate current authorization of the entire immutable candidate."""
                return protected() and authorize_candidate(candidate, evidence, record, request, context, observed) is True

            if (_check(owner, work, current_configuration=configuration, current_observation=current_observation,
                       authorize=permitted).status is not EligibilityStatus.ALLOWED or not protected()):
                raise DerivedRunError("derived run scope or authority denied")

        current()
        if not protected():
            raise DerivedRunError("derived publication protection unavailable")
    except Exception:
        raise DerivedRunError("derived run preparation rejected") from None

    # Existing exclusive reservation is the sole write. Version two embeds
    # provenance in the same canonical record; no separate publication gap.
    result = RunStore(identity, validate_plugin_settings=validate_plugin_settings).create(
        candidate, known_credentials=known_credentials)
    try:
        current()
        if result != candidate:
            raise DerivedRunError("derived publication differs")
    except Exception:
        raise IndeterminateRunPublicationError("derived run published but current admission unavailable") from None
    return result
