"""Normalize plugin failures without reflecting raw exception or response data.

Only trusted, independently classified nonsecret identifiers may be attached.
The module does not decide whether unrelated work is safe to continue, perform
retries, or expose raw diagnostics.  ADR-049 governs the public categories.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from noctis_lorica.credentials import (
    CredentialAuthorizationError, CredentialUnavailableError, EnvironmentValidationError,
)
from noctis_lorica.disclosure_guard import CredentialDisclosureError, guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_discovery import (
    PluginDiscoveryError, PluginUnavailableError, UnsafeInstallationError,
)
from noctis_lorica.plugin_identity import PluginIdentityError
from noctis_lorica.plugin_manifest import ManifestCompatibilityError, ManifestValidationError
from noctis_lorica.plugin_protocol import ProtocolCompatibilityError, ProtocolValidationError
from noctis_lorica.plugin_registry import (
    DuplicatePluginIDError, IncompatibleBindingError, IncompatibleSelectionError,
    MissingInstanceError, MissingPluginError, PluginSelectionError, RegistryValidationError,
)
from noctis_lorica.plugin_runner import (
    IncompatiblePluginResponseError, InvalidPluginResponseError, InvocationCleanupError,
    InvocationError, InvocationExitError, InvocationOutputLimit, InvocationTimeout,
)

Outcome = Literal["success", "partial", "failure"]


@dataclass(frozen=True, slots=True)
class DiagnosticContext:
    """Contain only caller-approved nonsecret diagnostic identifiers.

    Fields may be absent when discovery or selection failed before an identity
    was known.  Syntax validation is defense in depth, not proof of provenance
    or absence of secrets.  Do not populate these fields from raw plugin output,
    arguments, arbitrary exception attributes or secret-bearing settings.
    """

    plugin_id: str | None = None
    instance_id: str | None = None
    operation: str | None = None

    def __post_init__(self) -> None:
        """Reject noncanonical identifier forms.

        :raises ValueError: A supplied identifier is invalid.
        """
        for value in (self.plugin_id, self.instance_id, self.operation):
            if value is not None and (type(value) is not str or len(value) > 128
                    or re.fullmatch(r"[a-z0-9]+(?:[-._][a-z0-9]+)*", value) is None):
                raise ValueError("invalid diagnostic context")


@dataclass(frozen=True, slots=True)
class PluginDiagnostic:
    """Represent a fixed diagnostic category and approved optional context."""

    code: str
    message: str
    context: DiagnosticContext | None = None


# Order matters: derived exceptions precede their existing parent categories.
_FAILURES = (
    (ManifestCompatibilityError, "incompatible_manifest", "incompatible plugin manifest version"),
    (ManifestValidationError, "invalid_manifest", "invalid plugin manifest"),
    (DuplicatePluginIDError, "duplicate_plugin", "duplicate plugin ID; check installations"),
    (MissingPluginError, "missing_plugin", "configured plugin missing; check installed implementations"),
    (MissingInstanceError, "missing_instance", "configured plugin instance missing; check instance settings"),
    (IncompatibleBindingError, "incompatible_plugin", "incompatible plugin binding; check required capabilities"),
    (IncompatibleSelectionError, "incompatible_plugin", "incompatible plugin selection; check required capabilities"),
    (RegistryValidationError, "invalid_registration", "invalid plugin registration"),
    (PluginSelectionError, "invalid_selection", "invalid plugin selection; check instance settings"),
    (UnsafeInstallationError, "unsafe_installation", "plugin discovery failed; check installation trust and permissions"),
    (PluginUnavailableError, "missing_installation", "plugin discovery failed; check required installation paths"),
    (PluginDiscoveryError, "discovery_failed", "plugin discovery failed; check installation roots"),
    (IncompatiblePluginResponseError, "incompatible_response", "unsupported plugin response version; check contract"),
    (InvalidPluginResponseError, "invalid_response", "invalid plugin response; check contract conformance"),
    (ProtocolCompatibilityError, "incompatible_protocol", "unsupported plugin protocol version; check contract"),
    (ProtocolValidationError, "invalid_protocol", "invalid plugin protocol document; check contract"),
    (PluginIdentityError, "plugin_identity_changed", "plugin identity unavailable or changed; verify the recorded run installation"),
    (InvocationTimeout, "timeout", "plugin timed out; check execution budget and plugin behavior"),
    (InvocationOutputLimit, "output_limit", "plugin output limit exceeded; check output volume"),
    (InvocationExitError, "invalid_exit", "unexpected plugin exit or outcome mismatch; check exit contract"),
    (InvocationCleanupError, "cleanup_failed", "plugin cleanup failed; inspect runner isolation before continuing"),
    (InvocationError, "invocation_failed", "plugin invocation failed; check execution prerequisites"),
    (CredentialAuthorizationError, "credential_unauthorized", "plugin credential scope rejected; check current authorization"),
    (CredentialUnavailableError, "credential_unavailable", "required credential unavailable; check authorized provider"),
    (EnvironmentValidationError, "invalid_environment", "invalid child environment; check explicit settings"),
)


def _safe_context(context: DiagnosticContext | None, known_credentials: tuple[str, ...]) -> DiagnosticContext | None:
    """Drop optional context when a known-value disclosure check fails.

    :param context: Independently approved nonsecret diagnostic identifiers.
    :param known_credentials: Already-known values, never looked up here.
    :returns: Original approved context or no context.
    :raises ValueError: Invalid context type.
    """
    if context is not None and type(context) is not DiagnosticContext:
        raise ValueError("invalid diagnostic context")
    if context is None:
        return None
    try:
        guard_nonsecret_json([context.plugin_id, context.instance_id, context.operation],
                             known_credentials=known_credentials)
    except CredentialDisclosureError:
        return None
    return context


def diagnose_failure(error: ApplicationError, *, context: DiagnosticContext | None = None,
                     known_credentials: tuple[str, ...] = ()) -> PluginDiagnostic:
    """Classify by exception type only, never by exception text or causes.

    :param error: Application-owned failure, possibly containing sensitive data.
    :param context: Independently approved nonsecret diagnostic identifiers.
    :param known_credentials: Already-known values for optional context suppression.
    :returns: Fixed category and actionable hint; generic for unknown types.
    :raises ValueError: Context is not a diagnostic context.
    """
    context = _safe_context(context, known_credentials)
    for category, code, message in _FAILURES:
        if isinstance(error, category):
            return PluginDiagnostic(code, message, context)
    return PluginDiagnostic("execution_failed", "execution failed; check operation prerequisites", context)


@dataclass(frozen=True, slots=True)
class PluginAttemptResult:
    """Record a normalized outcome separately from sensitive response data.

    A failure with no response does not establish absence of remote effects.
    Partial results require independent validation before preservation or use.
    Never serialize this record wholesale; only its diagnostic is intended
    for safe reporting.  Response data is intentionally omitted from repr.
    """

    outcome: Outcome
    diagnostic: PluginDiagnostic | None
    response: dict[str, object] | None = field(default=None, repr=False)

    @property
    def complete(self) -> bool:
        """Return true only for a validated successful operation outcome."""
        return self.outcome == "success"


def report_attempt(
    invoke: Callable[[], dict[str, object]], *, context: DiagnosticContext | None = None,
    known_credentials: tuple[str, ...] = (),
) -> PluginAttemptResult:
    """Execute one trusted invocation callback and classify its outcome.

    The callback must use the existing validated invocation boundary; this
    helper does not validate arbitrary response objects.  Only application
    failures are captured.  Unexpected exceptions and process-control signals
    propagate; no fallback, automatic retry or continuation decision is made.

    :param invoke: One operation returning a validated correlated response.
    :param context: Independently approved nonsecret diagnostic identifiers.
    :param known_credentials: Already-known values for optional context suppression.
    :returns: Normalized outcome and optional sensitive validated response.
    :raises ValueError: Context is not a diagnostic context.
    :raises Exception: Unexpected callback failure propagates.
    """
    context = _safe_context(context, known_credentials)
    try:
        response = invoke()
    except ApplicationError as error:
        return PluginAttemptResult("failure", diagnose_failure(error, context=context))
    outcome = response.get("outcome")
    if outcome == "success":
        return PluginAttemptResult("success", None, response)
    if outcome == "partial":
        return PluginAttemptResult("partial", PluginDiagnostic(
            "partial_result", "plugin reported incomplete work; validate independent results", context), response)
    if outcome == "failure":
        return PluginAttemptResult("failure", PluginDiagnostic(
            "plugin_failure", "plugin reported failure; check operation prerequisites and reconcile effects", context), response)
    return PluginAttemptResult("failure", PluginDiagnostic(
        "invalid_response", "invalid plugin response; check contract conformance", context))
