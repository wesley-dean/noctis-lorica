"""Normalize read-only Gitea observations at the executable adapter boundary.

ADR-079 uses the independently scoped ADR-078 transport. Namespace and
identity checks here do not substitute for current core source policy,
credential grants, retention authority or checkout verification.
"""

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from noctis_lorica.adapters.gitea_client import GiteaClient, validate_gitea_settings
from noctis_lorica.adapters.page_trace import PageTrace
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import GitWorkspace
from noctis_lorica.forge_protocol import (
    parse_forge_request, parse_forge_response, validate_repository_observation,
)
from noctis_lorica.page_coverage import PAGE_EVIDENCE_VERSION
from noctis_lorica.plugin_protocol import MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES

_LOGIN = r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}"
_NAME = r"[A-Za-z0-9._-]{1,255}"
_MAX_RECORDS = 10000


class GiteaDiscoveryError(ApplicationError):
    """Indicate invalid or inconsistent adapter-local observation."""


def _normalize(raw: dict, namespace: str, server_url: str) -> dict:
    """Map a REST repository to the closed normalized discovery shape.

    Require exact observed owner, canonical path and independently configured
    clone base. Numeric REST IDs are converted directly to decimal strings
    without an intervening floating-point or protocol integer conversion.

    :param raw: Guarded decoded Gitea repository object.
    :param namespace: Exact authorized namespace from the request.
    :param server_url: Independently authorized configured clone base.
    :returns: Validated unresolved observation.
    :raises ApplicationError: Missing, inconsistent or unsafe metadata.
    """
    if type(raw) is not dict:
        raise GiteaDiscoveryError("invalid_repository")
    native = raw.get("id")
    name, owner = raw.get("name"), raw.get("owner")
    if (type(native) is not int or not 0 < native < 10**64
            or type(name) is not str or not re.fullmatch(_NAME, name)
            or name in (".", "..") or type(owner) is not dict
            or owner.get("login") != namespace):
        raise GiteaDiscoveryError("invalid_repository")
    canonical = namespace + "/" + name
    if raw.get("full_name") != canonical or raw.get("clone_url") != server_url + "/" + canonical + ".git":
        raise GiteaDiscoveryError("invalid_repository")
    if any(type(raw.get(key)) is not bool for key in ("archived", "fork", "private", "internal", "empty")):
        raise GiteaDiscoveryError("invalid_repository")
    if raw.get("object_format_name", "sha1") not in ("sha1", "sha256"):
        raise GiteaDiscoveryError("invalid_repository")
    branch = raw.get("default_branch")
    if branch == "":
        branch = None
    return validate_repository_observation({
        "native_id": str(native), "namespace": namespace, "name": name,
        "canonical_path": canonical, "clone_url": raw["clone_url"],
        "default_branch": branch, "source_state": "unresolved", "revision": None,
        "archived": raw["archived"], "fork": raw["fork"], "private": raw["private"] or raw["internal"],
    }, namespace=namespace)


def _revision(client: GiteaClient, record: dict, server_url: str, *, raw: dict) -> dict:
    """Observe the exact default branch, checking repository identity around reads.

    Require an explicit empty flag corroborated by matching detail reads.
    Never infer emptiness from a 404, missing branch, size or failed page.
    Compare current metadata around literal repository path reads to detect
    observable rename, transfer, recreation or default-branch changes.
    This does not establish a transactional remote snapshot.

    :param client: Authenticated attempt-local client.
    :param record: Validated unresolved repository observation.
    :param server_url: Approved clone base.
    :param raw: Original validated repository metadata, including empty and format.
    :returns: Resolved, empty or unresolved normalized observation.
    :raises ApplicationError: Failed read or inconsistent identity.
    """
    path = "repos/" + record["canonical_path"]
    namespace = record["namespace"]
    raw_before = client.get(path)
    try:
        before = _normalize(raw_before, namespace, server_url)
    except ApplicationError:
        raise GiteaDiscoveryError("repository_changed") from None
    empty = raw["empty"]
    algorithm = raw.get("object_format_name", "sha1")
    if (before != record or raw_before["empty"] != empty
            or raw_before.get("object_format_name", "sha1") != algorithm):
        raise GiteaDiscoveryError("repository_changed")
    branch = record["default_branch"]
    seen = set()
    revision = None
    length = 40 if algorithm == "sha1" else 64
    pages = () if empty else client.pages(path + "/branches")
    for page in pages:
        for entry in page:
            name, commit = entry.get("name"), entry.get("commit")
            if (type(name) is not str or not name or name in seen
                    or type(commit) is not dict or type(commit.get("id")) is not str
                    or not re.fullmatch(rf"[0-9a-f]{{{length}}}", commit["id"])
                    or not commit["id"].strip("0")):
                raise GiteaDiscoveryError("invalid_branch_observation")
            seen.add(name)
            if name == branch:
                revision = {"algorithm": algorithm, "oid": commit["id"]}
        if revision is not None:
            break
    raw_after = client.get(path)
    try:
        after = _normalize(raw_after, namespace, server_url)
    except ApplicationError:
        raise GiteaDiscoveryError("repository_changed") from None
    if (after != before or raw_after["empty"] != empty
            or raw_after.get("object_format_name", "sha1") != algorithm):
        raise GiteaDiscoveryError("repository_changed")
    state = "empty" if empty else "resolved" if revision is not None else "unresolved"
    return validate_repository_observation(
        dict(record, source_state=state, revision=revision), namespace=namespace,
    )


def _discover(client: GiteaClient, settings: dict, scope: dict, *,
              trace: PageTrace | None = None) -> tuple[str, dict | None]:
    """Enumerate the explicit account-owned personal or organization namespace.

    An exact personal namespace uses authenticated owner enumeration. Other
    namespaces must independently identify as organizations. No arbitrary
    public-user fallback, broad accessible-repository scan or nested namespace
    inference occurs. Retain only independently validated observations;
    duplicate IDs or names invalidate the entire ambiguous response.

    :param client: Authenticated attempt-local transport.
    :param settings: Validated integration configuration.
    :param scope: Exact trusted discovery scope.
    :param trace: Optional negotiated inventory-page evidence collector.
    :returns: Declared outcome and normalized result (or null on ambiguity).
    """
    namespace = scope["namespace"]
    login = settings["account_identities"][scope["account_id"]]["login"]
    if namespace == login:
        route, query = "user/repos", {}
    else:
        owner = client.get("orgs/" + namespace)
        if (type(owner) is not dict or not any(key in owner for key in ("name", "username"))
                or any(owner[key] != namespace for key in ("name", "username") if key in owner)):
            raise GiteaDiscoveryError("unsupported_namespace")
        route, query = "orgs/" + namespace + "/repos", {}
    records, ids, names = [], set(), set()
    incomplete = False
    # Leave generous space for the response envelope and exact echoed scope.
    remaining = MAX_RESPONSE_BYTES - (262144 if trace is not None else 16384)
    try:
        iterator = client.pages(route, query=query)
        for page in trace.pages(iterator) if trace is not None else iterator:
            for raw in page:
                try:
                    record = _normalize(raw, namespace, settings["server_url"])
                except ApplicationError:
                    incomplete = True
                    continue
                native, name = record["native_id"], record["canonical_path"]
                if native in ids or name in names:
                    return "failure", None
                ids.add(native)
                names.add(name)
                # A failed revision does not establish emptiness. Retain the
                # validated listing metadata, except on detected identity change.
                try:
                    record = _revision(client, record, settings["server_url"], raw=raw)
                except GiteaDiscoveryError as error:
                    incomplete = True
                    if trace is not None:
                        trace.note(error)
                    if str(error) == "repository_changed":
                        continue
                except ApplicationError as error:
                    incomplete = True
                    if trace is not None:
                        trace.note(error)
                if record["source_state"] == "unresolved":
                    incomplete = True
                cost = len(json.dumps(record, ensure_ascii=True, separators=(",", ":")).encode("ascii")) + 1
                if len(records) >= _MAX_RECORDS or cost > remaining:
                    raise GiteaDiscoveryError("inventory_limit")
                remaining -= cost
                records.append(record)
    except ApplicationError as error:
        incomplete = True
        if trace is not None:
            trace.note(error)
    outcome = "partial" if incomplete else "success"
    return outcome, {"scope": scope, "coverage": "partial" if incomplete else "complete",
                     "repositories": records}


def _resolve(client: GiteaClient, settings: dict, parameters: dict) -> dict:
    """Resolve the explicitly requested default branch for the exact native source.

    Derive the literal repository path only from the approved clone base and
    exact namespace; verify current native ID, clone URL and default branch.
    A missing or unavailable revision is a failure, never a moving fallback.

    :param client: Authenticated attempt-local transport.
    :param settings: Validated integration configuration.
    :param parameters: Validated explicit revision request.
    :returns: Correlated normalized revision result.
    :raises ApplicationError: Invalid or unavailable requested source.
    """
    scope = parameters["scope"]
    namespace = scope["namespace"]
    prefix = settings["server_url"] + "/" + namespace + "/"
    clone_url = parameters["clone_url"]
    if not clone_url.startswith(prefix) or not clone_url.endswith(".git"):
        raise GiteaDiscoveryError("invalid_repository")
    name = clone_url[len(prefix):-4]
    if not re.fullmatch(_NAME, name) or name in (".", ".."):
        raise GiteaDiscoveryError("invalid_repository")
    raw = client.get("repos/" + namespace + "/" + name)
    record = _normalize(raw, namespace, settings["server_url"])
    if (record["native_id"] != parameters["native_id"] or record["clone_url"] != clone_url
            or record["default_branch"] != parameters["branch"]):
        raise GiteaDiscoveryError("repository_changed")
    record = _revision(client, record, settings["server_url"], raw=raw)
    if record["source_state"] == "unresolved":
        raise GiteaDiscoveryError("revision_unavailable")
    return {"scope": scope, "native_id": record["native_id"], "branch": parameters["branch"],
            "source_state": record["source_state"], "revision": record["revision"]}


def _checkout(client: GiteaClient, settings: dict, parameters: dict,
              environment: Mapping[str, str]) -> dict:
    """Retrieve the exact requested commit after independent REST identity checks.

    The configured endpoint and credential must already be independently
    authorized. Check the stable native identity and approved clone path
    before and after retrieval; a moving branch is not a fallback.

    :param client: Authenticated scoped REST transport.
    :param settings: Validated integration configuration.
    :param parameters: Validated checkout request.
    :param environment: Explicit scoped child environment.
    :returns: Exact correlated checkout result.
    """
    scope = parameters["scope"]
    namespace = scope["namespace"]
    clone_url = parameters["clone_url"]
    prefix = settings["server_url"] + "/" + namespace + "/"
    if not clone_url.startswith(prefix) or not clone_url.endswith(".git"):
        raise GiteaDiscoveryError("invalid_repository")
    name = clone_url[len(prefix):-4]
    if not re.fullmatch(_NAME, name) or name in (".", ".."):
        raise GiteaDiscoveryError("invalid_repository")
    route = "repos/" + namespace + "/" + name
    raw = client.get(route)
    before = _normalize(raw, namespace, settings["server_url"])
    revision = parameters["revision"]
    if (before["native_id"] != parameters["native_id"] or before["clone_url"] != clone_url
            or revision["algorithm"] != raw.get("object_format_name", "sha1")
            or raw["empty"]):
        raise GiteaDiscoveryError("repository_changed")
    git = GitWorkspace(Path(parameters["workspace"]), path=environment.get("PATH", os.defpath),
                       timeout_seconds=settings["timeout_seconds"])
    git.retrieve(clone_url, revision, login=settings["account_identities"][scope["account_id"]]["login"],
                 credential=environment["NOCTIS_CREDENTIAL"])
    after_raw = client.get(route)
    after = _normalize(after_raw, namespace, settings["server_url"])
    if after != before or after_raw["empty"] or after_raw.get("object_format_name", "sha1") != revision["algorithm"]:
        raise GiteaDiscoveryError("repository_changed")
    return {key: parameters[key] for key in ("scope", "native_id", "revision", "workspace")}


def execute_request(document: bytes, environment: Mapping[str, str]) -> tuple[bytes, int]:
    """Execute one validated forge request with scoped credentials.

    The caller must independently authorize the configured account, namespace,
    route and credential before invoking the plugin. This wire boundary
    permits exact read-only checkout, never remote source mutation. Repository include/exclude
    and deployment eligibility are applied by the core before consequential work.

    :param document: Bounded original request bytes.
    :param environment: Explicit scoped child environment.
    :returns: Validated response bytes and protocol exit status.
    :raises ApplicationError: Malformed request or unrepresentable safe response.
    """
    request = parse_forge_request(document)
    shared = {key: request[key] for key in ("contract_version", "request_id", "instance_id", "operation")}
    configuration, parameters = request["configuration"], request["parameters"]
    scope = parameters["scope"]
    outcome, result, code = "failure", None, "operation_failed"
    credential = None
    trace = None
    try:
        credential = environment.get("NOCTIS_CREDENTIAL")
        known = (credential,) if type(credential) is str and 1 <= len(credential) <= 16384 else ()
        guard_nonsecret_json(request, known_credentials=known)
        if request["operation"] not in ("discover_repositories", "resolve_revision", "checkout"):
            code = "invalid_request"
        elif not re.fullmatch(_LOGIN, scope["namespace"]):
            code = "invalid_request"
        else:
            code = "invalid_configuration"
            validate_gitea_settings(configuration)
            code = "unauthorized"
            if parameters.get("coverage_detail") == PAGE_EVIDENCE_VERSION:
                trace = PageTrace()
            client = GiteaClient(configuration, scope["account_id"], environment)
            client.authenticate()
            if trace is not None:
                trace.authentication = "verified"
                trace.reason = "observation_failed"
            code = "operation_failed"
            if request["operation"] == "discover_repositories":
                outcome, result = _discover(client, configuration, scope, trace=trace)
                code = "incomplete" if outcome == "partial" else "operation_failed"
            elif request["operation"] == "resolve_revision":
                result = _resolve(client, configuration, parameters)
                outcome = "success"
            else:
                result = _checkout(client, configuration, parameters, environment)
                outcome = "success"
    except ApplicationError as error:
        outcome, result = "failure", None
        if trace is not None:
            trace.note(error)
            # A correlated empty partial result conveys the unsuccessful
            # authentication or namespace stage without claiming inventory.
            outcome, result = "partial", {"scope": scope, "coverage": "partial", "repositories": []}
            code = "incomplete" if trace.authentication == "verified" else "unauthorized"
    except Exception:
        outcome, result, code = "failure", None, "internal_error"
    if trace is not None and result is not None:
        result["page_evidence"] = trace.evidence(outcome)
    response = dict(shared, outcome=outcome, result=result,
                    errors=[] if outcome == "success" else [{"code": code, "retryable": False}])
    known = (credential,) if type(credential) is str and 1 <= len(credential) <= 16384 else ()
    guard_nonsecret_json(response, known_credentials=known)
    data = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    parse_forge_response(data, request=document)
    return data, 0 if outcome == "success" else 1


def main() -> int:
    """Read one bounded request and emit one validated response without raw errors.

    :returns: Protocol success or failure exit status.
    """
    try:
        document = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        response, status = execute_request(document, os.environ)
        sys.stdout.buffer.write(response)
        return status
    except Exception:
        # No trustworthy correlated response exists for malformed input.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
