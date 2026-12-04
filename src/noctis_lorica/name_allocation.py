"""Select portable project-name candidates under ADR-063 without side effects.

The caller supplies the complete occupied-name collection, including historic
reservations, explicit claims and destination observations as applicable.
Selection is not durable allocation, destination validation or authorization.
"""

import re
import unicodedata

from noctis_lorica.errors import ConfigurationError

# Bound automatically generated names, including any numeric suffix.
MAX_AUTOMATIC_NAME_LENGTH = 128
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


class NameAllocationError(ConfigurationError):
    """Indicate invalid naming input or an explicit name conflict safely."""


def _text(value: object, limit: int) -> str:
    """Validate opaque text without reflecting its contents in diagnostics.

    :param value: Source or preferred name.
    :param limit: Maximum character count.
    :returns: Original validated text.
    :raises NameAllocationError: Invalid text.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or value != value.strip()
            or any(unicodedata.category(char).startswith("C") for char in value)):
        raise NameAllocationError("invalid project naming text")
    return value


def default_slug(repository_name: str) -> str:
    """Derive a bounded ASCII slug from a single repository name component.

    Map ASCII uppercase to lowercase, replace runs of other characters with
    one hyphen, trim separators and use project if no ASCII alphanumerics
    remain. Do not transliterate or use namespace, account or installation.

    :param repository_name: Observed ADR-044 repository basename.
    :returns: Portable automatic base, not an assigned name.
    :raises NameAllocationError: Invalid source name component.
    """
    name = _text(repository_name, 255)
    if name in (".", "..") or "/" in name or "\\" in name:
        raise NameAllocationError("invalid source name component")
    slug = re.sub(r"[^a-z0-9]+", "-", name.translate(_ASCII_LOWER)).strip("-")
    return slug[:MAX_AUTOMATIC_NAME_LENGTH].rstrip("-") or "project"


def _occupied_keys(occupied: tuple[str, ...] | frozenset[str]) -> set[str]:
    """Build conservative ASCII-case-insensitive occupancy keys.

    Preserve all other characters exactly, including in nonportable names
    from earlier reservations or destination observations. Do not slugify
    occupied names: that could conflate unrelated explicit names.

    :param occupied: Finite immutable collection of all occupied names.
    :returns: Fresh set of comparison keys.
    :raises NameAllocationError: Invalid collection or non-string entry.
    """
    if type(occupied) not in (tuple, frozenset) or any(type(name) is not str for name in occupied):
        raise NameAllocationError("invalid occupied name collection")
    return {name.translate(_ASCII_LOWER) for name in occupied}


def select_automatic_name(repository_name: str, *, occupied: tuple[str, ...] | frozenset[str]) -> str:
    """Select the first free base or positive decimal-suffixed candidate.

    Shorten the base as needed to reserve suffix space. With N distinct
    occupied keys, at most N+1 distinct candidates need inspection. Only
    call this for a new assignment, never to regenerate a persisted one.

    :param repository_name: Observed repository basename.
    :param occupied: Complete occupied-name collection, including reservations.
    :returns: First available candidate within the supplied local comparison policy.
    :raises NameAllocationError: Invalid inputs or exhausted candidate space.
    """
    base = default_slug(repository_name)
    keys = _occupied_keys(occupied)
    if base not in keys:
        return base
    for number in range(1, len(keys) + 1):
        suffix = f"-{number}"
        prefix = base[:MAX_AUTOMATIC_NAME_LENGTH - len(suffix)].rstrip("-")
        if not prefix:
            break
        candidate = prefix + suffix
        if candidate not in keys:
            return candidate
    raise NameAllocationError("automatic name candidate space exhausted")


def select_explicit_name(requested: str, *, occupied: tuple[str, ...] | frozenset[str]) -> str:
    """Check a new explicit name request without normalizing or suffixing it.

    Accept the ADR-052 opaque declaration grammar. Destination-specific
    syntax and maximum length must still be checked before allocation.
    An existing retained assignment is not a new request for this function.

    :param requested: Exact preferred-name declaration from ADR-062.
    :param occupied: Complete occupied-name collection, including reservations.
    :returns: Original requested spelling if free under the local policy.
    :raises NameAllocationError: Invalid declaration or occupied name.
    """
    name = _text(requested, 1024)
    if name.translate(_ASCII_LOWER) in _occupied_keys(occupied):
        raise NameAllocationError("explicit name conflicts with an occupied name")
    return name
