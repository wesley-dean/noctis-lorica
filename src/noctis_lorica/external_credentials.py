"""Define the scheduler-neutral external credential delivery boundary (ADR-165/168).

These closed in-memory records bind actual requests to independently selected
invocation and session metadata. They do not establish origin, authorize work,
open a channel or verify remote effects. Trusted composition supplies actual
authority checks and a bounded authenticated client in later tasks.
"""

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from threading import Event, Lock
from time import monotonic
from typing import Protocol

from noctis_lorica.credentials import (
    CredentialAuthorizationError, CredentialGrant, OperationContext, _identifier, _text, _uuid,
)
from noctis_lorica.deployment_loader import MAX_CONFIGURATION_BYTES, _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.forge_protocol import parse_forge_request

# A session never evicts a used request or correlation identity. Exhaustion
# denies further admission; a separately authorized session is required.
MAX_SESSION_ATTEMPTS = 100_000
MAX_EXCHANGE_SECONDS = 300


def _deny() -> None:
    """Reject invalid binding metadata without reflecting any input."""
    raise CredentialAuthorizationError("invalid external credential binding")


def _digest(value: object) -> None:
    """Validate an exact lowercase SHA-256 pin, not its provenance.

    :param value: Independently selected or actually observed digest.
    """
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        _deny()


def _canonical(value: object) -> bytes:
    """Encode nonsecret JSON using the existing canonical representation.

    :param value: Validated finite JSON projection.
    :returns: Canonical ASCII bytes.
    """
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def _object_bytes(raw: bytes) -> dict:
    """Validate bounded canonical nonsecret object bytes without retaining aliases.

    :param raw: Complete immutable canonical JSON object.
    :returns: Detached decoded object; validation does not prove authority.
    :raises CredentialAuthorizationError: Malformed or noncanonical data.
    """
    try:
        if type(raw) is not bytes or len(raw) > MAX_CONFIGURATION_BYTES:
            _deny()
        value = _decode(raw)
        guard_nonsecret_json(value)
        if type(value) is not dict or _canonical(value) != raw:
            _deny()
        return value
    except Exception:
        raise CredentialAuthorizationError("invalid external credential projection") from None


def _timestamp(value: object) -> datetime:
    """Parse a canonical UTC seconds timestamp for bounded session admission.

    :param value: Explicit timestamp, not a relative timeout.
    :returns: Aware UTC datetime.
    """
    if type(value) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None:
        _deny()
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        _deny()


@dataclass(frozen=True, slots=True, repr=False)
class InvocationBinding:
    """Select one exact independently authorized original or derived phase.

    A new discovery selection has no preexisting header; the actual observed
    running header is separately pinned in each attempt. No mode is inferred.
    """

    deployment_id: str
    storage_id: str
    registry_id: str
    run_id: str
    phase: str
    mode: str
    header_sha256: str | None
    authority_sha256: str
    consumer_instance_id: str | None
    plan_sha256: str | None

    def __post_init__(self) -> None:
        """Reject mixed, missing or unsupported invocation selections."""
        modes = {"discovery": ("new", "pending"), "scan": ("original", "rescan"),
                 "consume": ("original", "replay")}
        if (not _identifier(self.deployment_id)
                or not all(_uuid(v) for v in (self.storage_id, self.registry_id, self.run_id))
                or type(self.phase) is not str or self.phase not in modes
                or self.mode not in modes[self.phase]):
            _deny()
        _digest(self.authority_sha256)
        if self.mode == "new":
            if self.header_sha256 is not None:
                _deny()
        else:
            _digest(self.header_sha256)
        if self.phase == "consume":
            if not _identifier(self.consumer_instance_id):
                _deny()
            _digest(self.plan_sha256)
        elif self.consumer_instance_id is not None or self.plan_sha256 is not None:
            _deny()


@dataclass(frozen=True, slots=True, repr=False)
class DeliverySession:
    """Pin independently provisioned peer identities and a finite session interval.

    IDs identify peers only; a concrete transport must authenticate them.
    Session validity never overrides shorter current authority observations.
    """

    session_id: str
    client_id: str
    service_id: str
    issued_at: str
    expires_at: str

    def __post_init__(self) -> None:
        """Require canonical identities and a positive interval of at most 24 hours."""
        if (not _uuid(self.session_id) or not _identifier(self.client_id)
                or not _identifier(self.service_id) or self.client_id == self.service_id):
            _deny()
        if not timedelta(0) < _timestamp(self.expires_at) - _timestamp(self.issued_at) <= timedelta(hours=24):
            _deny()


@dataclass(frozen=True, slots=True, repr=False)
class CredentialRoute:
    """Bind the selected installation, current settings and nonsecret routing.

    The service independently resolves its own external credential-store ID.
    Neither an external ID nor a credential value is supplied by the caller.
    """

    configuration_sha256: str
    plugin_id: str
    manifest_sha256: str
    executable_sha256: str
    effective_settings: bytes
    environment_name: str

    def __post_init__(self) -> None:
        """Validate immutable settings, identity pins and the ADR-057 route name."""
        for digest in (self.configuration_sha256, self.manifest_sha256, self.executable_sha256):
            _digest(digest)
        if (not _identifier(self.plugin_id) or not _text(self.environment_name, 255)
                or re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", self.environment_name) is None):
            _deny()
        _object_bytes(self.effective_settings)


@dataclass(frozen=True, slots=True, repr=False)
class ScanSource:
    """Bind exact original inventory evidence and the actual selected scan work."""

    run_id: str
    header_sha256: str
    inventory_attempt_id: str
    inventory_sha256: str
    discovery_checkpoint_sha256: str
    original_access_request_id: str
    project_id: str
    generation_id: str

    def __post_init__(self) -> None:
        """Validate source and target identities without observing storage."""
        if (not all(_uuid(v) for v in (self.run_id, self.inventory_attempt_id,
                                      self.project_id, self.generation_id))
                or not _identifier(self.original_access_request_id)):
            _deny()
        for digest in (self.header_sha256, self.inventory_sha256, self.discovery_checkpoint_sha256):
            _digest(digest)


@dataclass(frozen=True, slots=True, repr=False)
class ArtifactSelection:
    """Pin the actual original successful source and selected individual artifact."""

    run_id: str
    header_sha256: str
    checkpoint_sha256: str
    generation_id: str
    manifest_sha256: str
    artifact_path: str
    artifact_sha256: str

    def __post_init__(self) -> None:
        """Validate exact original references and lexical relative artifact path."""
        if not _uuid(self.run_id) or not _uuid(self.generation_id):
            _deny()
        for digest in (self.header_sha256, self.checkpoint_sha256,
                       self.manifest_sha256, self.artifact_sha256):
            _digest(digest)
        path = self.artifact_path
        if (not _text(path, 4096) or "\\" in path
                or any(part in ("", ".", "..") for part in path.split("/"))):
            _deny()


@dataclass(frozen=True, slots=True, repr=False)
class ForgeDeliveryRequest:
    """Retain the actual governed forge envelope and durable phase intent.

    The envelope contains only the existing forge request metadata, not
    source bytes or credentials. Discovery has no scan source selection.
    """

    envelope: bytes
    header_sha256: str
    intent_sha256: str
    durable_attempt_id: str
    source: ScanSource | None

    def __post_init__(self) -> None:
        """Validate the existing forge protocol and explicit intent association."""
        _object_bytes(self.envelope)
        try:
            request = parse_forge_request(self.envelope)
        except Exception:
            _deny()
        _digest(self.header_sha256)
        _digest(self.intent_sha256)
        if not _uuid(self.durable_attempt_id):
            _deny()
        if request["operation"] == "discover_repositories":
            if self.source is not None:
                _deny()
        elif type(self.source) is not ScanSource:
            _deny()


@dataclass(frozen=True, slots=True, repr=False)
class NativeDeliveryRequest:
    """Bind a native logical read or mutation to exact nonsecret request fields.

    Shared provision has project scope but no artifact. Stream operations
    bind the actual selected artifact. POST requires actual durable intent;
    GET uses its own fresh request identity without fabricated intent.
    Existing native transport remains responsible for endpoint-specific
    semantics, typed field derivation and actual receipt correlation.
    """

    method: str
    path: str
    fields: bytes
    header_sha256: str
    intent_sha256: str | None
    durable_attempt_id: str | None
    source_forge_id: str
    source_native_id: str
    artifact: ArtifactSelection | None
    prior_history_ids: tuple[int, ...] | None

    def __post_init__(self) -> None:
        """Reject invalid lexical requests and inconsistent read/mutation metadata."""
        fields = _object_bytes(self.fields)
        if (self.method not in ("GET", "POST") or not _text(self.path, 2048)
                or any(part in ("", ".", "..") or re.fullmatch(r"[A-Za-z0-9._~-]+", part) is None
                       for part in self.path.removesuffix("/").split("/"))
                or "limit" in fields or "offset" in fields
                or not _identifier(self.source_forge_id) or not _text(self.source_native_id, 1024)):
            _deny()
        _digest(self.header_sha256)
        if self.artifact is not None and type(self.artifact) is not ArtifactSelection:
            _deny()
        if self.method == "GET":
            if any(v is not None for v in (self.intent_sha256, self.durable_attempt_id, self.prior_history_ids)):
                _deny()
        else:
            _digest(self.intent_sha256)
            if not _uuid(self.durable_attempt_id):
                _deny()
            if self.artifact is None:
                if self.prior_history_ids is not None or self.path not in ("products/", "engagements/"):
                    _deny()
            else:
                ids = self.prior_history_ids
                if (type(ids) is not tuple or len(ids) > 100_000
                        or any(type(i) is not int or not 1 <= i < 2**63 for i in ids)
                        or tuple(sorted(set(ids))) != ids):
                    _deny()


@dataclass(frozen=True, slots=True, repr=False)
class AttemptBinding:
    """Closed version-one logical exchange with exact grant and session identity.

    Nested records are versioned by this envelope, not a network schema.
    Canonical digest comparison is only correlation, never independent authority.
    """

    schema_version: int
    invocation: InvocationBinding
    session: DeliverySession
    grant: CredentialGrant
    route: CredentialRoute
    request: ForgeDeliveryRequest | NativeDeliveryRequest
    correlation_id: str

    def __post_init__(self) -> None:
        """Correlate phase, grant, actual request, settings and original evidence."""
        if (type(self.schema_version) is not int or self.schema_version != 1
                or type(self.invocation) is not InvocationBinding or type(self.session) is not DeliverySession
                or type(self.grant) is not CredentialGrant or type(self.route) is not CredentialRoute
                or not _uuid(self.correlation_id)):
            _deny()
        inv, context, request = self.invocation, self.grant.context, self.request
        if context.deployment_id != inv.deployment_id:
            _deny()
        if context.kind == "forge":
            if (type(request) is not ForgeDeliveryRequest
                    or inv.phase != ("discovery" if context.operation == "discover_repositories" else "scan")):
                _deny()
            actual = _object_bytes(request.envelope)
            if ((actual["instance_id"], actual["request_id"], actual["operation"])
                    != (context.instance_id, context.request_id, context.operation)
                    or actual["parameters"]["scope"] != {
                        "forge_instance_id": context.forge_instance_id, "account_id": context.account_id,
                        "namespace": context.namespace}
                    or actual["parameters"].get("native_id") != context.native_id
                    or _canonical(actual["configuration"]) != self.route.effective_settings):
                _deny()
            if request.source is not None and inv.mode == "original":
                if (request.source.run_id, request.source.header_sha256) != (inv.run_id, inv.header_sha256):
                    _deny()
            if request.source is not None and inv.mode == "rescan" and request.source.run_id == inv.run_id:
                _deny()
        elif context.kind == "consumer":
            if (type(request) is not NativeDeliveryRequest or inv.phase != "consume"
                    or context.instance_id != inv.consumer_instance_id or not _uuid(context.request_id)
                    or (request.artifact is None) != (context.operation == "provision")
                    or (request.method == "POST" and request.durable_attempt_id != context.request_id)):
                _deny()
            if request.artifact is not None:
                if request.artifact.generation_id != context.generation_id:
                    _deny()
                if inv.mode == "original" and (request.artifact.run_id, request.artifact.header_sha256) != (
                        inv.run_id, inv.header_sha256):
                    _deny()
                if inv.mode == "replay" and request.artifact.run_id == inv.run_id:
                    _deny()
        else:
            _deny()
        if inv.header_sha256 is not None and request.header_sha256 != inv.header_sha256:
            _deny()

    def digest(self) -> str:
        """Return the canonical digest of the complete nonsecret exchange binding.

        :returns: Correlation digest, not an authorization token.
        """
        projection = asdict(self)
        projection["route"]["effective_settings"] = _object_bytes(self.route.effective_settings)
        if type(self.request) is ForgeDeliveryRequest:
            projection["request"]["envelope"] = _object_bytes(self.request.envelope)
        else:
            projection["request"]["fields"] = _object_bytes(self.request.fields)
        return hashlib.sha256(_canonical(projection)).hexdigest()


@dataclass(frozen=True, slots=True, repr=False)
class DeliveryResponse:
    """Represent one private response, never a persisted or logged document.

    A successful response carries the opaque selected value. Explicit
    attribute access (including dataclass conversion) reveals that value.
    The transport must authenticate the peer and bound the response first.
    """

    schema_version: int
    session_id: str
    request_id: str
    correlation_id: str
    binding_sha256: str
    status: str
    value: str | None

    def __reduce_ex__(self, protocol: int) -> object:
        """Prohibit ordinary pickle serialization of the response."""
        raise TypeError("credential delivery response must not be serialized")


class DeliveryClient(Protocol):
    """Trusted synchronous delivery port; no concrete transport is supplied.

    The implementation must independently authenticate peers, enforce current
    external admission, bound all I/O and observe the monotonic deadline and
    cancellation predicate. This port cannot interrupt a misbehaving client.
    """

    def exchange(self, binding: AttemptBinding, *, deadline: float,
                 cancelled: Callable[[], bool]) -> DeliveryResponse | None:
        """Perform exactly one independently admitted exchange.

        :param binding: Exact validated binding, not independent authority.
        :param deadline: Absolute local monotonic deadline.
        :param cancelled: True on cancellation or local expiry; never grants access.
        :returns: Private correlated response or None; no raw diagnostics.
        """
        ...


def _utc_now() -> datetime:
    """Return current UTC time; clock trust is an external prerequisite."""
    return datetime.now(timezone.utc)


def _valid_value(value: object) -> bool:
    """Check the ADR-047 opaque secret representation without normalization."""
    try:
        return (type(value) is str and bool(value) and len(value) <= 16384
                and not any(c in value for c in "\x00\r\n") and len(value.encode("utf-8")) <= 16384)
    except UnicodeError:
        return False


class ExternalCredentialProvider:
    """One-use adapter for the existing CredentialProvider port.

    Created by a session factory after trusted operational admission.
    A matching resolve consumes the attempt before any current-authority
    check or delivery. Wrong context/reference reads nothing and cannot
    consume another context. No value is retained by the provider.
    """

    def __init__(self, factory, binding: AttemptBinding, current: Callable[[AttemptBinding], bool],
                 cancelled: Event):
        """Retain only the exact binding and trusted per-attempt current guard.

        :param factory: Owning invocation session factory.
        :param binding: Validated exact authorized exchange.
        :param current: Actual current request, authority and intent check.
        :param cancelled: Session-managed attempt cancellation event.
        """
        self._factory, self._binding, self._current = factory, binding, current
        self._cancelled, self._lock, self._used = cancelled, Lock(), False

    def cancel(self) -> None:
        """Withdraw this attempt, including an in-flight delivery.

        The trusted client must enforce cancellation; a returned late
        credential is rejected. This does not establish remote no-effect.
        """
        self._cancelled.set()

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Resolve only the matching current grant once, with no fallback.

        :param credential_id: Actual selected reference.
        :param context: Actual independently authorized operation context.
        :returns: Exact current opaque credential or None on any denial.
        """
        binding = self._binding
        if (type(credential_id) is not str or type(context) is not OperationContext
                or (credential_id, context) != (binding.grant.credential_id, binding.grant.context)):
            return None
        with self._lock:
            if self._used:
                return None
            self._used = True
        try:
            return self._factory._exchange(binding, self._current, self._cancelled)
        finally:
            self._factory._finish(binding.grant.context.request_id)

    def __repr__(self) -> str:
        """Return a constant representation without request or delivery metadata."""
        return "<ExternalCredentialProvider redacted>"

    def __reduce_ex__(self, protocol: int) -> object:
        """Reject serialization of the retained trusted collaborators."""
        raise TypeError("external credential provider must not be serialized")


class ExternalCredentialFactory:
    """Own one independent phase session and non-evicting local replay latches.

    Trusted composition selects the invocation/session and client. Separate
    current guards independently reobserve session admission and actual
    attempt authority. A client must not mint grants or reuse another
    session's identity. Process restart/service replay protection belongs
    to the future external service. No environment lookup is performed.
    """

    def __init__(self, *, invocation: InvocationBinding, session: DeliverySession,
                 client: DeliveryClient, session_current: Callable[[], bool],
                 timeout_seconds: float, clock: Callable[[], datetime] = _utc_now,
                 monotonic_clock: Callable[[], float] = monotonic):
        """Validate immutable selection and retain trusted bounded collaborators.

        :param invocation: Independently selected exact phase.
        :param session: Independently provisioned authenticated session selection.
        :param client: Trusted bounded private delivery port.
        :param session_current: Actual current independent session check.
        :param timeout_seconds: Explicit positive exchange bound, at most 300 seconds.
        :param clock: Trusted UTC clock.
        :param monotonic_clock: Trusted elapsed-time clock.
        :raises CredentialAuthorizationError: Invalid selection or collaborator.
        """
        if (type(invocation) is not InvocationBinding or type(session) is not DeliverySession
                or not callable(getattr(client, "exchange", None)) or not callable(session_current)
                or not callable(clock) or not callable(monotonic_clock)
                or type(timeout_seconds) not in (float, int) or not 0 < timeout_seconds <= MAX_EXCHANGE_SECONDS):
            _deny()
        self._invocation, self._session, self._client = invocation, session, client
        self._session_current, self._timeout = session_current, float(timeout_seconds)
        self._clock, self._monotonic = clock, monotonic_clock
        self._lock, self._closed = Lock(), False
        self._requests, self._correlations, self._active = set(), set(), {}

    def create(self, *, grant: CredentialGrant, binding: AttemptBinding,
               current: Callable[[AttemptBinding], bool]) -> ExternalCredentialProvider:
        """Reserve one exact already authorized attempt without resolving a value.

        The caller supplies the independently issued grant separately from
        the binding. Reusing either identifier is denied even after failure.
        The caller must not create new factories for an existing session.

        :param grant: Actual independently authorized operation grant.
        :param binding: Exact selected request and session metadata.
        :param current: Independent current exact request and authority guard.
        :returns: One-use provider, with no delivery performed.
        :raises CredentialAuthorizationError: Invalid or duplicate selection.
        """
        if (type(grant) is not CredentialGrant or type(binding) is not AttemptBinding
                or binding.grant != grant or binding.invocation != self._invocation
                or binding.session != self._session or not callable(current)):
            _deny()
        request_id, correlation = grant.context.request_id, binding.correlation_id
        with self._lock:
            if (self._closed or request_id in self._requests or correlation in self._correlations
                    or len(self._requests) >= MAX_SESSION_ATTEMPTS):
                _deny()
            event = Event()
            self._requests.add(request_id)
            self._correlations.add(correlation)
            self._active[request_id] = event
        return ExternalCredentialProvider(self, binding, current, event)

    def close(self) -> None:
        """Invalidate this session and cancel every outstanding provider."""
        with self._lock:
            self._closed = True
            for event in self._active.values():
                event.set()
            self._active.clear()

    def _finish(self, request_id: str) -> None:
        """Release only the active cancellation handle, never the replay latch."""
        with self._lock:
            self._active.pop(request_id, None)

    def _remaining(self) -> float:
        """Return seconds remaining on the explicit current UTC session interval."""
        now = self._clock()
        if type(now) is not datetime or now.utcoffset() != timedelta(0):
            return 0
        start, end = _timestamp(self._session.issued_at), _timestamp(self._session.expires_at)
        return (end - now).total_seconds() if start <= now < end else 0

    def _exchange(self, binding: AttemptBinding, current, event: Event) -> str | None:
        """Check current scope, perform one bounded exchange and recheck before return.

        A callback that fails, lies or ignores its deadline cannot be repaired
        here. Trusted external transport and last-mile runtime guards remain
        required. Ordinary failure is reduced to None, without raw exceptions.
        """
        try:
            started = self._monotonic()
            remaining = self._remaining()
            if not math.isfinite(started) or remaining <= 0:
                return None
            deadline = started + min(self._timeout, remaining)

            def cancelled() -> bool:
                """Observe cancellation and both clocks without granting authority."""
                try:
                    elapsed = self._monotonic()
                    return (event.is_set() or not math.isfinite(elapsed) or elapsed < started
                            or elapsed >= deadline or self._remaining() <= 0)
                except Exception:
                    return True

            if cancelled() or self._session_current() is not True or current(binding) is not True or cancelled():
                return None
            digest = binding.digest()
            if cancelled():
                return None
            response = self._client.exchange(binding, deadline=deadline, cancelled=cancelled)
            if (cancelled() or type(response) is not DeliveryResponse
                    or type(response.schema_version) is not int or response.schema_version != 1
                    or any(type(v) is not str for v in (response.session_id, response.request_id,
                                                       response.correlation_id, response.binding_sha256,
                                                       response.status))
                    or (response.session_id, response.request_id, response.correlation_id, response.binding_sha256)
                    != (binding.session.session_id, binding.grant.context.request_id, binding.correlation_id, digest)
                    or response.status != "delivered" or not _valid_value(response.value)):
                return None
            if self._session_current() is not True or current(binding) is not True or cancelled():
                return None
            return response.value
        except Exception:
            return None

    def __repr__(self) -> str:
        """Return a constant representation without session or peer metadata."""
        return "<ExternalCredentialFactory redacted>"

    def __reduce_ex__(self, protocol: int) -> object:
        """Reject serialization of the private delivery collaborator."""
        raise TypeError("external credential factory must not be serialized")
