"""Define the closed numeric scanner execution-identity contract.

ADR-171 requires explicit non-root UID/GID selection before the corrected
offline scanner profile may execute.  This module validates representation
only.  It does not authorize execution, inspect filesystem ownership, or prove
Docker user-namespace mapping or effective container credentials.
"""

from dataclasses import dataclass

from noctis_lorica.errors import ApplicationError


class ScannerExecutionIdentityError(ApplicationError):
    """Indicate an invalid scanner execution-identity declaration."""


@dataclass(frozen=True, slots=True, repr=False)
class ScannerExecutionIdentity:
    """Represent one explicit non-root numeric scanner UID/GID selection.

    The all-ones value is reserved by common identity APIs and is rejected
    together with root, negative values, Boolean coercion, and text aliases.
    """

    uid: int
    gid: int

    def __post_init__(self) -> None:
        """Reject values that cannot identify the governed non-root profile.

        :raises ScannerExecutionIdentityError: Either numeric ID is unsupported.
        """
        for value in (self.uid, self.gid):
            if type(value) is not int or not 1 <= value <= 4294967294:
                raise ScannerExecutionIdentityError(
                    "invalid numeric scanner execution identity"
                )

    @property
    def docker_user(self) -> str:
        """Return the canonical numeric Docker user selector including group."""
        return f"{self.uid}:{self.gid}"


def parse_execution_identity(value: object) -> ScannerExecutionIdentity:
    """Validate only the closed explicit UID/GID selection without defaults.

    :param value: Candidate decoded identity object.
    :returns: Immutable validated numeric execution identity.
    :raises ScannerExecutionIdentityError: Fields or numeric values are invalid.
    """
    if type(value) is not dict or set(value) != {"uid", "gid"}:
        raise ScannerExecutionIdentityError("invalid scanner execution identity fields")
    return ScannerExecutionIdentity(value["uid"], value["gid"])
