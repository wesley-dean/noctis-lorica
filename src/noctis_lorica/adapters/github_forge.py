"""Normalize read-only GitHub observations at the executable adapter boundary.

ADR-077 uses the independently scoped ADR-076 transport. Namespace and
identity checks here do not substitute for current core source policy,
credential grants, retention authority or checkout verification.
"""

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from noctis_lorica.adapters.github_client import GitHubClient, GitHubClientError, validate_github_settings
from noctis_lorica.adapters.page_trace import PageTrace
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.git_checkout import GitWorkspace
from noctis_lorica.forge_protocol import (
    parse_forge_request, parse_forge_response, validate_repository_observation,
)
from noctis_lorica.page_coverage import PAGE_EVIDENCE_VERSION
from noctis_lorica.plugin_protocol import MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES

_LOGIN = r"[A-Za-z0-9][A-Za-z0-9-]{0,99}"
_NAME = r"[A-Za-z0-9._-]{1,255}"
_MAX_RECORDS = 10000


class GitHubDiscoveryError(ApplicationError):
    """Indicate invalid or inconsistent adapter-local observation."""


def _normalize(raw: dict, namespace: str, server_url: str) -> dict:
    """Map a REST repository to the closed normalized discovery shape.

    Require exact observed owner, canonical path and independently configured
    clone base. Numeric REST IDs are converted directly to decimal strings
    without an intervening floating-point or protocol integer conversion.

    :param raw: Guarded decoded GitHub repository object.
    :param namespace: Exact authorized namespace from the request.
    :param server_url: Independently authorized configured clone base.
    :returns: Validated unresolved observation.
    :raises ApplicationError: Missing, inconsistent or unsafe metadata.
    """
    if type(raw) is not dict:
        raise GitHubDiscoveryError("invalid_repository")
    native = raw.get("id")
    name, owner = raw.get("name"), raw.get("owner")
    if (type(native) is not int or not 0 < native < 10**64
            or type(name) is not str or not re.fullmatch(_NAME, name)
            or name in (".", "..") or type(owner) is not dict
            or owner.get("login") != namespace):
        raise GitHubDiscoveryError("invalid_repository")
    canonical = namespace + "/" + name
    if raw.get("full_name") != canonical or raw.get("clone_url") != server_url + "/" + canonical + ".git":
        raise GitHubDiscoveryError("invalid_repository")
    if any(type(raw.get(key)) is not bool for key in ("archived", "fork", "private")):
        raise GitHubDiscoveryError("invalid_repository")
    visibility = raw.get("visibility")
    if visibility not in ("public", "private", "internal") or (visibility == "public" and raw["private"]):
        raise GitHubDiscoveryError("invalid_repository")
    if visibility == "private" and not raw["private"]:
        raise GitHubDiscoveryError("invalid_repository")
    # Internal visibility is nonpublic even if a vendor's private flag is false.
    branch = raw.get("default_branch")
    if branch == "":
        branch = None
    return validate_repository_observation({
        "native_id": str(native), "namespace": namespace, "name": name,
        "canonical_path": canonical, "clone_url": raw["clone_url"],
        "default_branch": branch, "source_state": "unresolved", "revision": None,
        "archived": raw["archived"], "fork": raw["fork"], "private": visibility != "public",
    }, namespace=namespace)


def _revision(client: GitHubClient, record: dict, server_url: str) -> dict:
    """Observe the exact default branch, checking repository identity around reads.

    A successful empty complete branch listing is distinct from an unavailable
    branch or a failed page. Never infer emptiness from a 404, missing branch
    name, size, or other error. The listing uses literal repository paths;
    compare current metadata before and after the observation to detect
    observable rename, transfer, recreation or default-branch changes.
    This does not establish a transactional remote snapshot.

    :param client: Authenticated attempt-local client.
    :param record: Validated unresolved repository observation.
    :param server_url: Approved clone base.
    :returns: Resolved, empty or unresolved normalized observation.
    :raises ApplicationError: Failed read or inconsistent identity.
    """
    path = "repos/" + record["canonical_path"]
    namespace = record["namespace"]
    raw_before = client.get(path)
    try:
        before = _normalize(raw_before, namespace, server_url)
    except ApplicationError:
        raise GitHubDiscoveryError("repository_changed") from None
    if before != record:
        raise GitHubDiscoveryError("repository_changed")
    branch = record["default_branch"]
    seen = set()
    revision = None
    for page in client.pages(path + "/branches"):
        for entry in page:
            name, commit = entry.get("name"), entry.get("commit")
            if (type(name) is not str or not name or name in seen
                    or type(commit) is not dict or type(commit.get("sha")) is not str
                    or not re.fullmatch(r"[0-9a-f]{40}", commit["sha"])
                    or not commit["sha"].strip("0")):
                raise GitHubDiscoveryError("invalid_branch_observation")
            seen.add(name)
            if name == branch:
                revision = {"algorithm": "sha1", "oid": commit["sha"]}
        if revision is not None:
            break
    raw_after = client.get(path)
    try:
        after = _normalize(raw_after, namespace, server_url)
    except ApplicationError:
        raise GitHubDiscoveryError("repository_changed") from None
    if after != before:
        raise GitHubDiscoveryError("repository_changed")
    state = "resolved" if revision is not None else "unresolved" if seen else "empty"
    return validate_repository_observation(
        dict(record, source_state=state, revision=revision), namespace=namespace,
    )


def _discover(client: GitHubClient, settings: dict, scope: dict, *,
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
        route, query = "user/repos", {"type": "owner"}
    else:
        owner = client.get("users/" + namespace)
        if type(owner) is not dict or owner.get("login") != namespace or owner.get("type") != "Organization":
            raise GitHubDiscoveryError("unsupported_namespace")
        route, query = "orgs/" + namespace + "/repos", {"type": "all"}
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
                    record = _revision(client, record, settings["server_url"])
                except GitHubDiscoveryError as error:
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
                    raise GitHubDiscoveryError("inventory_limit")
                remaining -= cost
                records.append(record)
    except ApplicationError as error:
        incomplete = True
        if trace is not None:
            trace.note(error)
    outcome = "partial" if incomplete else "success"
    return outcome, {"scope": scope, "coverage": "partial" if incomplete else "complete",
                     "repositories": records}


def _resolve(client: GitHubClient, settings: dict, parameters: dict) -> dict:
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
        raise GitHubDiscoveryError("invalid_repository")
    name = clone_url[len(prefix):-4]
    if not re.fullmatch(_NAME, name) or name in (".", ".."):
        raise GitHubDiscoveryError("invalid_repository")
    record = _normalize(client.get("repos/" + namespace + "/" + name), namespace, settings["server_url"])
    if (record["native_id"] != parameters["native_id"] or record["clone_url"] != clone_url
            or record["default_branch"] != parameters["branch"]):
        raise GitHubDiscoveryError("repository_changed")
    record = _revision(client, record, settings["server_url"])
    if record["source_state"] == "unresolved":
        raise GitHubDiscoveryError("revision_unavailable")
    return {"scope": scope, "native_id": record["native_id"], "branch": parameters["branch"],
            "source_state": record["source_state"], "revision": record["revision"]}


def _checkout(client: GitHubClient, settings: dict, parameters: dict,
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
        raise GitHubDiscoveryError("invalid_repository")
    name = clone_url[len(prefix):-4]
    if not re.fullmatch(_NAME, name) or name in (".", ".."):
        raise GitHubDiscoveryError("invalid_repository")
    route = "repos/" + namespace + "/" + name
    raw = client.get(route)
    before = _normalize(raw, namespace, settings["server_url"])
    revision = parameters["revision"]
    if (before["native_id"] != parameters["native_id"] or before["clone_url"] != clone_url
            or revision["algorithm"] != "sha1"):
        raise GitHubDiscoveryError("repository_changed")
    git = GitWorkspace(Path(parameters["workspace"]), path=environment.get("PATH", os.defpath),
                       timeout_seconds=settings["timeout_seconds"])
    git.retrieve(clone_url, revision, login=settings["account_identities"][scope["account_id"]]["login"],
                 credential=environment["NOCTIS_CREDENTIAL"])
    after_raw = client.get(route)
    after = _normalize(after_raw, namespace, settings["server_url"])
    if after != before:
        raise GitHubDiscoveryError("repository_changed")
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
            validate_github_settings(configuration)
            code = "unauthorized"
            if parameters.get("coverage_detail") == PAGE_EVIDENCE_VERSION:
                trace = PageTrace()
            client = GitHubClient(configuration, scope["account_id"], environment)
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
