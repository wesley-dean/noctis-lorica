"""Compose explicit prepared cross-run scan work without executing discovery."""

from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.discovery_inventory_store import InventoryStore
from noctis_lorica.phase_authority import PhaseAuthority, PhaseAuthorityError
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, _check
from noctis_lorica.resume_evidence import ResumeEvidence, verify_resume_evidence
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.scan_portfolio import ScanPortfolioResult, execute_scan_portfolio
from noctis_lorica.scan_runtime import ScanRuntime, ScanRuntimeError


def rescan_selection_sha256(scope: dict, selection: dict) -> str:
    """Pin the exact noncircular execution selection before header publication.

    :param scope: Independently selected PhaseScope JSON representation.
    :param selection: Complete substantive phase authority selection.
    :returns: Canonical version-one rescan selection SHA-256, not a grant.
    """
    return _hash(_canonical({"schema_version": 1, "mode": "rescan",
        "scope": {key: value for key, value in scope.items() if key != "header_sha256"},
        "selection": selection}))


class RescanAuthority(PhaseAuthority):
    """Select an exact prepared scan-only run and a single required historical source.

    Existing protected issuer files remain mandatory. Only this explicit
    entry admits version two; ordinary PhaseAuthority still refuses it.
    """

    def __init__(self, *, base_directory: Path, **options):
        """Require the independently selected actual deployment loader directory."""
        self._base_directory = base_directory
        super().__init__(**options)

    def _accept_header(self, header):
        """Bind prepared intent, complete current snapshot and noncircular selection."""
        document = header.document()
        if document["schema_version"] != 2 or self.scope.phase != "scan":
            return False
        intent = document["derived"]
        scan = self._selection["scan"]
        row, = scan["projects"]
        snapshot = capture_configuration_snapshot(
            EffectiveConfiguration(self._deployment(), None, None),
            base_directory=self._base_directory, validate_plugin_settings=self._validator,
            known_credentials=self._known)
        return (intent["mode"] == "rescan" and self.scope.header_sha256 == header.sha256
                and intent["registry_id"] == self.scope.registry_id
                and intent["target_instance_id"] == scan["scanner_instance_id"]
                and intent["project_id"] == row["project_id"]
                and intent["inventory_attempt_id"] == scan["inventory_attempt_id"]
                and document["inventory"]["sha256"] == scan["inventory_sha256"]
                and row["disposition"] == "scan" and row["checkpoint_sha256"] is None
                and row["retry_audit_id"] is None and row["initialize"]["checkpoint"] is not None
                and row["initialize"]["report_parent"] is not None
                and row["generation_id"] not in (intent["generation_id"], intent["source_run_id"],
                                                 document["inventory"]["run_id"])
                and rescan_selection_sha256(self._value["scope"], self._selection) == intent["selection_sha256"]
                and snapshot == header.configuration_snapshot())

    def _validate_original(self, pinned):
        """Require a previously reserved prepared header, never allocate implicitly."""
        if self.scope.header_sha256 is None:
            raise PhaseAuthorityError("prepared rescan header required")
        super()._validate_original(pinned)

    def _verify_source(self, protected):
        """Verify original protected inventory, scan reservation and published bytes."""
        document = self._header.document()
        intent, inventory = document["derived"], document["inventory"]
        source = intent["source_run_id"]
        same = source == inventory["run_id"]
        selected = {source: intent["source_header_sha256"],
                    inventory["run_id"]: intent["inventory_header_sha256"]}
        key = CheckpointKey(self.scope.deployment_id, source, "scan", "scan",
                            project_id=intent["project_id"], instance_id=intent["scanner_instance_id"])

        def authorize(header):
            """Allow only independently pinned original header reads."""
            return protected() and selected.get(header.run_id) == header.sha256

        result = verify_resume_evidence(self.identity, source,
            header_sha256=intent["source_header_sha256"], expected_keys=(key,),
            historical_headers={} if same else {inventory["run_id"]: intent["inventory_header_sha256"]},
            inventory_attempt_id=None if same else intent["inventory_attempt_id"],
            authorize_run=authorize, authorize_inventory=lambda header, _: authorize(header),
            authorize_generation=lambda header, _: authorize(header),
            integrity_verified=protected, quiescent=protected,
            validate_plugin_settings=self._validator, known_credentials=self._known)
        observed = result.inventory
        checkpoint, = (item for item in result.checkpoints if item.key == key)
        generation = GenerationIdentity(key.deployment_id, source, key.project_id, key.instance_id,
                                        intent["generation_id"])
        manifest, = (item for item in result.manifests if item.identity == generation)
        if (observed is None or (observed.run_id, observed.attempt_id, observed.sha256,
                observed.document()["header_sha256"]) != (inventory["run_id"],
                intent["inventory_attempt_id"], inventory["sha256"], intent["inventory_header_sha256"])
                or checkpoint.sha256 != intent["source_checkpoint_sha256"]
                or checkpoint.state not in ("success", "failed")
                or checkpoint.current["generation"]["generation_id"] != generation.generation_id
                or checkpoint.current["generation"]["manifest_sha256"] != manifest.sha256
                or checkpoint.current["scan_evidence"]["publication"] != "published"
                or manifest.sha256 != intent["manifest_sha256"]):
            raise PhaseAuthorityError("original rescan evidence differs")
        candidate, = (row for row in observed.document()["eligible"] if row["project_id"] == key.project_id)
        original = manifest.document()["source"]
        if ({field: original[field] for field in ("forge_instance_id", "native_id")} != candidate["source"]
                or original["revision"] != candidate["observation"]["revision"]
                or original["branch"] != candidate["observation"]["default_branch"]):
            raise PhaseAuthorityError("original rescan revision differs")
        return result, checkpoint, generation

    def _select_scan_inventory(self, key, scan):
        """Select original inventory from its own run, not the destination run."""
        self._source_evidence, self._source_checkpoint, self._source_generation = self._verify_source(self.current)
        self._inventory = self._source_evidence.inventory
        intent = self._header.document()["derived"]
        self._inventory_header = self._runs.load(self._inventory.run_id,
            expected_sha256=intent["inventory_header_sha256"], known_credentials=self._known)
        discovery_key = CheckpointKey(self.scope.deployment_id, self._inventory.run_id, "discovery", "phase")
        self._inventory_checkpoint = self._checkpoints.load(discovery_key, known_credentials=self._known)
        event, = (item for item in self._inventory_checkpoint.document()["history"]
                  if item["attempt_id"] == self._inventory.attempt_id and item["state"] in ("success", "failed"))
        if (self._inventory_checkpoint.sha256 != scan["discovery_checkpoint_sha256"]
                or self._inventory_checkpoint.header_sha256 != self._inventory_header.sha256
                or self._inventory_checkpoint.schema_version != 3
                or (self._source_evidence.header == self._inventory_header
                    and event != self._inventory_checkpoint.current)
                or event["discovery_evidence"]["publication"] != "published"
                or event["discovery_evidence"]["inventory_sha256"] != self._inventory.sha256
                or event["discovery_evidence"]["disposition"] != self._inventory.document()["disposition"]):
            raise PhaseAuthorityError("selected original discovery checkpoint differs")

    def _candidate_rows(self):
        """Restrict required work to the exact single project in prepared intent."""
        project = self._header.document()["derived"]["project_id"]
        row, = (row for row in self._inventory.document()["eligible"] if row["project_id"] == project)
        return {project: row}

    def _project_configuration(self, record, row):
        """Require current exact UUID configuration as well as the preparation pin."""
        effective = super()._project_configuration(record, row)
        snapshot = capture_configuration_snapshot(effective, base_directory=self._base_directory,
            validate_plugin_settings=self._validator, known_credentials=self._known)
        if snapshot.sha256 != self._header.document()["derived"]["project_configuration_sha256"]:
            raise PhaseAuthorityError("current rescan project snapshot differs")
        return effective

    def scan_inventory_current(self):
        """Reobserve selected records without acquiring nested coordination locks.

        Full original tree verification runs outside execution locks before and
        after the portfolio. Independent stable retention/writer supervision
        is required throughout all intervening guarded operations.
        """
        try:
            if not self.current():
                return False
            for header, checkpoint in ((self._source_evidence.header, self._source_checkpoint),
                                       (self._inventory_header, self._inventory_checkpoint)):
                if (self._runs._load_locked(header.run_id, known_credentials=self._known) != header
                        or self._checkpoints._read_locked(checkpoint.key, header,
                            known_credentials=self._known) != checkpoint):
                    return False
            return InventoryStore(self.identity, validate_plugin_settings=self._validator)._observe(
                self._inventory_header, self._inventory.attempt_id, self._known) == self._inventory
        except Exception:
            return False

    def authorize_scan_inventory(self, header, attempt_id):
        """Allow only this rescan's selected historical inventory reference."""
        return (header == self._inventory_header and attempt_id == self._inventory.attempt_id
                and self.scan_inventory_current())


@dataclass(frozen=True, slots=True, repr=False)
class RescanRuntimeResult:
    """Retain historical source evidence separately from new scan outcomes."""

    original: ResumeEvidence
    portfolio: ScanPortfolioResult

    @property
    def aggregation(self):
        """Return only the new scan obligation, not historical discovery success."""
        return self.portfolio.aggregation


class RescanRuntime(ScanRuntime):
    """Execute a prepared scan-only run once through existing governed scanning."""

    def __init__(self, *, base_directory: Path, **options):
        """Supply the actual current loader directory and ordinary scan collaborators."""
        self._base_directory = base_directory
        super().__init__(**options)

    def _make_authority(self, **options):
        """Compose only explicit prepared rescan authority."""
        return RescanAuthority(base_directory=self._base_directory, **options)

    def _verify_original(self, job):
        """Require independent stable original protection and reverify immutable source."""
        def protected():
            """Bind original and new generation to a fresh supervisor observation."""
            return self._shared() and self._supervised("rescan_original",
                project=job.generation.project_id, generation=job.generation,
                attempt=self._authority._source_checkpoint.current["attempt_id"],
                related=self._authority._source_generation)

        observed, checkpoint, generation = self._authority._verify_source(protected)
        if (observed != self._authority._source_evidence
                or checkpoint != self._authority._source_checkpoint
                or generation != self._authority._source_generation):
            raise ScanRuntimeError("original rescan evidence changed")

    def execute(self):
        """Execute one required new scan; retain original evidence and fail closed."""
        try:
            if self._started or not self._shared():
                raise ScanRuntimeError("explicit rescan unavailable")
            self._started = True
            project, = self._candidates
            job = self._jobs[project]
            self._verify_original(job)
            self._verify_prior(project)
            if self._prior[project] is not None:
                raise ScanRuntimeError("prepared rescan already attempted")
            candidate = self._candidates[project]
            owner = self._reader.read().by_id(project)
            work = ProjectWork(self._scope.deployment_id, project, self._source(project).source,
                               "scan", job.generation.scanner_instance_id, self._scope.run_id, True)
            if (self._inventory.document()["disposition"] != "complete"
                    and not (self._supervised("discovery_contained", attempt=self._inventory.attempt_id)
                             and self._discovery_independent(candidate))):
                raise ScanRuntimeError("original discovery independence unavailable")
            if _check(owner, work, current_configuration=self._configuration,
                      current_observation=self._observation,
                      authorize=lambda record, request, context, observed:
                      self._candidate(candidate, record, request, context, observed)).status is not EligibilityStatus.ALLOWED:
                raise ScanRuntimeError("required rescan scope unavailable")

            def verify_plan(header, expected, scans, baseline, workers, root):
                """Verify exact one-project new destination plan, never historical coverage."""
                return (self._shared() and header == self._header and expected == (project,)
                        and scans == self._scans and baseline == self._baseline
                        and workers == self._policy["workers"] and root == self._root
                        and self._checkpoint(project) is None)

            portfolio = execute_scan_portfolio(
                self._identity, run_id=self._scope.run_id, header_sha256=self._header.sha256,
                workspace_root=self._root, baseline=self._baseline, workers=self._policy["workers"],
                expected_projects=(project,), scans=self._scans, verify_plan=verify_plan,
                authorize=self._job_guard, integrity_verified=self._shared,
                independent=lambda *_: False,
                quiescent=lambda selected, workspace: self._attempt_protection("quiescent", selected, workspace),
                attempt_options=self._options, validate_plugin_settings=self._validator, known_credentials=self._known)
            for item in portfolio.projects:
                if item.outcome in (ProcessingOutcome.COMPLETE, ProcessingOutcome.LOCAL_PARTIAL,
                        ProcessingOutcome.LOCAL_FAILURE, ProcessingOutcome.AUTHORIZATION_DENIED) and item.checkpoint_sha256 is not None:
                    actual = self._checkpoint(project)
                    if actual is None or actual.sha256 != item.checkpoint_sha256:
                        raise ScanRuntimeError("returned rescan checkpoint differs")
                    self._verify_history(project, actual, workspace=item.workspace)
            self._verify_original(job)
            return RescanRuntimeResult(self._authority._source_evidence, portfolio)
        except Exception:
            raise ScanRuntimeError("explicit rescan rejected or unresolved; inspect exact durable state") from None
