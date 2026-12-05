"""Canonical immutable discovery attempt evidence under ADR-128.

The codec retains admitted normalized observations and original reference
identities, not credential grants, raw responses or current authority.
"""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass

from noctis_lorica.credentials import OperationContext
from noctis_lorica.deployment_loader import _decode
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.discovery_consolidation import consolidate_discovery
from noctis_lorica.discovery_coverage import summarize_discovery_coverage
from noctis_lorica.discovery_dispatch import DiscoveryDispatch
from noctis_lorica.discovery_reconciliation import ReconciledInventory
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.page_coverage import REASONS, parse_page_evidence
from noctis_lorica.plugin_protocol import _ERROR_CODES
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.registry_reader import MAX_PROJECTS
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.run_header import RunHeader, _canonical, _hash, parse_run_header
from noctis_lorica.scan_manifest import _uuid

MAX_INVENTORY_BYTES = 16 * 1024 * 1024
MAX_SCOPES = 10000
_MAX_COUNT = 10000000
_POLICY_REASONS = frozenset(item.value for item in RepositoryPolicyDecision
                            if item is not RepositoryPolicyDecision.ALLOWED)
_ROW_REASONS = _POLICY_REASONS | {"retention_denied"}
_FAILURES = _POLICY_REASONS | {
    "conflicting_observations", "source_authority_incomplete", "historical_source_reserved",
    "name_conflict", "source_authority_changed", "project_authority_incomplete", "unresolved_revision",
}
_EXCLUSIONS = {"source_policy_excluded", "inactive", "project_policy_excluded", "empty_source"}
_SCOPE_FIELDS = {"instance_id", "installation_id", "account_id", "namespace", "status",
                 "reason", "admitted", "exclusions", "page_evidence", "error_codes", "request_id"}
_FIELDS = {"schema_version", "deployment_id", "storage_id", "run_id", "header_sha256",
           "attempt_id", "coverage", "consolidation_complete", "eligible", "availability",
           "exclusions", "failures", "disposition"}


class InventoryError(ApplicationError):
    """Indicate invalid or inconsistent protected inventory evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryInventory:
    """Retain exact canonical bytes for one discovery attempt.

    Direct construction does not validate provenance. Reparse before use;
    a matching digest alone is not independent authorization.
    """

    run_id: str
    attempt_id: str
    record: bytes

    @property
    def sha256(self) -> str:
        """Return the digest of the complete canonical record."""
        return _hash(self.record)

    def document(self) -> dict:
        """Return a fresh protected decoded copy for trusted composition."""
        return json.loads(self.record)


def _object(value: object, fields: set[str]) -> dict:
    """Require a closed decoded record shape."""
    if type(value) is not dict or value.keys() != fields:
        raise InventoryError("invalid inventory fields")
    return value


def _array(value: object, limit: int) -> list:
    """Require a bounded decoded array."""
    if type(value) is not list or len(value) > limit:
        raise InventoryError("invalid inventory array")
    return value


def _count(value: object, *, minimum: int = 0) -> int:
    """Reject Boolean, negative and excessive counts."""
    if type(value) is not int or not minimum <= value <= _MAX_COUNT:
        raise InventoryError("invalid inventory count")
    return value


def _counts(value: object, reasons: frozenset | set) -> int:
    """Validate unique sorted fixed reason counts without reflecting data."""
    keys = []
    total = 0
    for item in _array(value, len(reasons)):
        row = _object(item, {"reason", "count"})
        if type(row["reason"]) is not str or row["reason"] not in reasons:
            raise InventoryError("unknown inventory reason")
        keys.append(row["reason"])
        total += _count(row["count"], minimum=1)
    if keys != sorted(set(keys)) or total > _MAX_COUNT:
        raise InventoryError("invalid inventory reason counts")
    return total


def _configuration(header: RunHeader, validator, known_credentials) -> ForgeConfiguration:
    """Revalidate the original pending-discovery header, never current settings."""
    if (type(header) is not RunHeader or parse_run_header(
            header.record, validate_plugin_settings=validator,
            known_credentials=known_credentials) != header
            or "discovery" not in header.document()["phases"]):
        raise InventoryError("invalid original discovery header")
    return ForgeConfiguration(header.document()["configuration"]["snapshot"]["deployment"],
                              validate_plugin_settings=validator)


def _scope(row: dict) -> tuple:
    """Return the exact configured scope key."""
    return tuple(row[key] for key in ("instance_id", "installation_id", "account_id", "namespace"))


def _coverage(value: object, configuration: ForgeConfiguration) -> dict:
    """Validate original declaration order and bounded observed scope evidence."""
    expected = [(instance, account, namespace) for instance in configuration.instances
                for account in instance["accounts"] for namespace in account["namespaces"]]
    rows = _array(value, MAX_SCOPES)
    if len(rows) != len(expected):
        raise InventoryError("missing expected inventory scopes")
    scopes, requests = {}, set()
    for raw, (instance, account, namespace) in zip(rows, expected):
        row = _object(raw, _SCOPE_FIELDS)
        key = (instance["id"], instance["forge_instance_id"], account["id"], namespace)
        if _scope(row) != key or key in scopes:
            raise InventoryError("unexpected inventory scope")
        status, reason, request = row["status"], row["reason"], row["request_id"]
        admitted = _count(row["admitted"])
        excluded = _counts(row["exclusions"], _ROW_REASONS)
        codes = _array(row["error_codes"], len(_ERROR_CODES))
        if any(type(code) is not str or code not in _ERROR_CODES for code in codes) or codes != sorted(set(codes)):
            raise InventoryError("invalid scope error codes")
        page = row["page_evidence"]
        if status == "missing":
            if reason != "missing_attempt" or request is not None or admitted or excluded or codes or page is not None:
                raise InventoryError("invalid missing scope")
        else:
            context = OperationContext(configuration.deployment_id, key[0], "forge",
                                       "discover_repositories", request, key[1], key[2], key[3])
            if context.request_id in requests:
                raise InventoryError("duplicate discovery request")
            requests.add(request)
            skip = ("instance_disabled" if not configuration.permits_instance(key[0], kind="forge")
                    else "namespace_not_included" if not account["include"]
                    else "namespace_excluded" if "*" in account["exclude"]
                    or namespace + "/*" in account["exclude"] else None)
            if status == "excluded":
                if skip is None or reason != skip or admitted or excluded or codes or page is not None:
                    raise InventoryError("invalid excluded scope")
            elif skip is not None:
                raise InventoryError("disabled scope has observations")
            elif status in ("complete", "complete_empty", "partial", "failed"):
                if status in ("complete", "complete_empty"):
                    if reason != "completed" or codes or any(
                            item["reason"] in ("invalid_observation", "scope_denied", "retention_denied")
                            for item in row["exclusions"]):
                        raise InventoryError("invalid complete scope")
                elif status == "partial":
                    if reason != "incomplete":
                        raise InventoryError("invalid partial scope")
                elif (reason not in REASONS - {"completed"} | {
                        "authorization_denied", "plugin_failure", "attempt_failed"}
                        or admitted or excluded):
                    raise InventoryError("invalid failed scope")
                if page is not None:
                    page = _object(page, {"authentication", "enumeration", "reason", "pages"})
                    outcome = "success" if page["reason"] == "completed" else "partial"
                    evidence = parse_page_evidence(page, outcome=outcome, records=admitted + excluded)
                    if ((status == "failed") != (evidence.enumeration == "not_started")
                            or (status == "failed" and reason != evidence.reason)
                            or (status in ("complete", "complete_empty") and outcome != "success")):
                        raise InventoryError("inconsistent scope page evidence")
                elif status == "failed" and reason in REASONS:
                    raise InventoryError("missing failed page evidence")
                empty = not admitted and not excluded and (page is None or all(
                    item["rows"] == 0 for item in page["pages"]))
                if (status == "complete_empty" and not empty) or (status == "complete" and empty):
                    raise InventoryError("inconsistent complete-empty scope")
            else:
                raise InventoryError("unknown inventory scope status")
        scopes[key] = (row, account["credential_id"])
    return scopes


def _source(value: object) -> SourceBinding:
    """Validate a stable installation/native identity, not a mutable path."""
    row = _object(value, {"forge_instance_id", "native_id"})
    return SourceBinding(row["forge_instance_id"], row["native_id"])


def _availability(value: object) -> dict:
    """Validate unique registry identities and run-relative availability."""
    projects, sources, order = {}, set(), []
    for item in _array(value, MAX_PROJECTS):
        row = _object(item, {"project_id", "source", "status"})
        project = _uuid(row["project_id"])
        source = _source(row["source"])
        if project in projects or source in sources or row["status"] not in ("observed", "unknown"):
            raise InventoryError("invalid availability identity")
        projects[project] = (source, row["status"])
        sources.add(source)
        order.append(project)
    if order != sorted(order):
        raise InventoryError("unordered availability")
    return projects


def _eligible(value: object, configuration: ForgeConfiguration, scopes: dict, projects: dict) -> None:
    """Validate exact resolved candidates and original admitted reference bounds."""
    seen, order, used = set(), [], Counter()
    for item in _array(value, MAX_PROJECTS):
        row = _object(item, {"project_id", "source", "observation", "access"})
        project, source = _uuid(row["project_id"]), _source(row["source"])
        observation = row["observation"]
        if type(observation) is not dict:
            raise InventoryError("invalid candidate observation")
        observation = validate_repository_observation(observation, namespace=observation["namespace"])
        metadata = SourceMetadata(observation["namespace"], observation["name"], observation["archived"])
        if (project in seen or projects.get(project) != (source, "observed")
                or observation["native_id"] != source.native_id or observation["source_state"] != "resolved"):
            raise InventoryError("invalid candidate identity or revision")
        seen.add(project)
        order.append((source.forge_instance_id, source.native_id))
        keys = []
        for access in _array(row["access"], MAX_SCOPES):
            ref = _object(access, {"instance_id", "installation_id", "account_id", "namespace",
                                   "request_id", "credential_id"})
            key = _scope(ref)
            scope, credential = scopes[key]
            if (scope["status"] not in ("complete", "partial") or not scope["admitted"]
                    or ref["request_id"] != scope["request_id"] or ref["credential_id"] != credential):
                raise InventoryError("invalid candidate reference")
            context = OperationContext(configuration.deployment_id, key[0], "forge",
                                       "discover_repositories", ref["request_id"], key[1], key[2], key[3])
            if evaluate_repository_scope(configuration, context, source=source, metadata=metadata,
                                         fork=observation["fork"], private=observation["private"]
                                         ) is not RepositoryPolicyDecision.ALLOWED:
                raise InventoryError("candidate outside original policy")
            keys.append((key[0], key[2], key[3], ref["request_id"]))
            used[key] += 1
        if not keys or keys != sorted(set(keys)):
            raise InventoryError("missing or duplicate candidate references")
    if order != sorted(set(order)) or any(count > scopes[key][0]["admitted"] for key, count in used.items()):
        raise InventoryError("inconsistent candidate order or coverage")


def _disposition(scopes: dict, consolidation_complete: bool, failures: list, eligible: list) -> str:
    """Derive completion from required scope and reconciliation evidence."""
    statuses = [row["status"] for row, _ in scopes.values()]
    complete = all(status in ("complete", "complete_empty", "excluded") for status in statuses)
    if complete and consolidation_complete and not failures:
        return "complete"
    if eligible or any(status in ("complete", "complete_empty", "partial") for status in statuses):
        return "partial"
    return "failed"


def parse_inventory(record: bytes, *, header: RunHeader, attempt_id: str,
                    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                    known_credentials: tuple[str, ...] = ()) -> DiscoveryInventory:
    """Validate exact canonical inventory against the original header and attempt.

    :param record: Complete bounded canonical bytes.
    :param header: Independently selected original discovery run header.
    :param attempt_id: Independently selected discovery attempt UUID.
    :param validate_plugin_settings: Trusted original integration schema validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Immutable validated historical record, not authorization.
    :raises InventoryError: Invalid or inconsistent evidence.
    """
    try:
        if type(record) is not bytes or not 1 <= len(record) <= MAX_INVENTORY_BYTES:
            raise InventoryError("invalid inventory size")
        configuration = _configuration(header, validate_plugin_settings, known_credentials)
        _uuid(attempt_id)
        row = _object(_decode(record), _FIELDS)
        guard_nonsecret_json(row, known_credentials=known_credentials)
        if (_canonical(row) != record or type(row["schema_version"]) is not int
                or row["schema_version"] != 1 or attempt_id == header.run_id
                or row["attempt_id"] != attempt_id or row["run_id"] != header.run_id
                or row["deployment_id"] != header.deployment_id or row["storage_id"] != header.storage_id
                or row["header_sha256"] != header.sha256
                or type(row["consolidation_complete"]) is not bool):
            raise InventoryError("inventory provenance mismatch")
        scopes = _coverage(row["coverage"], configuration)
        projects = _availability(row["availability"])
        _counts(row["exclusions"], _EXCLUSIONS)
        _counts(row["failures"], _FAILURES)
        _eligible(row["eligible"], configuration, scopes, projects)
        if row["disposition"] != _disposition(scopes, row["consolidation_complete"],
                                              row["failures"], row["eligible"]):
            raise InventoryError("inventory disposition mismatch")
        return DiscoveryInventory(header.run_id, attempt_id, record)
    except (ApplicationError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise InventoryError("invalid or inconsistent discovery inventory") from None


def build_inventory(header: RunHeader, attempt_id: str, reconciled: ReconciledInventory,
                    dispatch: DiscoveryDispatch, *,
                    validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
                    known_credentials: tuple[str, ...] = ()) -> DiscoveryInventory:
    """Project trusted correlated dispatch and reconciliation into protected bytes.

    The caller establishes that both inputs belong to this original run
    and attempt. Compare every retained observation and original reference
    with consolidation of that dispatch; never manufacture new references.

    :param header: Exact original discovery run header.
    :param attempt_id: Existing independently selected discovery attempt UUID.
    :param reconciled: Trusted ADR-127 result for this dispatch.
    :param dispatch: Original independently admitted dispatch.
    :param validate_plugin_settings: Trusted original integration schema validator.
    :param known_credentials: Already-known values for disclosure checks.
    :returns: Validated immutable inventory ready for separate retention authorization.
    :raises InventoryError: Invalid or mismatched evidence.
    """
    try:
        configuration = _configuration(header, validate_plugin_settings, known_credentials)
        if (type(reconciled) is not ReconciledInventory or reconciled.deployment_id != header.deployment_id
                or reconciled.coverage != summarize_discovery_coverage(configuration, dispatch)):
            raise InventoryError("inconsistent reconciliation coverage")
        consolidated = consolidate_discovery(configuration, dispatch)
        # Missing scopes make coverage incomplete even if the returned dispatch completed.
        if reconciled.consolidation_complete != consolidated.complete:
            raise InventoryError("inconsistent consolidation")
        sources = {item.source: item for item in consolidated.sources}
        requests = {(c.instance_id, c.forge_instance_id, c.account_id, c.namespace): c.request_id
                    for c in (item.context for item in dispatch.attempts)}
        coverage = []
        for account in reconciled.coverage.accounts:
            for scope in account.namespaces:
                row = asdict(scope)
                row["request_id"] = requests.get(_scope(row))
                coverage.append(row)
        eligible = []
        for item in reconciled.eligible:
            record, source = item.record, item.source
            original = sources[source.source]
            if (record.deployment_id != header.deployment_id or record.source != source.source
                    or record.metadata != source.metadata or record.lifecycle != "active"
                    or record.initialization_state == "pending" or original.observation() != source.observation()
                    or any(context not in original.access for context in source.access)):
                raise InventoryError("candidate differs from admitted evidence")
            access = []
            for context in source.access:
                _, account = configuration.select(context)
                access.append({"instance_id": context.instance_id, "installation_id": context.forge_instance_id,
                               "account_id": context.account_id, "namespace": context.namespace,
                               "request_id": context.request_id, "credential_id": account["credential_id"]})
            eligible.append({"project_id": record.project_id, "source": asdict(source.source),
                             "observation": source.observation(), "access": access})
        document = {"schema_version": 1, "deployment_id": header.deployment_id,
                    "storage_id": header.storage_id, "run_id": header.run_id,
                    "header_sha256": header.sha256, "attempt_id": attempt_id, "coverage": coverage,
                    "consolidation_complete": reconciled.consolidation_complete, "eligible": eligible,
                    "availability": [asdict(item) for item in sorted(
                        reconciled.availability, key=lambda item: item.project_id)],
                    "exclusions": [asdict(item) for item in reconciled.exclusions],
                    "failures": [asdict(item) for item in reconciled.failures],
                    "disposition": "complete" if reconciled.complete else (
                        "partial" if eligible or any(row["status"] in ("complete", "complete_empty", "partial")
                                                     for row in coverage) else "failed")}
        return parse_inventory(_canonical(document), header=header, attempt_id=attempt_id,
                               validate_plugin_settings=validate_plugin_settings,
                               known_credentials=known_credentials)
    except (ApplicationError, ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise InventoryError("invalid or inconsistent discovery inventory input") from None
