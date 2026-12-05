"""Compose original run validation and explicit interrupted-operation recovery.

ADR-143 keeps historical evidence, current authorization and recovery
separate from retry and new work. Recovery callbacks are trusted, bounded
local checks unless explicitly identified as a credential or recovery port.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from noctis_lorica.checkpoint import Checkpoint, CheckpointKey, abandoned_event
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.configuration_resolution import EffectiveConfiguration
from noctis_lorica.configuration_snapshot import capture_configuration_snapshot
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.credentials import (
    ChildEnvironment, CredentialGrant, CredentialProvider, OperationContext, build_child_environment,
)
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.observation_protocol import _digest
from noctis_lorica.plugin_identity import RunPluginIdentity, resume_run_identity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.project_eligibility import (
    EligibilityStatus, ProjectWork, _check, run_guarded_work,
)
from noctis_lorica.project_registry import SourceBinding
from noctis_lorica.registry_mutation import JsonRegistryWriter
from noctis_lorica.registry_reader import JsonRegistryReader
from noctis_lorica.remote_operation import RemoteOperation
from noctis_lorica.resume_evidence import ResumeEvidence, verify_resume_evidence
from noctis_lorica.run_header import RunHeader
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.storage_preflight import StorageIdentity


class ResumeError(ApplicationError):
    """Indicate rejected or uncertain resume; inspect durable state before reentry."""


@dataclass(frozen=True, slots=True, repr=False)
class ResumeSelection:
    """Select an exact run and independently expected original evidence.

    Historical header pairs are explicit and immutable. Expected keys are
    minimum known obligations rather than a complete work plan.
    """

    run_id: str
    header_sha256: str
    expected_keys: tuple[CheckpointKey, ...]
    historical_headers: tuple[tuple[str, str], ...] = ()
    inventory_attempt_id: str | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ResumeState:
    """Retain original verified inputs and current matching plugin identity.

    The original configuration remains in evidence.header; this observation
    is not a durable authorization grant or a selection of retryable work.
    """

    evidence: ResumeEvidence
    plugins: RunPluginIdentity


@dataclass(frozen=True, slots=True, repr=False)
class RecoveryRequest:
    """Select one exact interrupted checkpoint and one explicit recovery action.

    Project work is required for nonaggregate scan and consumer records.
    It binds the original source, instance and attempt, not a new request.
    """

    key: CheckpointKey
    expected_sha256: str
    action: str
    work: ProjectWork | None = None


class RemoteRecoveryPort(Protocol):
    """Operation-specific read-only remote reconciliation and durable local outcome.

    A concrete adapter must preserve its own project-before-stream order,
    exact native association, ordering pointer and independent semantic
    confirmation/no-effect requirements. It must recheck authorize and
    quiescent under its existing coordination before reads and publication.
    No mutation of the remote destination, retry or new admission is allowed.
    The sensitive environment is scoped to this call and must not be retained.
    """

    def __call__(self, checkpoint: Checkpoint, environment: ChildEnvironment, *,
                 authorize: Callable[[], bool], quiescent: Callable[[], bool]) -> Checkpoint:
        """Return the exact unchanged indeterminate or newly reconciled checkpoint."""
        ...


def _material(document: dict) -> dict:
    """Compare original resolved inputs without substituting current policy.

    Deployment enable and policy can narrow current authority independently.
    All other resolved fields, including instance declarations and reference
    IDs, are conservatively required to match.
    """
    deployment = dict(document["deployment"])
    deployment.pop("enabled")
    deployment.pop("policy")
    return dict(document, deployment=deployment)


class ResumeRun:
    """Load and recover one explicit original run, never a mutable latest run.

    The caller maintains independently verified protection, current authority,
    operation ownership and former-writer/retention exclusion throughout.
    Read callbacks must be bounded, local and nonmutating, including when
    invoked under existing locks. No run-allocation lock spans remote I/O.
    """

    def __init__(
        self, identity: StorageIdentity, selection: ResumeSelection, *,
        registry_id: str, current_registry: Callable[[], PluginRegistry],
        current_configuration: Callable[[], tuple[EffectiveConfiguration, Path]],
        authorize_run: Callable[[RunHeader], bool],
        authorize_inventory: Callable[[RunHeader, str], bool],
        authorize_generation: Callable[[RunHeader, GenerationIdentity], bool],
        integrity_verified: Callable[[], bool], quiescent: Callable[[], bool],
        clock: Callable[[], str], authorize_recovery: Callable,
        current_project_configuration: Callable, current_observation: Callable,
        authorize_project: Callable, validate_plugin_settings: Callable | None = None,
        known_credentials: tuple[str, ...] = (), timeout_seconds: float = 30,
        mode: int = 0o600,
    ) -> None:
        """Retain exact selection and trusted current collaborators, without I/O.

        :param identity: Independently observed persistent storage.
        :param selection: Explicit original run and independently retained digests.
        :param registry_id: Independently expected current registry identity.
        :param current_registry: Fresh validated current plugin registry.
        :param current_configuration: Fresh resolved deployment and loader directory.
        :param authorize_run: Independent current whole-run read authority.
        :param authorize_inventory: Independent exact original inventory authority.
        :param authorize_generation: Independent exact original generation authority.
        :param integrity_verified: Independent shared integrity verifier.
        :param quiescent: Independent former-writer and retention protection.
        :param clock: Canonical UTC observation timestamp supplier.
        :param authorize_recovery: Current exact header, checkpoint and request authority.
        :param current_project_configuration: Current effective project policy loader.
        :param current_observation: Independently current source observation port.
        :param authorize_project: Existing ADR-074 full project work authorizer.
        :param validate_plugin_settings: Trusted nonsecret integration validator.
        :param known_credentials: Explicit already-known disclosure guard values.
        :param timeout_seconds: Existing local coordination contention budget.
        :param mode: Protected checkpoint publication mode.
        """
        if type(selection) is not ResumeSelection:
            raise ResumeError("invalid resume selection")
        self._identity = identity
        self._selection = selection
        self._registry = current_registry
        self._configuration = current_configuration
        self._authorize_run = authorize_run
        self._authorize_inventory = authorize_inventory
        self._authorize_generation = authorize_generation
        self._integrity = integrity_verified
        self._quiescent = quiescent
        self._clock = clock
        self._authorize_recovery = authorize_recovery
        self._project_configuration = current_project_configuration
        self._observation = current_observation
        self._authorize_project = authorize_project
        self._validator = validate_plugin_settings
        self._known = known_credentials
        self._timeout = timeout_seconds
        self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings,
                                      timeout_seconds=timeout_seconds, mode=mode)
        self._reader = JsonRegistryReader(identity, registry_id=registry_id)
        self._writer = JsonRegistryWriter(identity, registry_id=registry_id,
                                          timeout_seconds=timeout_seconds, mode=mode)
        self._coordinator = FilesystemCoordinator(identity)
        self._remote = RemoteOperation(identity, clock=clock, validate_plugin_settings=validate_plugin_settings,
                                       timeout_seconds=timeout_seconds, mode=mode)

    def _protected(self) -> bool:
        """Require current independent protection rather than infer abandonment."""
        return self._integrity() is True and self._quiescent() is True

    def _current(self, header: RunHeader) -> tuple[RunPluginIdentity, ForgeConfiguration, ForgeConfiguration, bool]:
        """Verify matching original material configuration and installed plugin bytes."""
        if not self._protected() or self._authorize_run(header) is not True:
            raise ResumeError("resume authority or protection unavailable")
        original = json.loads(header.configuration_snapshot().record)
        effective, directory = self._configuration()
        current = json.loads(capture_configuration_snapshot(
            effective, base_directory=directory, validate_plugin_settings=self._validator,
            known_credentials=self._known).record)
        if _material(current) != _material(original):
            raise ResumeError("original material configuration changed")
        plugins = resume_run_identity(self._registry(), deployment_id=header.deployment_id,
                                      run_id=header.run_id, recorded=header.plugin_record())
        return (plugins, ForgeConfiguration(original["deployment"], validate_plugin_settings=self._validator),
                ForgeConfiguration(current["deployment"], validate_plugin_settings=self._validator),
                current["deployment"]["enabled"] is True and original["deployment"]["enabled"] is True)

    def load(self) -> ResumeState:
        """Verify original evidence and matching current installation without execution.

        Read-only observation never resolves credentials, marks abandonment,
        repeats successful work, or mutates checkpoint history.

        :returns: Original verified evidence and matching current plugin identity.
        :raises ResumeError: Missing, changed, unauthorized or uncertain inputs.
        """
        try:
            selection = self._selection
            historical = dict(selection.historical_headers)
            if (type(selection.historical_headers) is not tuple
                    or len(historical) != len(selection.historical_headers)):
                raise ResumeError("invalid historical header selection")
            evidence = verify_resume_evidence(
                self._identity, selection.run_id, header_sha256=selection.header_sha256,
                expected_keys=selection.expected_keys, historical_headers=historical,
                inventory_attempt_id=selection.inventory_attempt_id, authorize_run=self._authorize_run,
                authorize_inventory=self._authorize_inventory, authorize_generation=self._authorize_generation,
                integrity_verified=self._integrity, quiescent=self._quiescent,
                validate_plugin_settings=self._validator, known_credentials=self._known)
            plugins, _, _, _ = self._current(evidence.header)
            return ResumeState(evidence, plugins)
        except Exception:
            raise ResumeError("original resume prerequisites unavailable or inconsistent") from None

    @staticmethod
    def _source(evidence: ResumeEvidence, checkpoint: Checkpoint) -> SourceBinding:
        """Resolve original source from exact verified generation or selected inventory.

        A running managed scan has no confirmed manifest. Its explicit
        original inventory candidate and independent operation authority
        are required; no latest source or current registry substitution.
        """
        key = checkpoint.key
        generation = checkpoint.current["generation"]
        if key.remote:
            scanner = key.scanner_instance_id
        else:
            scanner = key.instance_id
        exact = GenerationIdentity(key.deployment_id, generation["run_id"], key.project_id,
                                   scanner, generation["generation_id"])
        matches = [item for item in evidence.manifests if item.identity == exact]
        if len(matches) == 1:
            source = matches[0].document()["source"]
            return SourceBinding(source["forge_instance_id"], source["native_id"])
        if key.remote or evidence.inventory is None:
            raise ResumeError("original project source unavailable")
        candidates = [row for row in evidence.inventory.document()["eligible"]
                      if row["project_id"] == key.project_id]
        if len(candidates) != 1:
            raise ResumeError("original project candidate unavailable")
        return SourceBinding(**candidates[0]["source"])

    def _work(self, evidence: ResumeEvidence, checkpoint: Checkpoint, request: RecoveryRequest) -> None:
        """Bind the independent project work to this original operation and attempt."""
        key, work = checkpoint.key, request.work
        if not (key.scan or key.remote):
            if work is not None or key.operation != "phase":
                raise ResumeError("unsupported local recovery scope")
            return
        operation = ("scan" if key.scan else "import" if key.operation in
                     ("consume_sarif", "consume_sarif_with_source") else "provision")
        if (type(work) is not ProjectWork or not work.required
                or (work.deployment_id, work.project_id, work.instance_id, work.operation, work.request_id)
                != (key.deployment_id, key.project_id, key.instance_id, operation,
                    checkpoint.current["attempt_id"])
                or work.source != self._source(evidence, checkpoint)):
            raise ResumeError("original project recovery scope mismatch")

    def _guard(self, header: RunHeader, checkpoint: Checkpoint, request: RecoveryRequest) -> bool:
        """Recheck original/current policy and exact independent recovery authority.

        No lock is acquired here: adapter callbacks may already hold registry
        coordination. Protected registry observation is not a fencing grant.
        A separate initial coordinated ADR-074 check precedes each action.
        """
        try:
            _, original, current, enabled = self._current(header)
            if not enabled or self._authorize_recovery(header, checkpoint, request) is not True:
                return False
            if request.work is None:
                return self._protected()
            record = self._reader.read().by_id(request.work.project_id)
            for configuration in (lambda _: original, lambda _: current, self._project_configuration):
                decision = _check(record, request.work, current_configuration=configuration,
                                  current_observation=self._observation, authorize=self._authorize_project)
                if decision.status is not EligibilityStatus.ALLOWED:
                    return False
            return self._protected()
        except Exception:
            return False

    def _credential(self, header: RunHeader, checkpoint: Checkpoint, *, grant: Callable,
                    provider: CredentialProvider, authorize: Callable[[], bool]) -> ChildEnvironment:
        """Resolve the original exact consumer reference afresh, never a fallback."""
        key, event = checkpoint.key, checkpoint.current
        instance = next(row for row in header.document()["configuration"]["snapshot"]["deployment"]["instances"]
                        if row["id"] == key.instance_id and row["kind"] == "consumer")
        context = OperationContext(key.deployment_id, key.instance_id, "consumer", key.operation,
                                   event["attempt_id"], project_id=key.project_id,
                                   generation_id=event["generation"]["generation_id"],
                                   scanner_instance_id=key.scanner_instance_id, analyzer_id=key.analyzer_id)
        reference = instance["credential_id"]
        scoped = grant(checkpoint, context, reference)
        if type(scoped) is not CredentialGrant or authorize() is not True:
            raise ResumeError("current scoped credential grant unavailable")
        return build_child_environment(context, nonsecret={}, credential_id=reference,
                                       grant=scoped, provider=provider)

    def recover(self, request: RecoveryRequest, *, no_effect: Callable[[], bool] | None = None,
                remote_recovery: RemoteRecoveryPort | None = None,
                credential_grant: Callable | None = None,
                credential_provider: CredentialProvider | None = None) -> Checkpoint:
        """Perform one explicitly selected recovery action, without retry.

        Abandonment classifies running work, never remote success or
        managed local no-effect. Published and no_effect resolve only
        indeterminate managed local attempts through their existing
        independent evidence stores. Remote reconciliation uses a trusted
        operation-specific port, not generic mutation or delivery admission.
        Unchanged indeterminate remote outcome remains blocked.

        :param request: Exact current checkpoint digest, action and original project work.
        :param no_effect: Independent conclusive local no-effect evidence verifier.
        :param remote_recovery: Governed remote semantic recovery port, if selected.
        :param credential_grant: Current exact original consumer reference authorizer.
        :param credential_provider: Resolve the current externally managed secret.
        :returns: Exact durable checkpoint after normal coordination release.
        :raises ResumeError: Rejected, stale, unauthorized or uncertain action.
        """
        try:
            if type(request) is not RecoveryRequest or type(request.key) is not CheckpointKey:
                raise ResumeError("invalid explicit recovery request")
            _digest(request.expected_sha256)
            state = self.load()
            evidence, key = state.evidence, request.key
            prior = next(item for item in evidence.checkpoints if item.key == key)
            if prior.sha256 != request.expected_sha256:
                raise ResumeError("original checkpoint revision changed")
            action = request.action
            if ((action == "abandon" and prior.state != "running")
                    or (action in ("published", "no_effect") and
                        (prior.state != "indeterminate" or prior.schema_version not in (2, 3)))
                    or (action == "reconcile_remote" and
                        (prior.state != "indeterminate" or not key.remote or key.operation not in
                         ("consume_sarif", "consume_sarif_with_source")))
                    or action not in ("abandon", "published", "no_effect", "reconcile_remote")):
                raise ResumeError("checkpoint not eligible for selected recovery action")
            if (action == "no_effect") != (no_effect is not None):
                raise ResumeError("explicit no-effect verifier required only for no-effect")
            if action == "reconcile_remote":
                if not callable(remote_recovery) or not callable(credential_grant) or credential_provider is None:
                    raise ResumeError("remote recovery collaborators unavailable")
            elif any(item is not None for item in (remote_recovery, credential_grant, credential_provider)):
                raise ResumeError("unexpected remote recovery collaborators")
            self._work(evidence, prior, request)

            def guard() -> bool:
                """Recheck exact current operation authority without nested locks."""
                return self._guard(evidence.header, prior, request)

            if request.work is not None:
                decision, _ = run_guarded_work(
                    self._writer, request.work, current_configuration=self._project_configuration,
                    current_observation=self._observation, authorize=self._authorize_project,
                    execute=lambda *_: None)
                if decision.status is not EligibilityStatus.ALLOWED:
                    raise ResumeError("current project recovery denied")
            if not guard() or self._store.load(key, known_credentials=self._known) != prior:
                raise ResumeError("current exact recovery authority unavailable")
            if action == "abandon":
                if key.remote:
                    with self._coordinator.acquire(
                            LockKey("destination-project", (key.instance_id, key.project_id)),
                            timeout_seconds=self._timeout):
                        result = self._remote.mark_abandoned(
                            key, expected_sha256=prior.sha256,
                            quiescent=lambda actual: actual == prior and guard(),
                            known_credentials=self._known)
                else:
                    if not guard():
                        raise ResumeError("local abandonment authority unavailable")
                    result = self._store.update(key, expected_sha256=prior.sha256,
                                                event=abandoned_event(prior, self._clock()),
                                                known_credentials=self._known)
            elif action in ("published", "no_effect"):
                if prior.schema_version == 2:
                    result = self._store.finish_scan(
                        key, expected_sha256=prior.sha256, timestamp=self._clock(),
                        publication=action, authorized=guard, quiescent=self._protected,
                        no_effect=no_effect, known_credentials=self._known)
                else:
                    result = self._store.finish_discovery(
                        key, expected_sha256=prior.sha256, timestamp=self._clock(), publication=action,
                        authorized=lambda header, attempt: header == evidence.header
                        and attempt == prior.current["attempt_id"] and guard(),
                        quiescent=self._protected, no_effect=no_effect, known_credentials=self._known)
            else:
                environment = self._credential(evidence.header, prior, grant=credential_grant,
                                               provider=credential_provider, authorize=guard)
                try:
                    if not guard() or self._store.load(key, known_credentials=self._known) != prior:
                        raise ResumeError("remote recovery authority changed after credential resolution")
                    result = remote_recovery(prior, environment, authorize=guard, quiescent=self._protected)
                finally:
                    del environment
            actual = self._store.load(key, known_credentials=self._known)
            if (type(result) is not Checkpoint or actual != result or actual.key != key
                    or actual.header_sha256 != prior.header_sha256):
                raise ResumeError("recovery outcome does not match durable checkpoint")
            old, new = prior.document()["history"], actual.document()["history"]
            unchanged = action == "reconcile_remote" and actual == prior
            if not unchanged and (len(new) != len(old) + 1 or new[:-1] != old
                                  or actual.current["attempt_id"] != prior.current["attempt_id"]
                                  or actual.current["reason"] not in {
                                      "abandon": ("abandoned_remote", "abandoned_local", "abandoned_local_unknown"),
                                      "published": ("reconciled_success", "reconciled_failure"),
                                      "no_effect": ("reconciled_no_effect",),
                                      "reconcile_remote": ("reconciled_success", "reconciled_no_effect"),
                                  }[action]):
                raise ResumeError("unexpected recovery history transition")
            if not self._protected():
                raise ResumeError("recovery protection lost; inspect durable state")
            return actual
        except Exception:
            raise ResumeError("explicit recovery blocked or uncertain; inspect durable state") from None
