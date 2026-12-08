"""Compose independently authorized original-inventory scanning under ADR-154."""

import os
from dataclasses import asdict, dataclass
from datetime import timedelta, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from noctis_lorica.adapters.megalinter_configuration import resolve_megalinter_settings
from noctis_lorica.adapters.megalinter_identity import DockerImageInspector, verify_scanner_identity
from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.checkout_selection import CheckoutAccess
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.consumer_evidence import _interval, _now, _time
from noctis_lorica.continuation import ProcessingOutcome
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.exact_scan import scan_exact_revision
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.generation_inspection import inspect_generation, _namespace
from noctis_lorica.generation_order import initialize_generation_order, lookup_scan_reservation, _ledger, _scope
from noctis_lorica.generation_publication import GenerationPublisher
from noctis_lorica.git_checkout import private_directory
from noctis_lorica.intelligence_provenance import (
    verify_admitted_intelligence, verify_manifest_intelligence,
)
from noctis_lorica.managed_discovery import DiscoveryResult, DiscoveryScanPlan, ManagedDiscovery
from noctis_lorica.observation_protocol import parse_observation_request, parse_observation_response
from noctis_lorica.outcome_aggregation import AggregationResult, WorkHistory, aggregate_outcomes
from noctis_lorica.phase_authority import PhaseAuthority, PhaseScope, _context
from noctis_lorica.project_configuration import validate_project_settings
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork
from noctis_lorica.project_inspection import load_project_settings
from noctis_lorica.project_registry import SourceBinding, SourceMetadata, _identifier
from noctis_lorica.record_publication import _directory_identity
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.registry_reader import JsonRegistryReader, _root, _child
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scanner_execution_identity import parse_execution_identity
from noctis_lorica.scan_evidence import published_evidence
from noctis_lorica.scan_manifest import GenerationIdentity, parse_manifest
from noctis_lorica.scan_portfolio import (
    PlannedScan, ProjectScanResult, ScanPortfolioResult, _history, execute_scan_portfolio,
)
from noctis_lorica.scan_workers import ScanJob
from noctis_lorica.source_reconciliation import SourceObservation
from noctis_lorica.scan_supervision import ProtectedScanSupervisor, ScanRuntimeError


@dataclass(frozen=True, slots=True, repr=False)
class ScanRuntimeResult:
    """Retain exact original discovery, plan, portfolio and combined outcome."""

    discovery: DiscoveryResult
    plan: DiscoveryScanPlan
    portfolio: ScanPortfolioResult
    aggregation: AggregationResult


class ScanRuntime:
    """Execute only a complete independently selected original scan portfolio.

    The external supervisor owns runtime/process containment, resource and
    deadline enforcement, retention and writer protection. The required
    supervision observer independently obtains actual current observations;
    no unconditional default, self-issued evidence or inference from exit
    status is permitted. The observer is bounded, local and thread-safe.
    """

    def __init__(self, *, scope: PhaseScope, authority_path: Path, authority_sha256: str,
                 evidence_directory: Path, identity, current_deployment, current_project,
                 validate_plugin_settings, environment, supervision, clock=_now,
                 known_credentials=()):
        """Select exact original protected evidence without executing a phase.

        :param scope: Independently selected original scan scope.
        :param authority_path: Explicit independently protected authority file.
        :param authority_sha256: Independently retained authority byte digest.
        :param evidence_directory: Protected independent issuer observations.
        :param identity: Independently observed storage identity.
        :param current_deployment: Trusted resolved current deployment loader.
        :param current_project: Trusted actual UUID settings resolver.
        :param validate_plugin_settings: Trusted integration schema validator.
        :param environment: Explicit live keyed credential mapping.
        :param supervision: Trusted independent local current observation port.
        :param clock: Trusted aware UTC clock.
        :param known_credentials: Explicit already-known disclosure values.
        """
        try:
            if type(scope) is not PhaseScope or scope.phase != "scan" or not callable(supervision):
                raise ScanRuntimeError("independent scan selection required")
            self._authority = self._make_authority(
                scope=scope, authority_path=authority_path, authority_sha256=authority_sha256,
                evidence_directory=evidence_directory, identity=identity,
                current_deployment=current_deployment, current_project=current_project,
                validate_plugin_settings=validate_plugin_settings, environment=environment,
                clock=clock, known_credentials=known_credentials)
            self._scope, self._identity, self._pin = scope, identity, authority_sha256
            self._validator, self._clock, self._known = validate_plugin_settings, clock, known_credentials
            self._deployment, self._supervision = current_deployment, supervision
            self._document = self._authority.document()
            self._selection = self._document["selection"]
            self._policy = self._selection["scan"]
            if ("prepared_intelligence" in self._policy
                    and type(supervision) is not ProtectedScanSupervisor):
                raise ScanRuntimeError("prepared scanner requires protected local supervision transport")
            self._authority_path, self._evidence_directory = authority_path, evidence_directory
            self._execution_identity = parse_execution_identity(self._policy["execution_identity"])
            self._header, self._inventory = self._authority.header, self._authority.inventory
            self._rows = {row["project_id"]: row for row in self._policy["projects"]}
            self._candidates = self._authority._candidate_rows()
            self._reader = JsonRegistryReader(identity, registry_id=scope.registry_id)
            self._writer = JsonRegistryWriter(identity, registry_id=scope.registry_id, timeout_seconds=30)
            self._store = CheckpointStore(identity, validate_plugin_settings=self._validator)
            self._publisher = GenerationPublisher(identity)
            self._root = Path(self._policy["workspace_root"])
            if isinstance(supervision, ProtectedScanSupervisor) and any(
                    supervision.directory.is_relative_to(path) or path.is_relative_to(supervision.directory)
                    for path in (identity.root, self._root, Path(self._selection["control_directory"]))):
                raise ScanRuntimeError("supervisor observations overlap runtime roots")
            self._prior = {project: self._checkpoint(project) for project in self._rows}
            if any((None if prior is None else prior.sha256) != self._rows[project]["checkpoint_sha256"]
                   for project, prior in self._prior.items()):
                raise ScanRuntimeError("original scan checkpoint changed")
            self._baseline = resolve_megalinter_settings(
                EffectiveConfiguration(self._deployment(), None, None),
                instance_id=self._policy["scanner_instance_id"], plugin_id=self._policy["plugin_id"])
            self._identities = {project: self._authority.scanner_identity(project)
                                for project, row in self._rows.items() if row["disposition"] == "scan"}
            self._jobs = {project: ScanJob(self._generation(project, self._rows[project]["generation_id"]), selected.selected)
                          for project, selected in self._identities.items()}
            self._scans = tuple(PlannedScan(self._jobs[project], self._rows[project]["checkpoint_sha256"],
                                           tuple(self._rows[project]["expected_analyzers"]))
                                for project in self._candidates if project in self._jobs)
            self._workspaces, self._grants, self._times = {}, {}, {}
            self._lock, self._started = Lock(), False
        except Exception:
            raise ScanRuntimeError("independent scan runtime selection rejected") from None

    def _make_authority(self, **options):
        """Compose ordinary phase authority without admitting derived runs."""
        return PhaseAuthority(**options)

    def _timestamp(self):
        """Return the trusted canonical UTC checkpoint timestamp."""
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ScanRuntimeError("invalid scan clock")
        return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def _supervised(self, claim, *, project=None, generation=None, attempt=None, workspace=None, related=None):
        """Validate an independently obtained exact current supervisor observation.

        The external supervisor must withdraw or refresh observations when
        actual conditions change. Query construction never produces evidence.
        """
        try:
            if not self._authority.current():
                return False
            query = {"authority_sha256": self._pin, "scope": asdict(self._scope),
                     "supervisor_id": self._document["supervisor_id"], "claim": claim,
                     "project_id": project, "generation": None if generation is None else asdict(generation),
                     "attempt_id": attempt, "workspace": None if workspace is None else str(workspace.directory),
                     "related_generation": None if related is None else asdict(related),
                     "execution_identity": (asdict(self._execution_identity)
                                            if claim == "execution_identity" else None)}
            proof = self._supervision(_decode(_canonical(query)))
            guard_nonsecret_json(proof, known_credentials=self._known)
            if (type(proof) is not dict or set(proof) != {"schema_version", "query", "record_id",
                    "observed_at", "expires_at", "established"}
                    or type(proof["schema_version"]) is not int or proof["schema_version"] != 1
                    or _canonical(proof["query"]) != _canonical(query) or proof["established"] is not True):
                return False
            _identifier(proof["record_id"])
            start, end = _interval(proof["observed_at"], proof["expires_at"], self._clock())
            return (end <= _time(self._document["expires_at"]) and end - start <= timedelta(minutes=5)
                    and self._authority.current())
        except Exception:
            return False

    def _shared(self):
        """Reobserve exact original inventory and independent current run protection."""
        return (self._authority.scan_inventory_current()
                and self._supervised("run_protection", attempt=self._policy["inventory_attempt_id"]))

    def _key(self, project):
        """Derive the exact original per-project scan checkpoint identity."""
        return CheckpointKey(self._scope.deployment_id, self._scope.run_id, "scan", "scan",
                             project_id=project, instance_id=self._policy["scanner_instance_id"])

    def _generation(self, project, generation):
        """Derive a selected exact original generation identity."""
        return GenerationIdentity(self._scope.deployment_id, self._scope.run_id, project,
                                  self._policy["scanner_instance_id"], generation)

    def _checkpoint(self, project):
        """Observe selected checkpoint without nested lock acquisition."""
        return self._store._read_locked(self._key(project), self._header,
                                        known_credentials=self._known, allow_absent=True)

    def _source(self, project):
        """Reconstruct only the exact original admitted source and access contexts."""
        row = self._candidates[project]
        observed = row["observation"]
        revision = observed["revision"]
        return ConsolidatedSource(
            SourceBinding(**row["source"]), SourceMetadata(observed["namespace"], observed["name"], observed["archived"]),
            observed["clone_url"], observed["default_branch"], observed["source_state"],
            revision["algorithm"], revision["oid"], observed["fork"], observed["private"],
            tuple(_context(self._scope.deployment_id, ref, ref["request_id"]) for ref in row["access"]))

    def _effective(self, record):
        """Require exact current owner, UUID settings, and independently pinned effective policy."""
        project = record.project_id
        if (self._reader.read().by_id(project) != record or record.source != self._source(project).source
                or not self._authority.current()):
            raise ScanRuntimeError("current scan project differs")
        row = self._rows[project]
        settings = load_project_settings(self._identity, record)
        validate_project_settings(settings, deployment=self._deployment(), expected_project_id=project)
        effective = self._authority._project_configuration(record, row)
        if (load_project_settings(self._identity, record) != settings
                or effective.preferred_name != settings["overrides"].get("preferred_name")):
            raise ScanRuntimeError("current scan project settings changed")
        return effective

    def _configuration(self, record):
        """Obtain independently corroborated current forge and scanner policy."""
        return ForgeConfiguration(self._effective(record).settings, validate_plugin_settings=self._validator)

    def _observation(self, record):
        """Recheck original source evidence and select no unobserved reference."""
        project = record.project_id
        source = self._source(project)
        if record.metadata != source.metadata:
            raise ScanRuntimeError("current original source metadata differs")
        row = self._rows[project]
        configuration = self._configuration(record)
        refs = self._candidates[project]["access"] if row["access"] is None else [row["access"]]
        contexts = []
        for ref in refs:
            context = _context(self._scope.deployment_id, ref, ref["request_id"])
            try:
                _, account = configuration.select(context)
                if account["credential_id"] != ref["credential_id"]:
                    continue
            except ApplicationError:
                continue
            policy = evaluate_repository_scope(configuration, context, source=source.source,
                                               metadata=source.metadata, fork=source.fork, private=source.private)
            if policy not in (RepositoryPolicyDecision.SCOPE_DENIED, RepositoryPolicyDecision.INVALID_OBSERVATION):
                contexts.append((policy, context))
        if not contexts:
            raise ScanRuntimeError("original current source reference unavailable")
        context = next((c for policy, c in contexts if policy is RepositoryPolicyDecision.ALLOWED), contexts[0][1])
        return context, SourceObservation(source.source, source.metadata, source.clone_url,
                                          source.default_branch, source.fork, source.private)

    def _candidate(self, candidate, owner, work, context, observed):
        """Authorize planning only for independently selected exact admitted work."""
        try:
            project = owner.project_id
            row = self._rows[project]
            return (self._shared() and candidate == self._candidates[project]
                    and _hash(_canonical(candidate)) == row["candidate_sha256"]
                    and work.source == owner.source and work.instance_id == self._policy["scanner_instance_id"]
                    and work.operation == "scan" and (context, observed) == self._observation(owner)
                    and row["disposition"] in ("scan", "complete")
                    and self._supervised("candidate", project=project,
                        generation=self._jobs[project].generation if project in self._jobs else None))
        except Exception:
            return False

    def _discovery_independent(self, candidate):
        """Require external independence from incomplete original discovery."""
        project = candidate["project_id"]
        return (candidate == self._candidates[project] and self._supervised(
            "discovery_independence", project=project, attempt=self._policy["inventory_attempt_id"],
            generation=self._jobs[project].generation if project in self._jobs else None))

    def _source_document(self, project):
        """Project the actual original revision and source identity into manifest provenance."""
        source = self._source(project)
        return dict(asdict(source.source), namespace=source.metadata.namespace, name=source.metadata.name,
                    branch=source.default_branch, revision=source.observation()["revision"])

    def _plugin_document(self):
        """Return the exact originally installed scanner content fingerprint."""
        row = next(row for row in self._header.document()["plugins"]["snapshot"]["instances"]
                   if row["instance_id"] == self._policy["scanner_instance_id"])
        return {key: row[key] for key in ("plugin_id", "version", "contract_version",
                                        "manifest_sha256", "executable_sha256")}

    def _events(self, checkpoint):
        """Select the last validated event of each distinct durable attempt."""
        if checkpoint is None:
            return ()
        events = {}
        for event in checkpoint.document()["history"]:
            if event["attempt_id"] is not None:
                events[event["attempt_id"]] = event
        return tuple(events.values())

    def _verify_history(self, project, checkpoint, *, workspace=None):
        """Reverify original reservation and complete terminal generation evidence.

        Inspect only this selected scanner/project; do not invoke a whole-run
        verifier that would traverse unrelated consumer checkpoints.
        """
        if checkpoint is None:
            return ()
        if checkpoint.schema_version != 2 or checkpoint.key != self._key(project):
            raise ScanRuntimeError("original managed scan history required")
        published = []
        for event in self._events(checkpoint):
            generation = self._generation(project, event["generation"]["generation_id"])
            attempt = event["attempt_id"]
            _, reservation = lookup_scan_reservation(self._identity, generation)
            if reservation != {"key": asdict(checkpoint.key), "generation_id": generation.generation_id,
                               "attempt_id": attempt}:
                raise ScanRuntimeError("original generation reservation differs")
            def protected():
                """Require independent current historical or actual-attempt protection."""
                active = workspace is not None and generation == self._jobs[project].generation
                return self._shared() and self._supervised(
                    "quiescent" if active else "historical", project=project, generation=generation,
                    attempt=attempt, workspace=workspace if active else None)
            evidence = event["scan_evidence"]
            if evidence["publication"] == "unresolved":
                raise ScanRuntimeError("unresolved original scan effect")
            if evidence["publication"] == "no_effect":
                namespace = self._publisher.reconcile(generation, staging_id=attempt,
                                                        authorized=protected, quiescent=protected)
                if namespace.stage_present or namespace.generation_present or namespace.quarantine_present:
                    raise ScanRuntimeError("recorded no-effect namespace differs")
                continue
            digest = event["generation"]["manifest_sha256"]
            with self._publisher.lock(generation):
                manifest, observed, canonical = inspect_generation(
                    self._identity, project, self._scope.run_id, generation.generation_id,
                    expected_sha256=digest, quiescent=protected)
                manifest = parse_manifest(manifest.record, known_credentials=self._known)
                verify_manifest_intelligence(self._header, manifest)
                if (manifest.identity != generation or observed != digest or not canonical
                        or manifest.document()["source"] != self._source_document(project)
                        or manifest.document()["plugin"] != self._plugin_document()
                        or published_evidence(manifest) != evidence):
                    raise ScanRuntimeError("original scan provenance or coverage differs")
                if workspace is not None and generation == self._jobs[project].generation:
                    selected = self._identities[project]
                    document = manifest.document()
                    if (document["schema_version"] != 2
                            or document["execution_identity"] != asdict(self._execution_identity)
                            or document["tool"]["image_digest"] != selected.manifest_image_digest
                            or document["configuration"]["sha256"] != selected.configuration_sha256
                            or evidence["expected_analyzers"] != self._rows[project]["expected_analyzers"]):
                        raise ScanRuntimeError(
                            "selected scan identity, image, YAML or analyzer provenance differs"
                        )
            published.append(generation.generation_id)
        if self._checkpoint(project) != checkpoint or not self._shared():
            raise ScanRuntimeError("scan history changed")
        return tuple(published)

    def _verify_prior(self, project):
        """Confirm selected disposition and exact known history before execution."""
        row, prior = self._rows[project], self._prior[project]
        if self._checkpoint(project) != prior:
            raise ScanRuntimeError("selected prior checkpoint changed")
        disposition = row["disposition"]
        if disposition == "blocked":
            return
        if disposition == "excluded":
            if prior is not None and (prior.schema_version != 2 or prior.state not in ("pending", "skipped")
                                      or self._events(prior)):
                raise ScanRuntimeError("exclusion would erase prior required work")
            return
        if disposition == "complete":
            if prior is None or prior.state != "success":
                raise ScanRuntimeError("confirmed complete scan missing")
            self._verify_history(project, prior)
            return
        if prior is not None and (prior.schema_version != 2 or prior.state not in ("pending", "failed")):
            raise ScanRuntimeError("unresolved or terminal scan cannot restart")
        if prior is not None and prior.state == "failed" and (
                row["retry_audit_id"] is None or prior.current["scan_evidence"]["publication"] != "no_effect"):
            raise ScanRuntimeError("explicit known-no-effect retry required")
        self._verify_history(project, prior)

    def _checkpoint_for_job(self, job):
        """Observe only the selected prior or this invocation's exact new attempt."""
        project = job.generation.project_id
        prior, actual = self._prior[project], self._checkpoint(project)
        if actual == prior:
            return actual
        if actual is None or actual.schema_version != 2 or project not in self._workspaces:
            raise ScanRuntimeError("unexpected scan checkpoint state")
        history = actual.document()["history"]
        if prior is None:
            if history[0]["state"] != "pending" or self._rows[project]["initialize"]["checkpoint"] is None:
                raise ScanRuntimeError("unexpected checkpoint creation")
            suffix = history[1:]
        else:
            prefix = prior.document()["history"]
            if history[:len(prefix)] != prefix:
                raise ScanRuntimeError("selected prior checkpoint history differs")
            suffix = history[len(prefix):]
        if suffix:
            first = suffix[0]
            if (len(suffix) > 3 or first["state"] != "running" or first["reason"] != "started"
                    or any(event["attempt_id"] != first["attempt_id"]
                           or event["generation"]["generation_id"] != job.generation.generation_id
                           or event["scan_evidence"]["expected_analyzers"] != self._rows[project]["expected_analyzers"]
                           for event in suffix)
                    or len(suffix) == 3 and suffix[1]["reason"] != "prepared"
                    or actual.state not in ("running", "success", "failed")):
                raise ScanRuntimeError("unexpected selected attempt history")
            _, ledger = _ledger(self._identity, project, job.generation.scanner_instance_id)
            reservation = {"key": asdict(actual.key), "generation_id": job.generation.generation_id,
                           "attempt_id": first["attempt_id"]}
            if ledger["reservations"].count(reservation) != 1:
                raise ScanRuntimeError("selected attempt reservation differs")
        return actual

    def _job_guard(self, job):
        """Recheck exact job, actual current policy, image declaration and local intent."""
        try:
            project = job.generation.project_id
            if (not self._shared() or self._jobs.get(project) != job
                    or self._authority.scanner_identity(project) != self._identities[project]):
                return False
            owner = self._reader.read().by_id(project)
            if owner is None or owner.lifecycle != "active" or owner.initialization_state == "pending":
                return False
            context, observed = self._observation(owner)
            configuration = self._configuration(owner)
            return (configuration.permits_instance(job.generation.scanner_instance_id, kind="scanner")
                    and evaluate_repository_scope(configuration, context, source=observed.source,
                        metadata=observed.metadata, fork=observed.fork, private=observed.private)
                        is RepositoryPolicyDecision.ALLOWED
                    and self._supervised("admission", project=project, generation=job.generation)
                    and (self._checkpoint_for_job(job) is not None
                         or self._prior[project] is None))
        except Exception:
            return False

    def _attempt_protection(self, claim, job, workspace, *, running=False):
        """Require independent actual-attempt evidence, not a subprocess outcome."""
        try:
            project = job.generation.project_id
            if not self._job_guard(job) or workspace is None or self._workspaces.get(project) != workspace:
                return False
            for path in (workspace.root, workspace.directory, workspace.source, workspace.output):
                private_directory(path)
            cp = self._checkpoint_for_job(job)
            attempt = None
            if cp is not None and cp != self._prior[project] and cp.current["generation"] is not None:
                attempt = cp.current["attempt_id"]
            if running and (attempt is None or cp.state != "running" or cp.current["reason"] != "started"):
                return False
            return self._supervised(claim, project=project, generation=job.generation,
                                    attempt=attempt, workspace=workspace)
        except Exception:
            return False

    def _inspect_image(self, job):
        """Actually inspect the selected pinned local image; never resolve its tag."""
        project = job.generation.project_id
        if not self._job_guard(job):
            raise ScanRuntimeError("scan image authority unavailable")
        runtime = self._policy["runtime"]
        inspector = DockerImageInspector(*(Path(runtime[key]) for key in ("executable", "socket", "config_directory")))
        verify_scanner_identity(self._identities[project], self._effective(self._reader.read().by_id(project)),
                                inspect=inspector)
        if not self._job_guard(job):
            raise ScanRuntimeError("scan image authority changed")

    def _initialize_report_parent(self, job, published):
        """Create only an explicitly authorized absent report-run parent under its lock."""
        generation = job.generation
        project, run = generation.project_id, generation.run_id
        audit = self._rows[project]["initialize"]["report_parent"]
        with self._publisher.lock(generation):
            if not self._job_guard(job):
                raise ScanRuntimeError("report parent authority unavailable")
            with _root(self._identity) as root, _child(root, "reports", self._identity) as reports:
                reports_id = _directory_identity(reports, self._identity.device)
                try:
                    os.stat(project, dir_fd=reports, follow_symlinks=False)
                except FileNotFoundError:
                    if audit is None or self._events(self._prior[project]):
                        raise ScanRuntimeError("missing established report project parent")
                    os.mkdir(project, mode=0o700, dir_fd=reports)
                    os.fsync(reports)
                with _child(reports, project, self._identity) as directory:
                    project_id = _directory_identity(directory, self._identity.device)
                    try:
                        os.stat(run, dir_fd=directory, follow_symlinks=False)
                    except FileNotFoundError:
                        if audit is None or self._events(self._prior[project]) or not self._job_guard(job):
                            raise ScanRuntimeError("missing established report run parent")
                        os.mkdir(run, mode=0o700, dir_fd=directory)
                        os.fsync(directory)
                    else:
                        if audit is not None:
                            raise ScanRuntimeError("report run parent already exists")
                    with _child(directory, run, self._identity) as parent:
                        run_id = _directory_identity(parent, self._identity.device)
                        if set(_namespace(parent, self._identity, ("reports", project, run))) != set(published):
                            raise ScanRuntimeError("report run contains unselected or uncertain effects")
                        os.fsync(parent)
                    with _root(self._identity) as fresh_root, _child(fresh_root, "reports", self._identity) as fresh_reports:
                        with _child(fresh_reports, project, self._identity) as fresh_project:
                            with _child(fresh_project, run, self._identity) as fresh_run:
                                if (_directory_identity(fresh_reports, self._identity.device) != reports_id
                                        or _directory_identity(fresh_project, self._identity.device) != project_id
                                        or _directory_identity(fresh_run, self._identity.device) != run_id
                                        or set(_namespace(fresh_run, self._identity, ("reports", project, run))) != set(published)):
                                    raise ScanRuntimeError("report parent identity changed")
            if not self._job_guard(job):
                raise ScanRuntimeError("report parent authority withdrawn")

    def _initialize(self, job):
        """Corroborate prior history and initialize only separately audited new state."""
        project = job.generation.project_id
        row, prior = self._rows[project], self._prior[project]
        if not self._job_guard(job) or self._checkpoint(project) != prior:
            raise ScanRuntimeError("selected scan prior changed")
        self._authority._initialization(row, prior)
        published = self._verify_history(project, prior)
        self._inspect_image(job)
        scope = _scope(self._identity, project, job.generation.scanner_instance_id)
        if row["initialize"]["ordering"] is not None:
            if self._events(prior):
                raise ScanRuntimeError("prior scan history forbids new order ledger")
            initialize_generation_order(self._identity, project, job.generation.scanner_instance_id,
                authorize_empty=lambda selected: selected == tuple(scope) and self._job_guard(job)
                    and self._checkpoint(project) == prior)
        _, ledger = _ledger(self._identity, project, job.generation.scanner_instance_id)
        expected = [{"key": asdict(self._key(project)), "generation_id": event["generation"]["generation_id"],
                     "attempt_id": event["attempt_id"]} for event in self._events(prior)]
        if [item for item in ledger["reservations"] if item["key"]["run_id"] == self._scope.run_id] != expected:
            raise ScanRuntimeError("unexplained prior scan order reservation")
        self._initialize_report_parent(job, published)

    def _checkout(self, job, workspace, owner, work, context, observed, request, reference):
        """Bind the actual checkout grant to current exact supervision and selected workspace."""
        try:
            if (not self._attempt_protection("active", job, workspace, running=True)
                    or request["parameters"]["workspace"] != str(workspace.source)
                    or work.project_id != job.generation.project_id or work.required is not True):
                return None
            grant = self._authority.authorize_checkout(owner, work, context, observed, request, reference)
            if grant is not None:
                with self._lock:
                    self._grants[grant.context] = (job, workspace)
            return grant
        except Exception:
            return None

    def resolve(self, credential_id, *, context):
        """Resolve only the actual selected checkout through the single-use phase grant."""
        with self._lock:
            selection = self._grants.pop(context, None)
        if selection is None:
            return None
        job, workspace = selection
        if not self._attempt_protection("active", job, workspace, running=True):
            return None
        value = self._authority.resolve(credential_id, context=context)
        return value if self._attempt_protection("active", job, workspace, running=True) else None

    def _offline_handoff(self, job, workspace):
        """Bind the exact independently selected actual started checkpoint attempt."""
        if "prepared_intelligence" not in self._policy:
            return None
        checkpoint = self._checkpoint_for_job(job)
        if (type(self._supervision) is not ProtectedScanSupervisor
                or self._workspaces.get(job.generation.project_id) != workspace
                or checkpoint is None or checkpoint.state != "running"
                or checkpoint.current["reason"] != "started"
                or checkpoint.current["generation"]["generation_id"] != job.generation.generation_id):
            raise ScanRuntimeError("prepared scanner requires exact started attempt")
        return {"schema_version": 1, "scope": asdict(self._scope),
                "authority_path": str(self._authority_path), "authority_sha256": self._pin,
                "evidence_directory": str(self._evidence_directory),
                "supervision_directory": str(self._supervision.directory),
                "attempt_id": checkpoint.current["attempt_id"]}

    def _scan_request(self, job, workspace, owner, work, context, request):
        """Verify complete actual credential-free scanner envelope and current intent."""
        try:
            project = job.generation.project_id
            if (not self._attempt_protection("active", job, workspace, running=True)
                    or not self._attempt_protection("execution_identity", job, workspace, running=True)
                    or self._reader.read().by_id(project) != owner or work.project_id != project
                    or work.source != owner.source or work.operation != "scan"
                    or work.deployment_id != self._scope.deployment_id or work.required is not True
                    or work.instance_id != job.generation.scanner_instance_id
                    or context.operation != "scan" or context.kind != "scanner"
                    or context.project_id != project or context.generation_id != job.generation.generation_id
                    or context.deployment_id != self._scope.deployment_id
                    or context.instance_id != work.instance_id or context.request_id != work.request_id):
                return False
            effective = self._effective(owner)
            selected = self._identities[project]
            instance = next(item for item in effective.settings["instances"] if item["id"] == work.instance_id)
            registration = self._authority.registry.select(work.instance_id, kind="scanner",
                required_capabilities=tuple(instance["required_capabilities"]))
            self._authority.pinned.verify(registration, deployment_id=self._scope.deployment_id)
            expected = {"contract_version": registration.registration.manifest.contract_version,
                        "request_id": work.request_id, "instance_id": work.instance_id, "operation": "scan",
                        "configuration": {"policy": instance["configuration"],
                            "repository_digest": selected.repository_digest, "local_image_id": selected.local_image_id,
                            "declared_version": selected.declared_version, "runtime": self._policy["runtime"],
                            "storage_root": str(self._identity.root), "workspace_root": str(self._root),
                            "excluded_roots": effective.settings["plugins"]["excluded_roots"],
                            "timeout_seconds": job.selected.timeout_seconds},
                        "parameters": {"project_id": project, "generation_id": job.generation.generation_id,
                            "revision": self._source(project).observation()["revision"],
                            "source_workspace": str(workspace.source), "output_root": str(workspace.output),
                            "configuration_digest": selected.configuration_sha256,
                            "expected_analyzers": self._rows[project]["expected_analyzers"]}}
            handoff = self._offline_handoff(job, workspace)
            if handoff is not None:
                expected["configuration"]["offline_handoff"] = handoff
            guard_nonsecret_json(request, known_credentials=self._known)
            return _canonical(request) == _canonical(expected)
        except Exception:
            return False

    def _execute(self, job, workspace):
        """Invoke the actual exact-revision checkout/scanner composition once."""
        project = job.generation.project_id
        if not self._attempt_protection("active", job, workspace, running=True):
            raise ScanRuntimeError("actual scan attempt authority unavailable")
        if not self._attempt_protection("execution_identity", job, workspace, running=True):
            raise ScanRuntimeError("scanner execution identity mapping unavailable")
        self._inspect_image(job)
        source, row = self._source(project), self._rows[project]
        reference = row["access"]
        checkout_id, scan_id = "checkout-" + str(uuid4()), "scan-" + str(uuid4())
        context = _context(self._scope.deployment_id, reference, checkout_id, native=source.source.native_id)
        access = CheckoutAccess(context, reference["credential_id"])
        checkout = ProjectWork(self._scope.deployment_id, project, source.source, "checkout",
                               context.instance_id, checkout_id, True)
        scan = ProjectWork(self._scope.deployment_id, project, source.source, "scan",
                           job.generation.scanner_instance_id, scan_id, True)
        self._times[project] = (self._timestamp(), None)
        result = scan_exact_revision(
            self._writer, job, workspace, checkout, scan, source, access,
            scanner_identity=self._identities[project], current_effective=self._effective,
            current_observation=self._observation,
            authorize_checkout=lambda *args: self._checkout(job, workspace, *args),
            authorize_scan=lambda owner, work, original, observed, actual, selected, request:
                selected == job and (original, observed) == self._observation(owner)
                and self._scan_request(job, workspace, owner, work, actual, request),
            authorize_launch=lambda owner, work, actual, selected, request:
                selected == job and self._scan_request(job, workspace, owner, work, actual, request),
            validate_plugin_settings=self._validator, registry=self._authority.registry,
            run_identity=self._authority.pinned, provider=self, runtime=self._policy["runtime"],
            expected_analyzers=tuple(row["expected_analyzers"]),
            working_directory=Path(self._selection["control_directory"]),
            checkout_environment=dict(self._selection["nonsecret"]),
            scanner_environment=dict(self._selection["nonsecret"]),
            offline_handoff=self._offline_handoff(job, workspace))
        self._times[project] = (self._times[project][0], self._timestamp())
        if not self._attempt_protection("quiescent", job, workspace):
            raise ScanRuntimeError("former scan writers not independently quiescent")
        self._inspect_image(job)
        return result

    def _provenance(self, attempt):
        """Build exact manifest provenance from pinned identity and actual correlated response."""
        job, workspace = attempt.job, attempt.workspace
        project = job.generation.project_id
        if not self._attempt_protection("quiescent", job, workspace):
            raise ScanRuntimeError("scan provenance protection unavailable")
        selected = self._identities[project]
        request = parse_observation_request(attempt.request)
        if request["parameters"]["revision"] != self._source_document(project)["revision"]:
            raise ScanRuntimeError("scan provenance revision differs")
        response = None if attempt.response is None else parse_observation_response(attempt.response, request=attempt.request)
        result = None if response is None else response["result"]
        tool = {"name": "MegaLinter", "version": None, "image_digest": selected.manifest_image_digest}
        if result is not None:
            tool = result["tool"]
            if tool["name"] != "MegaLinter" or tool["image_digest"] != selected.manifest_image_digest:
                raise ScanRuntimeError("actual scan tool identity differs")
        started, finished = self._times[project]
        return {"source": self._source_document(project), "plugin": self._plugin_document(), "tool": tool,
                "execution_identity": asdict(self._execution_identity),
                "configuration": {"identity": job.generation.scanner_instance_id + "-central-yaml",
                                  "sha256": selected.configuration_sha256},
                "scope": {"include": [], "exclude": [], "expected_analyzers": self._rows[project]["expected_analyzers"]},
                "started_at": started, "finished_at": finished}

    def _options(self, job, workspace):
        """Bind one fresh worker workspace and its governed managed-scan collaborators."""
        project = job.generation.project_id
        with self._lock:
            if project in self._workspaces:
                raise ScanRuntimeError("scan workspace already selected")
            self._workspaces[project] = workspace
        selected = self._identities[project]
        profile = selected.selected.settings.prepared_intelligence
        if profile is not None:
            effective = self._effective(self._reader.read().by_id(project))
            verify_admitted_intelligence(profile, expected_analyzers=self._rows[project]["expected_analyzers"],
                local_image_id=selected.local_image_id,
                excluded_roots=(self._identity.root, self._root, selected.selected.central_yaml,
                    self._selection["control_directory"], self._authority_path, self._evidence_directory,
                    self._supervision.directory, *self._policy["runtime"].values(),
                    *effective.settings["plugins"]["excluded_roots"]),
                clock=self._clock, protected=lambda: self._job_guard(job), known_credentials=self._known)
        self._initialize(job)
        return {"timestamp": self._timestamp, "execute": self._execute, "provenance": self._provenance,
                "clock": self._clock,
                "contained": lambda: self._attempt_protection("contained", job, workspace),
                "no_effect": lambda: self._attempt_protection("no_effect", job, workspace),
                "retry_authorized": lambda: self._rows[project]["retry_audit_id"] is not None
                    and self._checkpoint(project) == self._prior[project] and self._job_guard(job)}

    def execute(self):
        """Verify original inventory, run bounded selected scans and aggregate exact outcomes."""
        try:
            if self._started or not self._shared():
                raise ScanRuntimeError("independent scan execution unavailable")
            self._started = True
            for project in self._candidates:
                self._verify_prior(project)
            manager = ManagedDiscovery(
                self._identity, run_id=self._scope.run_id, header_sha256=self._header.sha256,
                authorize=self._authority.authorize_scan_inventory, integrity_verified=self._shared,
                quiescent=self._shared, contained=lambda: self._shared() and self._supervised(
                    "discovery_contained", attempt=self._policy["inventory_attempt_id"]),
                validate_plugin_settings=self._validator, known_credentials=self._known)
            discovery = manager.resume(checkpoint_sha256=self._policy["discovery_checkpoint_sha256"],
                attempt_id=self._policy["inventory_attempt_id"], inventory_sha256=self._policy["inventory_sha256"])
            plan = manager.plan_scans(discovery, scanner_instance_id=self._policy["scanner_instance_id"],
                registry_id=self._scope.registry_id, current_configuration=self._configuration,
                current_observation=self._observation, authorize_candidate=self._candidate,
                independent=self._discovery_independent)
            expected_status = {"scan": EligibilityStatus.ALLOWED, "complete": EligibilityStatus.ALLOWED,
                               "excluded": EligibilityStatus.EXCLUDED, "blocked": EligibilityStatus.DENIED}
            if (tuple(item.document() for item in plan.candidates) != tuple(self._candidates.values())
                    or any(item.status is not expected_status[self._rows[item.document()["project_id"]]["disposition"]]
                           for item in plan.candidates)):
                raise ScanRuntimeError("current original scan disposition differs")
            def verify_plan(header, expected, scans, baseline, workers, root):
                """Compare complete original planning and exact executable selection."""
                return (self._shared() and header == self._header and expected == plan.required_projects
                        and scans == self._scans and baseline == self._baseline
                        and workers == self._policy["workers"] and root == self._root
                        and all(self._checkpoint(project) == prior for project, prior in self._prior.items()))
            portfolio = execute_scan_portfolio(
                self._identity, run_id=self._scope.run_id, header_sha256=self._header.sha256,
                workspace_root=self._root, baseline=self._baseline, workers=self._policy["workers"],
                expected_projects=plan.required_projects, scans=self._scans, verify_plan=verify_plan,
                authorize=self._job_guard, integrity_verified=self._shared,
                independent=lambda job, failed: self._supervised("independent", project=job.generation.project_id,
                    generation=job.generation, related=failed.generation),
                quiescent=lambda job, workspace: self._attempt_protection("quiescent", job, workspace),
                attempt_options=self._options, validate_plugin_settings=self._validator, known_credentials=self._known)
            observed = {item.project_id: item for item in portfolio.projects}
            histories = {unit.expected.key: unit.history for unit in portfolio.aggregation.units if unit.history is not None}
            for unit in portfolio.aggregation.units:
                project = unit.expected.key.unit_id
                if project not in self._rows:
                    continue
                if self._rows[project]["disposition"] == "complete":
                    prior = self._prior[project]
                    self._verify_prior(project)
                    histories[unit.expected.key] = WorkHistory(unit.expected.key, _history(prior))
                    observed[project] = ProjectScanResult(project, prior.current["generation"]["generation_id"],
                        None, prior.key, prior.sha256, ProcessingOutcome.COMPLETE, "original_confirmed")
                elif project in observed and observed[project].outcome in (
                        ProcessingOutcome.COMPLETE, ProcessingOutcome.LOCAL_PARTIAL, ProcessingOutcome.LOCAL_FAILURE,
                        ProcessingOutcome.AUTHORIZATION_DENIED) and observed[project].checkpoint_sha256 is not None:
                    actual = self._checkpoint(project)
                    if actual is None or actual.sha256 != observed[project].checkpoint_sha256:
                        raise ScanRuntimeError("returned scan checkpoint differs")
                    self._verify_history(project, actual, workspace=observed[project].workspace)
            aggregate = aggregate_outcomes(deployment_id=self._scope.deployment_id, run_id=self._scope.run_id,
                expected=tuple(unit.expected for unit in portfolio.aggregation.units),
                histories=tuple(histories.values()), plan_verified=portfolio.aggregation.plan_verified)
            portfolio = ScanPortfolioResult(aggregate, tuple(observed[project] for project in plan.required_projects
                                                             if project in observed), portfolio.stopped)
            combined = manager.aggregate(discovery, plan=plan, scan_outcomes=aggregate,
                verify_plan=lambda selected: selected == plan and self._shared(),
                verify_scan_outcomes=lambda selected, outcomes: selected == plan and outcomes == aggregate and self._shared())
            return ScanRuntimeResult(discovery, plan, portfolio, combined)
        except Exception:
            raise ScanRuntimeError("independent scan rejected or unresolved; inspect exact durable state") from None
