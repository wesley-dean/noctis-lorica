"""Define immutable generation identity and versioned scan manifest contracts.

ADR-090 specifies the trusted provenance record outside the original report
tree. This pure boundary validates declarations and their consistency; it
does not inspect files, run tools, allocate durable state, or prove that
reported observations or checksums are true.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.observation_protocol import _COMPLETE, _REASONS, _digest, _identity, _path, _text, _token
from noctis_lorica.scanner_execution_identity import parse_execution_identity

MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_INVENTORY_ENTRIES = 100_000
MAX_ANALYZERS = 10_000
MAX_SAFE_INTEGER = 9_007_199_254_740_991

_FIELDS_V1 = frozenset({
    "schema_version", "deployment_id", "run_id", "project_id", "scanner_instance_id",
    "generation_id", "source", "plugin", "tool", "configuration", "scope", "started_at",
    "finished_at", "execution", "outcome", "analyzers", "artifacts", "inventory",
})
_FIELDS_V2 = _FIELDS_V1 | {"execution_identity"}


class ManifestValidationError(ApplicationError):
    """Indicate invalid or inconsistent generation manifest declarations."""


def _uuid(value: object) -> str:
    """Validate a canonical non-nil application UUID without allocating it.

    :param value: Candidate application-owned identity.
    :returns: Unmodified canonical UUID.
    :raises ManifestValidationError: Invalid or nil UUID.
    """
    if type(value) is not str:
        raise ManifestValidationError("invalid generation identity")
    try:
        parsed = UUID(value)
    except ValueError:
        raise ManifestValidationError("invalid generation identity") from None
    if not parsed.int or str(parsed) != value:
        raise ManifestValidationError("invalid generation identity")
    return value


@dataclass(frozen=True, slots=True, repr=False)
class GenerationIdentity:
    """Bind one attempt to its deployment, run, project and scanner.

    The independent generation UUID is never a revision or ordering token.
    Durable allocation, collision checks and publication remain caller
    responsibilities. Retrying a scan allocates a new generation identity;
    reusing already published evidence preserves its existing identity.
    """

    deployment_id: str
    run_id: str
    project_id: str
    scanner_instance_id: str
    generation_id: str

    def __post_init__(self) -> None:
        """Reject malformed or overlapping identity roles.

        :raises ManifestValidationError: Invalid identifiers or UUIDs.
        """
        try:
            _token(self.deployment_id)
            _token(self.scanner_instance_id)
            identifiers = {_uuid(self.run_id), _uuid(self.project_id), _uuid(self.generation_id)}
            if len(identifiers) != 3:
                raise ManifestValidationError("generation identity roles must be distinct")
        except ApplicationError:
            raise ManifestValidationError("invalid generation identity") from None


def new_generation_identity(deployment_id: str, run_id: str, project_id: str,
                            scanner_instance_id: str) -> GenerationIdentity:
    """Allocate a fresh UUIDv4 candidate for one new scan attempt.

    Allocation here is in memory only. The caller must reject durable
    collisions under applicable coordination and never overwrite a record.

    :param deployment_id: Current independently selected deployment.
    :param run_id: Existing or allocated run UUID.
    :param project_id: Current application-owned project UUID.
    :param scanner_instance_id: Selected configured scanner instance.
    :returns: New generation identity candidate.
    :raises ManifestValidationError: Invalid identity inputs or role collision.
    """
    return GenerationIdentity(deployment_id, run_id, project_id, scanner_instance_id, str(uuid4()))


def _object(value: object, fields: set[str] | frozenset[str]) -> dict:
    """Require an exact decoded object shape.

    :param value: Candidate decoded JSON object.
    :param fields: Exact required fields.
    :returns: Validated object.
    :raises ManifestValidationError: Unknown or missing members.
    """
    if type(value) is not dict or value.keys() != fields:
        raise ManifestValidationError("invalid manifest fields")
    return value


def _array(value: object, limit: int) -> list:
    """Require a bounded JSON array without accepting arbitrary iterables.

    :param value: Candidate decoded array.
    :param limit: Inclusive maximum number of entries.
    :returns: Original array for further validation.
    :raises ManifestValidationError: Invalid array or excessive count.
    """
    if type(value) is not list or len(value) > limit:
        raise ManifestValidationError("invalid manifest array")
    return value


def _integer(value: object) -> bool:
    """Check an exact interoperable nonnegative JSON integer.

    :param value: Candidate file size or findings count.
    :returns: Whether the value meets the version-one integer bounds.
    """
    return type(value) is int and 0 <= value <= MAX_SAFE_INTEGER


def _timestamp(value: object) -> datetime:
    """Validate fixed-width UTC observation time, not a sequence number.

    :param value: Candidate UTC timestamp.
    :returns: Parsed timezone-aware datetime.
    :raises ManifestValidationError: Invalid timestamp syntax or date.
    """
    if (type(value) is not str or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value) is None):
        raise ManifestValidationError("invalid manifest timestamp")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        raise ManifestValidationError("invalid manifest timestamp") from None


def _unique_text(value: object, *, nonempty: bool = False) -> list:
    """Validate bounded distinct metadata strings in declared order.

    :param value: Candidate decoded array.
    :param nonempty: Require at least one element when true.
    :returns: Original ordered array.
    :raises ApplicationError: Invalid or duplicate metadata.
    """
    items = _array(value, MAX_ANALYZERS)
    texts = [_text(item) for item in items]
    if (nonempty and not texts) or len(set(texts)) != len(texts):
        raise ManifestValidationError("invalid manifest scope or expected coverage")
    return items


def _provenance(value: dict) -> GenerationIdentity:
    """Validate independently supplied attempt identity and source/tool provenance.

    Container image digest and effective configuration digest are required
    even for a failed attempt. Only failure may explicitly lack the actual
    tool version. No mutable tag or branch substitutes for an exact digest.

    :param value: Closed manifest object.
    :returns: Validated generation identity.
    :raises ApplicationError: Missing or invalid provenance.
    """
    identity = GenerationIdentity(**{key: value[key] for key in
        ("deployment_id", "run_id", "project_id", "scanner_instance_id", "generation_id")})
    source = _object(value["source"], {"forge_instance_id", "native_id", "namespace", "name", "branch", "revision"})
    _token(source["forge_instance_id"])
    for key in ("native_id", "namespace", "name", "branch"):
        _text(source[key])
    _identity({"project_id": identity.project_id, "generation_id": identity.generation_id,
               "revision": source["revision"]})
    plugin = _object(value["plugin"], {"plugin_id", "version", "contract_version",
                                       "manifest_sha256", "executable_sha256"})
    _token(plugin["plugin_id"])
    _text(plugin["version"])
    if type(plugin["contract_version"]) is not int or plugin["contract_version"] != 1:
        raise ManifestValidationError("unsupported scanner contract version")
    _digest(plugin["manifest_sha256"])
    _digest(plugin["executable_sha256"])
    tool = _object(value["tool"], {"name", "version", "image_digest"})
    _text(tool["name"])
    if tool["version"] is not None or value["outcome"] != "failure":
        _text(tool["version"])
    _digest(tool["image_digest"])
    config = _object(value["configuration"], {"identity", "sha256"})
    _text(config["identity"])
    _digest(config["sha256"])
    if _timestamp(value["finished_at"]) < _timestamp(value["started_at"]):
        raise ManifestValidationError("manifest observation times reversed")
    return identity


def _coverage(value: dict, *, version: int = 1) -> dict[str, dict]:
    """Validate expected analyzer coverage and conservative attempt outcomes.

    Failure without a trustworthy scanner result retains unknown observations
    instead of claiming successful zero counts or known SARIF support.
    Partial and success follow the existing scanner protocol semantics.

    :param value: Closed manifest object.
    :returns: Analyzer records indexed by exact native analyzer ID.
    :raises ApplicationError: Inconsistent or missing coverage evidence.
    """
    scope = _object(value["scope"], {"include", "exclude", "expected_analyzers"})
    _unique_text(scope["include"])
    _unique_text(scope["exclude"])
    expected = _unique_text(scope["expected_analyzers"], nonempty=True)
    outcome, execution = value["outcome"], value["execution"]
    if outcome not in ("success", "partial", "failure") or execution not in ("completed", "failed", "unknown"):
        raise ManifestValidationError("invalid scan attempt outcome")
    if outcome != "failure" and execution == "unknown":
        raise ManifestValidationError("unknown execution cannot establish structured observation")
    records = {}
    analyzer_fields = {"analyzer_id", "status", "reason", "findings_count", "sarif_supported",
                       "analyzer_version", "rule_version", "database_version"}
    if version == 2:
        analyzer_fields.add("intelligence_sha256")
    for item in _array(value["analyzers"], MAX_ANALYZERS):
        row = _object(item, analyzer_fields)
        analyzer = _text(row["analyzer_id"])
        status, count, support = row["status"], row["findings_count"], row["sarif_supported"]
        if (type(status) is not str or status not in _REASONS or row["reason"] != _REASONS[status]
                or analyzer in records):
            raise ManifestValidationError("invalid analyzer coverage")
        if status == "complete":
            if not _integer(count):
                raise ManifestValidationError("invalid complete findings count")
        elif count is not None:
            raise ManifestValidationError("incomplete finding count must be unknown")
        if type(support) is not bool and not (outcome == "failure" and status in ("failed", "unknown") and support is None):
            raise ManifestValidationError("unknown SARIF support")
        if outcome == "failure" and status not in ("failed", "unknown", "excluded", "inapplicable"):
            raise ManifestValidationError("failure cannot assert structured analyzer evidence")
        for key in ("analyzer_version", "rule_version", "database_version"):
            if row[key] is not None:
                _text(row[key])
        if version == 2 and row["intelligence_sha256"] is not None:
            _digest(row["intelligence_sha256"])
        records[analyzer] = row
    if list(records) != expected:
        raise ManifestValidationError("missing, unexpected or reordered analyzer coverage")
    complete = execution == "completed" and all(row["status"] in _COMPLETE for row in records.values())
    if complete != (outcome == "success") or (outcome == "failure" and execution == "completed"):
        raise ManifestValidationError("inconsistent scan attempt outcome")
    return records


def _inventory(value: object) -> dict[str, dict]:
    """Validate the complete declared report-tree file and directory inventory.

    Lexical containment, parent presence and uniqueness are checked here.
    Actual completeness, link safety, byte sizes and hashes must be checked
    by trusted filesystem preservation and verification.

    :param value: Declared ordered inventory.
    :returns: Records indexed by original relative path.
    :raises ApplicationError: Invalid path, size, digest or tree structure.
    """
    records = {}
    for item in _array(value, MAX_INVENTORY_ENTRIES):
        row = _object(item, {"path", "kind", "size", "sha256"})
        path = _path(row["path"], absolute=False)
        if path in records:
            raise ManifestValidationError("duplicate inventory path")
        if row["kind"] == "file":
            if not _integer(row["size"]):
                raise ManifestValidationError("invalid inventory file size")
            _digest(row["sha256"])
        elif row["kind"] != "directory" or row["size"] is not None or row["sha256"] is not None:
            raise ManifestValidationError("invalid inventory entry kind")
        records[path] = row
    if list(records) != sorted(records):
        raise ManifestValidationError("inventory paths must be ordered")
    for path in records:
        parent, separator, _ = path.rpartition("/")
        if separator and (parent not in records or records[parent]["kind"] != "directory"):
            raise ManifestValidationError("inventory parent directory missing")
    return records


def _artifacts(value: object, records: dict[str, dict], inventory: dict[str, dict]) -> None:
    """Cross-check declared artifact roles against coverage and file inventory.

    References never select or remove files from preservation. A reference
    to an incomplete analyzer is not authority to consume the artifact.

    :param value: Declared original relative artifact references.
    :param records: Validated analyzer coverage indexed by native ID.
    :param inventory: Validated declared tree indexed by original path.
    :raises ApplicationError: Invalid or inconsistent artifact reference.
    """
    paths, individual = [], set()
    seen = set()
    for item in _array(value, MAX_INVENTORY_ENTRIES):
        artifact = _object(item, {"path", "role", "analyzer_id"})
        path = _path(artifact["path"], absolute=False)
        role, analyzer = artifact["role"], artifact["analyzer_id"]
        if (path in seen or path not in inventory or inventory[path]["kind"] != "file"
                or role not in ("individual_sarif", "aggregate_sarif", "auxiliary", "diagnostic")):
            raise ManifestValidationError("invalid artifact file reference")
        paths.append(path)
        seen.add(path)
        if analyzer is not None and _text(analyzer) not in records:
            raise ManifestValidationError("unknown artifact analyzer")
        if role == "individual_sarif":
            if analyzer is None or analyzer in individual or records[analyzer]["sarif_supported"] is not True:
                raise ManifestValidationError("invalid individual SARIF reference")
            individual.add(analyzer)
        elif role == "aggregate_sarif" and analyzer is not None:
            raise ManifestValidationError("invalid aggregate SARIF reference")
    if paths != sorted(paths):
        raise ManifestValidationError("artifact paths must be ordered")
    for analyzer, row in records.items():
        if row["status"] == "complete" and row["sarif_supported"] and analyzer not in individual:
            raise ManifestValidationError("complete analyzer SARIF reference missing")


@dataclass(frozen=True, slots=True, repr=False)
class ScanManifest:
    """Retain immutable canonical bytes of one validated provenance declaration.

    Use the public build or parse functions to construct validated records.
    Direct construction is not proof of validation or publication. The
    digest identifies these canonical bytes, not the actual report tree.
    """

    identity: GenerationIdentity
    record: bytes

    @property
    def sha256(self) -> str:
        """Return the SHA-256 of the exact canonical manifest bytes."""
        return hashlib.sha256(self.record).hexdigest()

    def document(self) -> dict:
        """Return a fresh decoded copy without exposing mutable internal state."""
        return json.loads(self.record)


def build_manifest(value: object, *, known_credentials: tuple[str, ...] = ()) -> ScanManifest:
    """Validate one decoded declaration and produce immutable canonical JSON.

    Trusted composition supplies actual provenance and the complete file
    inventory independently. No ambient secrets or raw report contents
    are inspected. Known credentials already available to the authorized
    caller may be supplied for the existing bounded disclosure guard.

    :param value: Decoded version-one or version-two manifest declaration.
    :param known_credentials: Explicit known credential values, never persisted.
    :returns: Validated canonical manifest record and identity.
    :raises ManifestValidationError: Invalid declaration, limit or disclosure.
    """
    try:
        guard_nonsecret_json(value, known_credentials=known_credentials)
        if type(value) is not dict or type(value.get("schema_version")) is not int:
            raise ManifestValidationError("unsupported manifest schema version")
        version = value["schema_version"]
        fields = {1: _FIELDS_V1, 2: _FIELDS_V2}.get(version)
        if fields is None:
            raise ManifestValidationError("unsupported manifest schema version")
        manifest = _object(value, fields)
        if version == 2:
            parse_execution_identity(manifest["execution_identity"])
        identity = _provenance(manifest)
        records = _coverage(manifest, version=version)
        inventory = _inventory(manifest["inventory"])
        _artifacts(manifest["artifacts"], records, inventory)
        document = json.dumps(manifest, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                              allow_nan=False).encode("ascii")
        if len(document) > MAX_MANIFEST_BYTES:
            raise ManifestValidationError("manifest exceeds byte limit")
        return ScanManifest(identity, document)
    except (ApplicationError, ValueError, TypeError, KeyError, RecursionError):
        raise ManifestValidationError("invalid or inconsistent scan manifest") from None


def parse_manifest(document: bytes, *, known_credentials: tuple[str, ...] = ()) -> ScanManifest:
    """Strictly decode bounded UTF-8 JSON and validate a supported declaration.

    Duplicate members, invalid Unicode and nonfinite numbers fail closed.
    Accepted noncanonical formatting is represented by canonical bytes;
    parsing does not rewrite the supplied bytes or verify their integrity.

    :param document: Complete bounded manifest JSON bytes.
    :param known_credentials: Explicit already-known credential values.
    :returns: Validated canonical manifest representation.
    :raises ManifestValidationError: Invalid, oversized or inconsistent manifest.
    """
    if type(document) is not bytes or not 1 <= len(document) <= MAX_MANIFEST_BYTES:
        raise ManifestValidationError("invalid manifest byte length")
    try:
        return build_manifest(_decode(document), known_credentials=known_credentials)
    except ApplicationError:
        raise ManifestValidationError("invalid or inconsistent scan manifest") from None
