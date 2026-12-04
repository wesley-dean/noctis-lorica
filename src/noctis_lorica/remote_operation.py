"""Coordinate durable consumer intent before possible external mutations.

ADR-093 requires trusted current authorization, freshness and outcome
verification collaborators. This wrapper does not implement vendor
semantics, reconcile remote objects, or confer execution authority.
"""

from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.checkpoint import (
    Checkpoint, CheckpointKey, abandoned_event, advance_checkpoint, new_attempt_id,
)
from noctis_lorica.checkpoint_store import CheckpointStore
from noctis_lorica.coordination import FilesystemCoordinator, LockKey
from noctis_lorica.errors import ApplicationError
from noctis_lorica.storage_preflight import StorageIdentity
from noctis_lorica.stream_order import StreamOrdering


class RemoteOperationError(ApplicationError):
    """Indicate blocked or incomplete remote-operation coordination."""


@dataclass(frozen=True, slots=True, repr=False)
class RemoteAssessment:
    """Carry a trusted verifier's operation-specific semantic assessment.

    Outcome is confirmed, no_effect or uncertain. Optional native IDs
    may extend bindings only on confirmed success. This declaration is
    not independent proof of remote effect; the verifier owns that proof.
    """

    outcome: str
    bindings: tuple[str | None, str | None, str | None] | None = None
    remote_operation_id: str | None = None


class RemoteOperation:
    """Persist intent and outcome under the exact destination-stream lock.

    The same independently observed storage supplies both coordination
    and checkpoint persistence. All participating callers must honor the
    stream lock. No run-allocation lock is held across external work.
    Actual freshness, lifecycle, artifact and destination authorization
    are trusted caller obligations, not implied by successful persistence.
    """

    def __init__(self, identity: StorageIdentity, *,
                 clock: Callable[[], str],
                 validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                 timeout_seconds: float = 30, mode: int = 0o600) -> None:
        """Retain explicit trusted storage, clock and schema collaborators.

        :param identity: Independently observed persistent storage.
        :param clock: Trusted canonical UTC timestamp supplier.
        :param validate_plugin_settings: Independent nonsecret schema validator.
        :param timeout_seconds: Coordination contention budget, not operation deadline.
        :param mode: Exact protected checkpoint file mode.
        """
        self._store = CheckpointStore(identity, validate_plugin_settings=validate_plugin_settings,
                                      timeout_seconds=timeout_seconds, mode=mode)
        self._coordinator = FilesystemCoordinator(identity)
        self._timeout = timeout_seconds
        self._clock = clock
        self._ordering = StreamOrdering(identity, validate_plugin_settings=validate_plugin_settings,
                                        timeout_seconds=timeout_seconds, mode=mode)

    @staticmethod
    def _lock(key: CheckpointKey) -> LockKey:
        """Derive the exact stream lock without accepting a local operation."""
        if type(key) is not CheckpointKey or not key.remote:
            raise RemoteOperationError("remote consumer checkpoint required")
        return LockKey("destination-stream", (key.instance_id, key.project_id,
                                               key.scanner_instance_id, key.analyzer_id))

    def _outcome(self, running: Checkpoint, assessment: RemoteAssessment,
                 *, known_credentials: tuple[str, ...]) -> dict:
        """Construct and validate one semantic outcome, conservatively on error.

        The clock and checkpoint store are separate failure boundaries.
        If either fails, durable running intent remains sufficient to block
        blind replay. Invalid verifier metadata becomes indeterminate
        without persisting raw response fields or exception details.
        """
        timestamp = self._clock()
        uncertain = dict(running.current, state="indeterminate",
                         reason="uncertain_remote_effect", timestamp=timestamp)
        try:
            if type(assessment) is not RemoteAssessment:
                return uncertain
            if assessment.outcome not in ("confirmed", "no_effect", "uncertain"):
                return uncertain
            state, reason = {"confirmed": ("success", "confirmed"),
                             "no_effect": ("failed", "definite_failure"),
                             "uncertain": ("indeterminate", "uncertain_remote_effect")}[assessment.outcome]
            event = dict(running.current, state=state, reason=reason, timestamp=timestamp,
                         remote_operation_id=assessment.remote_operation_id)
            if assessment.bindings is not None:
                if (assessment.outcome != "confirmed" or type(assessment.bindings) is not tuple
                        or len(assessment.bindings) != 3):
                    return uncertain
                event["bindings"] = dict(zip(("project", "context", "stream"), assessment.bindings, strict=True))
            advance_checkpoint(running, event, known_credentials=known_credentials)
            return event
        except (ApplicationError, TypeError, ValueError):
            return uncertain

    def execute(
        self, key: CheckpointKey, *, expected_sha256: str, generation: dict, bindings: dict,
        authorize: Callable[[Checkpoint], bool], freshness: Callable[[Checkpoint], bool],
        invoke: Callable[[Checkpoint], object], verify: Callable[[Checkpoint, object], RemoteAssessment],
        retry: bool = False, known_credentials: tuple[str, ...] = (),
    ) -> Checkpoint:
        """Execute at most one explicitly selected attempt after durable intent.

        The caller supplies an existing pending or explicitly retryable failed
        checkpoint. Both read-only guards must independently approve the exact
        persisted intent, under the stream lock, before invocation. They must
        not initiate mutations. The invocation performs the authorized operation
        without automatic retries; the verifier independently establishes its
        semantic outcome. Every ordinary invocation or verification exception
        becomes indeterminate. Process interruption may leave running intent.
        A failed publication or lock release is reported, never retried.
        The returned checkpoint is evidence of state, not necessarily success.

        :param key: Exact existing remote consumer operation identity.
        :param expected_sha256: Previously observed checkpoint digest.
        :param generation: Exact original generation and artifact evidence.
        :param bindings: Known destination-native project/context/stream IDs.
        :param authorize: Current lifecycle, artifact and authority guard.
        :param freshness: Independent current stream freshness guard.
        :param invoke: Trusted mutation collaborator receiving durable intent.
        :param verify: Trusted semantic verifier for the opaque result.
        :param retry: Explicit opt-in for a known failed or reconciled attempt.
        :param known_credentials: Explicit already-known disclosure guard values.
        :returns: Persisted outcome after normal stream lock release.
        :raises RemoteOperationError: Blocked, incomplete or uncertain operation.
        """
        try:
            if type(retry) is not bool:
                raise RemoteOperationError("invalid retry selection")
            with self._coordinator.acquire(self._lock(key), timeout_seconds=self._timeout):
                current = self._store.load(key, known_credentials=known_credentials)
                if current.sha256 != expected_sha256 or not (
                        current.state == "pending" or (current.state == "failed" and retry)):
                    raise RemoteOperationError("remote operation not eligible")
                event = dict(current.current, state="running", reason="started", timestamp=self._clock(),
                             attempt_id=new_attempt_id(), generation=generation, bindings=bindings,
                             remote_operation_id=None)
                running = self._store.update(key, expected_sha256=current.sha256, event=event,
                                             known_credentials=known_credentials)
                try:
                    permitted = authorize(running) is True and freshness(running) is True
                    if permitted:
                        self._ordering.admit_locked(running, known_credentials=known_credentials)
                except Exception:
                    permitted = False
                if not permitted:
                    # No invocation occurred. Guards are required to be nonmutating.
                    assessment = RemoteAssessment("no_effect")
                else:
                    try:
                        response = invoke(running)
                        assessment = verify(running, response)
                    except Exception:
                        assessment = RemoteAssessment("uncertain")
                outcome = self._outcome(running, assessment, known_credentials=known_credentials)
                result = self._store.update(key, expected_sha256=running.sha256, event=outcome,
                                            known_credentials=known_credentials)
            return result
        except (ApplicationError, OSError, ValueError, TypeError):
            raise RemoteOperationError("remote operation blocked or incomplete; inspect durable state") from None

    def mark_abandoned(self, key: CheckpointKey, *, expected_sha256: str,
                       quiescent: Callable[[Checkpoint], bool],
                       known_credentials: tuple[str, ...] = ()) -> Checkpoint:
        """Classify an interrupted running attempt without issuing a mutation.

        Acquiring the stream lock alone is insufficient evidence of quiescence.
        The trusted caller must establish that no former owner can continue.
        This does not establish whether the external mutation took effect.
        Subsequent reconciliation is separately governed and never implicit.

        :param key: Exact remote operation identity.
        :param expected_sha256: Independently observed running checkpoint digest.
        :param quiescent: Trusted former-owner quiescence verifier.
        :param known_credentials: Explicit already-known disclosure guard values.
        :returns: Persisted indeterminate checkpoint.
        :raises RemoteOperationError: Blocked or uncertain classification.
        """
        try:
            with self._coordinator.acquire(self._lock(key), timeout_seconds=self._timeout):
                current = self._store.load(key, known_credentials=known_credentials)
                if current.sha256 != expected_sha256 or current.state != "running":
                    raise RemoteOperationError("remote attempt not eligible for abandonment")
                try:
                    inactive = quiescent(current) is True
                except Exception:
                    inactive = False
                if not inactive:
                    raise RemoteOperationError("remote owner quiescence unverified")
                result = self._store.update(key, expected_sha256=current.sha256,
                                            event=abandoned_event(current, self._clock()),
                                            known_credentials=known_credentials)
            return result
        except (ApplicationError, OSError, ValueError, TypeError):
            raise RemoteOperationError("remote abandonment blocked or incomplete; inspect durable state") from None
