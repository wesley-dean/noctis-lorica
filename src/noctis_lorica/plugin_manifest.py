"""Validate inert plugin installation metadata under ADR-039.

This boundary accepts bytes, not an already-decoded object, so duplicate JSON
members and encoding errors cannot disappear before validation.  It performs
no filesystem access, dependency lookup, credential resolution, or execution.
A valid manifest describes an implementation; it does not establish trust,
installation containment, executable availability, or operation conformance.
"""

import json
import re
from dataclasses import dataclass
from typing import NoReturn

from noctis_lorica.errors import ApplicationError

# A discovery adapter must also bound reads before allocating the input bytes.
MAX_MANIFEST_BYTES = 65536

# Shared lexical forms intentionally exclude whitespace and control characters.
_IDENTIFIER = r"[a-z0-9]+(?:[-._][a-z0-9]+)*"
_TOKEN = r"[A-Za-z0-9_][A-Za-z0-9._+-]*"
_VERSION = r"[A-Za-z0-9][A-Za-z0-9._+-]*"
_NAME = r"[!-~](?:[ -~]*[!-~])?"
_ENTRYPOINT = rf"{_TOKEN}(?:/{_TOKEN})*"
_FIELDS = frozenset({
    "schema_version", "id", "name", "version", "type", "contract_version",
    "entrypoint", "capabilities", "requirements",
})
_KINDS = ("forge", "scanner", "consumer")


class ManifestValidationError(ApplicationError):
    """Indicate malformed or invalid installation metadata."""


class ManifestCompatibilityError(ManifestValidationError):
    """Indicate an unsupported manifest or execution-contract version."""


@dataclass(frozen=True, slots=True)
class PluginManifest:
    """Represent the immutable fields returned by successful manifest parsing.

    ``plugin_id`` and ``kind`` correspond to JSON ``id`` and ``type``;
    ``required_executables`` corresponds to ``requirements.executables``.
    Tuples preserve declaration order without exposing mutable JSON arrays.
    The implementation version is an opaque identifier, not a comparison key.
    Direct construction is not validation; use :func:`parse_manifest` for
    external data.  None of these fields grants execution authority.
    """

    schema_version: int
    plugin_id: str
    name: str
    version: str
    kind: str
    contract_version: int
    entrypoint: str
    capabilities: tuple[str, ...]
    required_executables: tuple[str, ...]


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous JSON objects before member names can be overwritten.

    :param pairs: Decoded member pairs in their original order.
    :returns: Object containing each member exactly once.
    :raises ManifestValidationError: A member name occurs more than once.
    """
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ManifestValidationError("duplicate JSON member")
        result[key] = value
    return result


def _reject_constant(value: str) -> NoReturn:
    """Reject non-JSON numeric extensions supported by Python's decoder.

    :param value: Decoder-provided constant; never included in diagnostics.
    :raises ManifestValidationError: Always; the constant is not JSON.
    """
    raise ManifestValidationError("invalid JSON constant")


def _object(value: object, fields: frozenset[str], label: str) -> dict[str, object]:
    """Require an object with exactly the specified member names.

    :param value: Decoded JSON value, not trusted by virtue of decoding.
    :param fields: Complete allowed and required member set.
    :param label: Developer-controlled field label for errors.
    :returns: Object with the required shape.
    :raises ManifestValidationError: Wrong type or missing/unknown members.
    """
    if not isinstance(value, dict) or value.keys() != fields:
        raise ManifestValidationError(f"invalid {label} fields")
    return value


def _version(value: object, label: str) -> int:
    """Require the exact supported integer version, excluding booleans.

    :param value: Decoded version member.
    :param label: Developer-controlled version field name.
    :returns: Supported version number, currently one.
    :raises ManifestValidationError: Version is not a positive JSON integer.
    :raises ManifestCompatibilityError: Version is positive but unsupported.
    """
    if type(value) is not int or value < 1:
        raise ManifestValidationError(f"invalid {label}")
    if value != 1:
        raise ManifestCompatibilityError(f"unsupported {label}")
    return value


def _string(value: object, pattern: str, limit: int, label: str) -> str:
    """Validate a string without normalization or reflection of its contents.

    :param value: Decoded JSON value.
    :param pattern: Complete developer-controlled lexical pattern.
    :param limit: Maximum number of characters, checked before matching.
    :param label: Developer-controlled diagnostic field name.
    :returns: Original validated string.
    :raises ManifestValidationError: Wrong type, length, or lexical form.
    """
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or re.fullmatch(pattern, value) is None):
        raise ManifestValidationError(f"invalid {label}")
    return value


def _tokens(value: object, pattern: str, minimum: int, label: str) -> tuple[str, ...]:
    """Validate a bounded, unique list of declarations without resolving it.

    :param value: Decoded JSON array.
    :param pattern: Lexical form of each declaration.
    :param minimum: Minimum permitted entry count.
    :param label: Developer-controlled diagnostic field name.
    :returns: Immutable entries in declaration order.
    :raises ManifestValidationError: Invalid array, token, or duplicate.
    """
    if not isinstance(value, list) or not minimum <= len(value) <= 128:
        raise ManifestValidationError(f"invalid {label} array")
    entries = tuple(_string(item, pattern, 128, label) for item in value)
    if len(set(entries)) != len(entries):
        raise ManifestValidationError(f"duplicate {label} entry")
    return entries


def parse_manifest(document: bytes) -> PluginManifest:
    """Decode and validate a complete version-one UTF-8 manifest.

    Only a single strict JSON object with the documented fields is accepted.
    Versions are checked before the version-specific member set.  Entry paths
    are checked lexically, never resolved; a later discovery adapter must
    enforce trusted roots, containment, and actual executable properties.
    Failure messages contain only developer-controlled text.  The caller
    must still honor ADR-038 when presenting exceptions or their context.

    :param document: Complete raw manifest bytes, at most 65536 bytes.
    :returns: Immutable validated installation metadata in declaration order.
    :raises ManifestValidationError: Invalid encoding, JSON, size, or fields.
    :raises ManifestCompatibilityError: Unsupported positive integer version.
    """
    if not isinstance(document, bytes) or len(document) > MAX_MANIFEST_BYTES:
        raise ManifestValidationError("invalid manifest input or size")
    try:
        value = json.loads(
            document.decode("utf-8"), object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (ValueError, RecursionError):
        # Decoder exceptions can retain the complete source document.
        raise ManifestValidationError("invalid manifest JSON") from None
    return _validate_fields(value)


def validate_manifest(manifest: PluginManifest) -> PluginManifest:
    """Revalidate typed metadata before accepting a registry observation.

    A dataclass constructor is not a validation boundary.  Require immutable
    built-in field types, then reuse the decoded-field checks.  This cannot
    establish the original raw-document size, encoding, duplicate-member
    status, or filesystem provenance; discovery must already establish those.

    :param manifest: In-memory metadata supplied by a discovery collaborator.
    :returns: Fresh validated immutable metadata.
    :raises ManifestValidationError: Invalid typed fields or metadata shape.
    :raises ManifestCompatibilityError: Unsupported positive integer version.
    """
    if type(manifest) is not PluginManifest:
        raise ManifestValidationError("invalid manifest record")
    strings = (manifest.plugin_id, manifest.name, manifest.version,
               manifest.kind, manifest.entrypoint)
    arrays = (manifest.capabilities, manifest.required_executables)
    if any(type(item) is not str for item in strings) or any(
        type(items) is not tuple or len(items) > 128
        or any(type(item) is not str for item in items) for items in arrays
    ):
        raise ManifestValidationError("invalid manifest record fields")
    return _validate_fields({
        "schema_version": manifest.schema_version,
        "id": manifest.plugin_id,
        "name": manifest.name,
        "version": manifest.version,
        "type": manifest.kind,
        "contract_version": manifest.contract_version,
        "entrypoint": manifest.entrypoint,
        "capabilities": list(manifest.capabilities),
        "requirements": {"executables": list(manifest.required_executables)},
    })


def _validate_fields(value: object) -> PluginManifest:
    """Apply the shared version-one field policy to decoded metadata.

    :param value: Decoded object or explicitly reconstructed typed fields.
    :returns: Immutable metadata satisfying the version-one field contract.
    :raises ManifestValidationError: Invalid fields or object shape.
    :raises ManifestCompatibilityError: Unsupported positive integer version.
    """
    if not isinstance(value, dict):
        raise ManifestValidationError("invalid manifest object")
    schema_version = _version(value.get("schema_version"), "schema_version")
    contract_version = _version(value.get("contract_version"), "contract_version")
    fields = _object(value, _FIELDS, "manifest")
    kind = fields["type"]
    if not isinstance(kind, str) or kind not in _KINDS:
        raise ManifestValidationError("invalid plugin type")
    requirements = _object(fields["requirements"], frozenset({"executables"}),
                           "requirements")
    return PluginManifest(
        schema_version=schema_version,
        plugin_id=_string(fields["id"], _IDENTIFIER, 128, "id"),
        name=_string(fields["name"], _NAME, 128, "name"),
        version=_string(fields["version"], _VERSION, 128, "version"),
        kind=kind,
        contract_version=contract_version,
        entrypoint=_string(fields["entrypoint"], _ENTRYPOINT, 1024, "entrypoint"),
        capabilities=_tokens(fields["capabilities"], _IDENTIFIER, 1, "capabilities"),
        required_executables=_tokens(requirements["executables"], _TOKEN, 0,
                                     "required executables"),
    )
