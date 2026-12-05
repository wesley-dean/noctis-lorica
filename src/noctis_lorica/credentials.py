"""Define the scoped credential port and minimal child environment contract.

The trusted application authorization boundary issues exact per-attempt grants.
This module checks grant consistency; it does not authorize an operation from
configuration, resolve repository patterns, or certify a provider's authority.
Only the injected provider may retrieve current credential values.  Neither
plugin code nor ambient process variables participate in environment assembly.
"""

import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from noctis_lorica.errors import ApplicationError, ConfigurationError

CREDENTIAL_ENVIRONMENT_NAME = "NOCTIS_CREDENTIAL"
_NONSECRET_NAMES = frozenset({"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL"})
_OPERATIONS = {
    "forge": ("discover_repositories", "resolve_revision", "checkout"),
    "scanner": ("scan",),
    "consumer": ("consume_sarif", "consume_sarif_with_source", "provision"),
}
_IDENTIFIER = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"


class CredentialAuthorizationError(ApplicationError):
    """Indicate missing, invalid or mismatched scoped credential authority."""


class CredentialUnavailableError(ApplicationError):
    """Indicate that an authorized credential could not be resolved safely."""


class EnvironmentValidationError(ConfigurationError):
    """Indicate invalid explicit nonsecret child environment settings."""


def _text(value: object, maximum: int) -> bool:
    """Check bounded, nonempty metadata without controls or edge whitespace.

    :param value: Candidate metadata, not a credential value.
    :param maximum: Maximum character count.
    :returns: Whether the value has the permitted lexical form.
    """
    return (type(value) is str and 1 <= len(value) <= maximum
            and value == value.strip()
            and not any(unicodedata.category(c).startswith("C") for c in value))


def _identifier(value: object) -> bool:
    """Check the exact ADR-039 identifier grammar.

    :param value: Candidate application or credential-reference identifier.
    :returns: Whether its lexical representation is valid.
    """
    return _text(value, 128) and re.fullmatch(_IDENTIFIER, value) is not None


def _uuid(value: object) -> bool:
    """Check a canonical non-nil application UUID without allocating one.

    :param value: Candidate project or generation identifier.
    :returns: Whether its lexical representation is valid.
    """
    if not _text(value, 36):
        return False
    try:
        parsed = UUID(value)
    except ValueError:
        return False
    return bool(parsed.int) and str(parsed) == value


@dataclass(frozen=True, slots=True)
class OperationContext:
    """Identify one already authorized invocation attempt, without secrets.

    Forge contexts name installation, account and exact namespace; resolution
    and checkout additionally name the opaque repository ID.  Scanner and
    consumer contexts identify a project and generation instead; consumption
    also identifies the originating scanner instance and native analyzer.
    The internal consumer provision context identifies only a project;
    it is not a plugin-protocol operation (ADR-149).
    Instance and request IDs bind this context to the selected plugin and envelope.
    These references do not independently confer authority.
    """

    deployment_id: str
    instance_id: str
    kind: str
    operation: str
    request_id: str
    forge_instance_id: str | None = None
    account_id: str | None = None
    namespace: str | None = None
    native_id: str | None = None
    project_id: str | None = None
    generation_id: str | None = None
    scanner_instance_id: str | None = None
    analyzer_id: str | None = None

    def __post_init__(self) -> None:
        """Reject unknown operations and inconsistent identity scopes.

        :raises CredentialAuthorizationError: Context is malformed or mixes
            incompatible operation scopes.
        """
        if (not all(_identifier(v) for v in (
                self.deployment_id, self.instance_id, self.request_id))
                or type(self.kind) is not str or self.kind not in _OPERATIONS
                or type(self.operation) is not str
                or self.operation not in _OPERATIONS[self.kind]):
            raise CredentialAuthorizationError("invalid credential operation context")
        if self.kind == "forge":
            if (not _identifier(self.forge_instance_id) or not _identifier(self.account_id)
                    or not _text(self.namespace, 1024)
                    or any(c in self.namespace for c in "\\*?[]")
                    or any(p in (".", "..") or not _text(p, 255)
                           for p in self.namespace.split("/"))
                    or any(v is not None for v in (self.project_id, self.generation_id,
                                                   self.scanner_instance_id, self.analyzer_id))):
                raise CredentialAuthorizationError("invalid forge credential context")
            if ((self.operation == "discover_repositories" and self.native_id is not None)
                    or (self.operation != "discover_repositories"
                        and not _text(self.native_id, 1024))):
                raise CredentialAuthorizationError("invalid forge repository context")
        elif self.kind == "consumer" and self.operation == "provision":
            if (not _uuid(self.project_id) or any(v is not None for v in (
                    self.forge_instance_id, self.account_id, self.namespace, self.native_id,
                    self.generation_id, self.scanner_instance_id, self.analyzer_id))):
                raise CredentialAuthorizationError("invalid shared consumer credential context")
        elif (any(v is not None for v in (self.forge_instance_id, self.account_id,
                                           self.namespace, self.native_id))
              or not _uuid(self.project_id) or not _uuid(self.generation_id)):
            raise CredentialAuthorizationError("invalid observation credential context")
        elif self.kind == "consumer":
            if not _identifier(self.scanner_instance_id) or not _text(self.analyzer_id, 1024):
                raise CredentialAuthorizationError("invalid consumer stream context")
        elif self.scanner_instance_id is not None or self.analyzer_id is not None:
            raise CredentialAuthorizationError("invalid scanner credential context")


@dataclass(frozen=True, slots=True)
class CredentialGrant:
    """Carry the reference approved by trusted policy for one exact context.

    Construct only after independent current authorization, including endpoint,
    repository/lifecycle and destination policy.  This record is a consistency
    check, not an unforgeable token or independent proof of authorization.
    """

    context: OperationContext
    credential_id: str

    def __post_init__(self) -> None:
        """Reject invalid or scanner credential grants.

        :raises CredentialAuthorizationError: Invalid context or reference.
        """
        if (type(self.context) is not OperationContext or self.context.kind == "scanner"
                or not _identifier(self.credential_id)):
            raise CredentialAuthorizationError("invalid scoped credential grant")


class CredentialProvider(Protocol):
    """Application-owned port for current externally managed credentials.

    Implementations must enforce their own reference/context authorization and
    must not cache obsolete values or broaden the requested scope on failure.
    Concrete environment or Jenkins integration remains outside this module.
    """

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Retrieve one current credential for the exact authorized context.

        :param credential_id: External opaque reference, not the secret value.
        :param context: Independently authorized invocation attempt.
        :returns: Current secret string, or None if unavailable or unauthorized.
        :raises Exception: Provider failure; the caller suppresses raw details.
        """
        ...


class ChildEnvironment(Mapping[str, str]):
    """Sensitive environment mapping for immediate subprocess use only.

    The representation is intentionally opaque and pickling is prohibited.
    Explicit mapping access necessarily exposes values to the process caller;
    never convert this object to persisted metadata, a dict for logging, or
    request JSON.  This is not memory isolation or guaranteed zeroization.
    """

    __slots__ = ("_values",)

    def __init__(self, values: Mapping[str, str]) -> None:
        """Copy the builder's validated environment, without ambient defaults.

        :param values: Validated sensitive mapping from the trusted builder.
        """
        self._values = dict(values)

    def __getitem__(self, key: str) -> str:
        """Return an explicitly requested child environment value.

        :param key: Environment variable name.
        :returns: Exact value, potentially sensitive.
        :raises KeyError: Name was not supplied.
        """
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        """Iterate over explicitly supplied environment names.

        :returns: Iterator over variable names, not values.
        """
        return iter(self._values)

    def __len__(self) -> int:
        """Return the number of child environment entries.

        :returns: Number of supplied variables.
        """
        return len(self._values)

    def __repr__(self) -> str:
        """Return a fixed representation without environment data.

        :returns: Constant redacted representation.
        """
        return "<ChildEnvironment redacted>"

    def __reduce_ex__(self, protocol: int) -> object:
        """Reject accidental pickling of a sensitive environment.

        :param protocol: Requested pickle protocol, ignored.
        :raises TypeError: Always; this mapping must not be serialized.
        """
        raise TypeError("child environment must not be serialized")


def _absolute_path(value: str) -> bool:
    """Check lexical absolute non-root POSIX directory form.

    :param value: Explicit caller-supplied directory.
    :returns: Whether the path has no empty, dot, parent or backslash components.
    """
    return (value.startswith("/") and "\\" not in value
            and all(p not in ("", ".", "..") for p in value[1:].split("/")))


def _nonsecret_environment(values: Mapping[str, str]) -> dict[str, str]:
    """Copy only permitted, explicitly supplied nonsecret values.

    :param values: Trusted caller-selected nonsecret environment settings.
    :returns: Independent validated mapping, with no inherited variables.
    :raises EnvironmentValidationError: Unknown name or unsafe lexical value.
    """
    if not isinstance(values, Mapping):
        raise EnvironmentValidationError("invalid child environment settings")
    result = {}
    for key, value in values.items():
        if type(key) is not str or key not in _NONSECRET_NAMES or not _text(value, 4096):
            raise EnvironmentValidationError("invalid child environment setting")
        if key == "PATH":
            valid = all(_absolute_path(p) for p in value.split(":"))
        elif key in ("HOME", "TMPDIR"):
            valid = _absolute_path(value)
        else:
            valid = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@-]*", value) is not None
        if not valid:
            raise EnvironmentValidationError("invalid child environment value")
        result[key] = value
    return result


def build_child_environment(
    context: OperationContext, *, nonsecret: Mapping[str, str],
    credential_id: str | None = None, grant: CredentialGrant | None = None,
    provider: CredentialProvider | None = None,
) -> ChildEnvironment:
    """Build a fresh minimal environment for one explicitly authorized attempt.

    The caller independently authorizes the full operation, checks the
    selected instance and exact request against context, and supplies trusted
    nonsecret paths and settings.  Matching a grant does not perform policy
    evaluation.  No fallback, inherited environment, or caller-selected secret
    variable name exists.  A scanner cannot request or receive a grant.
    Resolve a forge or consumer credential afresh after all checks pass.

    :param context: Exact invocation identity and scope.
    :param nonsecret: Explicit allowed nonsecret values; no implicit defaults.
    :param credential_id: Configured reference for the operation, if required.
    :param grant: Current exact-scope authorization for that reference.
    :param provider: Injected trusted resolver, required for forge/consumer.
    :returns: Sensitive mapping for direct child process environment only.
    :raises CredentialAuthorizationError: Missing or mismatched authority.
    :raises CredentialUnavailableError: Provider failure or unusable value.
    :raises EnvironmentValidationError: Invalid nonsecret environment.
    """
    if type(context) is not OperationContext:
        raise CredentialAuthorizationError("invalid credential operation context")
    values = _nonsecret_environment(nonsecret)
    if context.kind == "scanner":
        if credential_id is not None or grant is not None:
            raise CredentialAuthorizationError("scanner credentials are prohibited")
        return ChildEnvironment(values)
    if (not _identifier(credential_id) or type(grant) is not CredentialGrant
            or grant.context != context or grant.credential_id != credential_id
            or provider is None):
        raise CredentialAuthorizationError("missing or mismatched credential authority")
    try:
        secret = provider.resolve(credential_id, context=context)
    except Exception:
        secret = None
    if type(secret) is not str or not secret or any(c in secret for c in "\x00\r\n"):
        raise CredentialUnavailableError("required credential unavailable")
    try:
        valid_size = len(secret.encode("utf-8")) <= 16384
    except UnicodeError:
        valid_size = False
    if not valid_size:
        raise CredentialUnavailableError("required credential unavailable")
    values[CREDENTIAL_ENVIRONMENT_NAME] = secret
    return ChildEnvironment(values)
