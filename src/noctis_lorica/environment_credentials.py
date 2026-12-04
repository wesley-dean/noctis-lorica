"""Resolve explicitly bound environment credentials for one authorized attempt.

ADR-057 keeps parent environment access outside the application core. No
ambient default, enumeration, caching or fallback is permitted. The caller
must independently authorize the complete operation and protect the supplied
mapping from untrusted mutation.
"""

import re
from collections.abc import Mapping

from noctis_lorica.credentials import CredentialGrant, OperationContext, _identifier
from noctis_lorica.errors import ConfigurationError


class EnvironmentBindingError(ConfigurationError):
    """Indicate invalid nonsecret credential binding metadata."""


class EnvironmentCredentialProvider:
    """Resolve only the exact grant/reference bound to this provider instance.

    Copy binding metadata but retain the explicitly injected environment by
    reference so reads observe current values. The provider is scoped to one
    attempt; a retry requires a new independently authorized grant and provider.
    Do not persist this object or treat it as an independent policy engine.
    """

    __slots__ = ("_grant", "_name", "_environment")

    def __init__(self, *, grant: CredentialGrant, bindings: Mapping[str, str],
                 environment: Mapping[str, str]) -> None:
        """Validate explicit reference-to-variable metadata without reading secrets.

        :param grant: Independently authorized exact per-attempt credential grant.
        :param bindings: Trusted deployment-local reference-to-variable mapping.
        :param environment: Explicit live environment mapping, retained by reference.
        :raises EnvironmentBindingError: Invalid grant, mapping or binding metadata.
        """
        if (type(grant) is not CredentialGrant or not isinstance(bindings, Mapping)
                or not isinstance(environment, Mapping)):
            raise EnvironmentBindingError("invalid environment credential binding")
        names = set()
        selected = None
        for reference, name in bindings.items():
            if (not _identifier(reference) or type(name) is not str or len(name) > 255
                    or re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", name) is None
                    or name in names):
                raise EnvironmentBindingError("invalid environment credential binding")
            names.add(name)
            if reference == grant.credential_id:
                selected = name
        self._grant = grant
        self._name = selected
        self._environment = environment

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Read only the authorized variable, without revealing lookup failures.

        No environment lookup occurs on mismatch or missing binding. The
        existing child environment builder validates the returned transport
        value and translates missing or invalid values to its fixed error.

        :param credential_id: Exact configured reference for this attempt.
        :param context: Exact independently authorized invocation context.
        :returns: Current string value, or None if denied or unavailable.
        """
        if (type(context) is not OperationContext or context != self._grant.context
                or type(credential_id) is not str or credential_id != self._grant.credential_id
                or self._name is None):
            return None
        try:
            value = self._environment[self._name]
        except Exception:
            return None
        return value if type(value) is str else None

    def __repr__(self) -> str:
        """Return a constant representation without binding or secret data.

        :returns: Fixed redacted representation.
        """
        return "<EnvironmentCredentialProvider redacted>"

    def __reduce_ex__(self, protocol: int) -> object:
        """Reject accidental serialization of the retained environment mapping.

        :param protocol: Requested pickle protocol, ignored.
        :raises TypeError: Always; the provider is not serializable.
        """
        raise TypeError("environment credential provider must not be serialized")
