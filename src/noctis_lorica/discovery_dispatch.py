"""Dispatch explicitly authorized discovery attempts through the runtime registry.

ADR-080 preserves each account and namespace observation independently.
This is an in-memory application use case, not a durable inventory,
durable repository authorization grant, or a claim of remote completeness.
ADR-081 filters observations before returning them to downstream work.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from noctis_lorica.credentials import CredentialGrant, CredentialProvider, OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration, ForgeInstanceSettings
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.page_coverage import (
    PAGE_EVIDENCE_CAPABILITY, PAGE_EVIDENCE_VERSION, PageEvidence, parse_page_evidence,
)
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.plugin_identity import PluginIdentityError, RunPluginIdentity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.plugin_runner import InvocationCleanupError, invoke_plugin


class DiscoveryDispatchError(ApplicationError):
    """Indicate shared dispatch integrity or trusted composition failure."""


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryAttempt:
    """Retain one scoped outcome and its validated, sensitive observations.

    The context is an access reference, not an authorization token. The
    admitted repository dictionaries belong to this result; consumers must validate
    current authority before retention or further use. Fixed reason codes
    are safe for aggregation; the context and observations are administrative
    data, not ordinary diagnostics.
    """

    context: OperationContext
    outcome: str
    reason: str
    repositories: tuple[dict, ...] = ()
    exclusions: tuple[DiscoveryExclusion, ...] = ()
    page_evidence: PageEvidence | None = None
    error_codes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryDispatch:
    """Describe independently completed attempts without durable publication."""

    attempts: tuple[DiscoveryAttempt, ...]

    @property
    def complete(self) -> bool:
        """Distinguish incomplete required attempts from disabled declarations.

        This is dispatch completion only, not proof of remote coverage or
        authorization of individual repository observations.

        :returns: True when every required attempt completed without failure.
        """
        return all(item.outcome in ("success", "excluded") for item in self.attempts)


@dataclass(frozen=True, slots=True)
class DiscoveryExclusion:
    """Count rejected rows by fixed reason, never by repository identity.

    Counts remain scoped to the protected attempt and are not a grant
    to publish organizational inventory information externally.
    """

    reason: str
    count: int


def _restrict(
    configuration: ForgeConfiguration, context: OperationContext,
    outcome: str, records: list, *,
    authorize_observation: Callable[[OperationContext, dict], bool],
) -> DiscoveryAttempt:
    """Return only admitted observations and fixed aggregate denial evidence.

    A policy exclusion is expected, but an invalid observation, changed
    scope or unavailable independent retention authority is incomplete
    work. A partial adapter outcome cannot become successful by filtering.
    The callback must verify current observation and retention permission
    independently; it receives a copy so it cannot alter admitted data.

    :param configuration: Validated current effective configuration snapshot.
    :param context: Exact correlated attempt.
    :param outcome: Validated adapter outcome.
    :param records: Correlated normalized repository rows.
    :param authorize_observation: Trusted independent retention authority.
    :returns: Scoped admitted observations and aggregate exclusion records.
    """
    admitted = []
    counts = Counter()
    incomplete = outcome == "partial"
    for raw in records:
        try:
            row = validate_repository_observation(raw, namespace=context.namespace)
            binding = SourceBinding(context.forge_instance_id, row["native_id"])
            metadata = SourceMetadata(row["namespace"], row["name"], row["archived"])
        except ApplicationError:
            counts["invalid_observation"] += 1
            incomplete = True
            continue
        decision = evaluate_repository_scope(
            configuration, context, source=binding, metadata=metadata,
            fork=row["fork"], private=row["private"],
        )
        if decision is not RepositoryPolicyDecision.ALLOWED:
            counts[decision.value] += 1
            if decision in (RepositoryPolicyDecision.INVALID_OBSERVATION,
                            RepositoryPolicyDecision.SCOPE_DENIED):
                incomplete = True
            continue
        try:
            permitted = authorize_observation(context, deepcopy(row))
        except ApplicationError:
            permitted = False
        if permitted is not True:
            counts["retention_denied"] += 1
            incomplete = True
            continue
        admitted.append(row)
    return DiscoveryAttempt(
        context, "partial" if incomplete else "success",
        "incomplete" if incomplete else "completed", tuple(admitted),
        tuple(DiscoveryExclusion(reason, counts[reason]) for reason in sorted(counts)),
    )


def _attempt(
    configuration: ForgeConfiguration, registry: PluginRegistry,
    instance: ForgeInstanceSettings, context: OperationContext, *,
    run_identity: RunPluginIdentity, working_directory: Path,
    nonsecret: Mapping[str, str], provider: CredentialProvider,
    authorize: Callable[[OperationContext, dict, str], CredentialGrant | None],
    authorize_observation: Callable[[OperationContext, dict], bool],
) -> DiscoveryAttempt:
    """Dispatch one declared scope, with no fallback or automatic retry.

    :param configuration: Validated current effective deployment snapshot.
    :param registry: Trusted runtime plugin registry for the same deployment.
    :param instance: Declared forge instance.
    :param context: Unique exact namespace attempt context.
    :param run_identity: Resolved identity of the current run.
    :param working_directory: Trusted absolute control-plane directory.
    :param nonsecret: Explicit permitted child environment.
    :param provider: Independently enforcing credential provider.
    :param authorize: Trusted exact-request and credential grant collaborator.
    :param authorize_observation: Independent current observation and retention authority.
    :returns: Scoped success, partial, failure or disabled outcome.
    :raises ApplicationError: Shared integrity or unexpected composition failure.
    """
    if not configuration.permits_instance(instance["id"], kind="forge"):
        return DiscoveryAttempt(context, "excluded", "instance_disabled")
    try:
        selected_settings, account = configuration.select(context)
        # Only skip scopes whose entire denial is provable without remote rows.
        if not account["include"]:
            return DiscoveryAttempt(context, "excluded", "namespace_not_included")
        if "*" in account["exclude"] or context.namespace + "/*" in account["exclude"]:
            return DiscoveryAttempt(context, "excluded", "namespace_excluded")
        capabilities = tuple(dict.fromkeys(
            (*selected_settings["required_capabilities"], context.operation),
        ))
        selected = registry.select(context.instance_id, kind="forge",
                                   required_capabilities=capabilities)
        if (selected.binding.instance_id != context.instance_id
                or selected.binding.plugin_id != selected_settings["plugin"]
                or selected.registration.manifest.plugin_id != selected_settings["plugin"]):
            raise DiscoveryDispatchError("configured implementation mismatch")
        # Establish the recorded local identity before requesting a grant.
        run_identity.verify(selected, deployment_id=context.deployment_id)
        request = {
            "contract_version": selected.registration.manifest.contract_version,
            "request_id": context.request_id, "instance_id": context.instance_id,
            "operation": context.operation,
            "configuration": selected_settings["configuration"],
            "parameters": {"scope": {
                "forge_instance_id": context.forge_instance_id,
                "account_id": context.account_id, "namespace": context.namespace,
            }},
        }
        if PAGE_EVIDENCE_CAPABILITY in selected.registration.manifest.capabilities:
            request["parameters"]["coverage_detail"] = PAGE_EVIDENCE_VERSION
        reference = account["credential_id"]
        grant = authorize(context, deepcopy(request), reference)
        if (type(grant) is not CredentialGrant or grant.context != context
                or grant.credential_id != reference):
            return DiscoveryAttempt(context, "failure", "authorization_denied")
        response = invoke_plugin(
            registry, context, request, run_identity=run_identity,
            working_directory=working_directory, nonsecret=nonsecret,
            timeout_seconds=selected_settings.get("timeout_seconds", configuration.timeout_seconds),
            credential_id=reference, grant=grant, provider=provider,
        )
        outcome = response["outcome"]
        codes = tuple(sorted({error["code"] for error in response["errors"]}))
        if outcome == "failure":
            return DiscoveryAttempt(context, "failure", "plugin_failure", error_codes=codes)
        result = response["result"]
        evidence = None
        if "page_evidence" in result:
            evidence = parse_page_evidence(result["page_evidence"], outcome=outcome,
                                           records=len(result["repositories"]))
            if evidence.enumeration == "not_started":
                return DiscoveryAttempt(context, "failure", evidence.reason,
                                        page_evidence=evidence, error_codes=codes)
        admitted = _restrict(
            configuration, context, outcome, result["repositories"],
            authorize_observation=authorize_observation,
        )
        return replace(admitted, page_evidence=evidence, error_codes=codes)
    except (InvocationCleanupError, PluginIdentityError, DiscoveryDispatchError):
        # Unsafe shared execution state must not be treated as a routine account error.
        raise
    except ApplicationError:
        return DiscoveryAttempt(context, "failure", "attempt_failed")
    except Exception:
        raise DiscoveryDispatchError("discovery composition failed") from None


def dispatch_discovery(
    configuration: ForgeConfiguration, registry: PluginRegistry, *,
    run_identity: RunPluginIdentity, working_directory: Path,
    nonsecret: Mapping[str, str], provider: CredentialProvider,
    authorize: Callable[[OperationContext, dict, str], CredentialGrant | None],
    authorize_observation: Callable[[OperationContext, dict], bool],
) -> DiscoveryDispatch:
    """Invoke each configured forge/account/namespace independently in declaration order.

    Use a current effective configuration and a previously captured or
    verified run identity. The trusted caller keeps configuration and
    registry consistent, and the authorization collaborator checks current
    endpoint, namespace, full request, account and reference before granting
    each attempt. The provider independently enforces that exact context.
    No ambient environment inheritance, automatic credential choice, retries
    or vendor dispatch occurs. Disabled declarations emit exclusions without
    selection or credential resolution. Ordinary localized application
    failures remain scoped; unexpected composition, identity and process
    cleanup failures stop dispatch. Previously collected observations are
    not durably published by this function.

    Skip provably wholly excluded namespaces before invocation. Apply
    ADR-072 to every returned row and require independent current retention
    authority before admitting it. Record only fixed aggregate denial counts.
    Cross-account consolidation, coverage reconciliation and durable inventory
    remain separate; complete does not establish remote account completeness.

    :param configuration: Current validated effective deployment snapshot.
    :param registry: Trusted configured runtime registry.
    :param run_identity: Exact previously resolved run identity.
    :param working_directory: Trusted absolute control-plane directory.
    :param nonsecret: Explicit permitted child environment values.
    :param provider: Trusted scoped credential provider.
    :param authorize: Independent exact-request grant collaborator.
    :param authorize_observation: Independent current observation and retention authority.
    :returns: Ordered scoped attempt outcomes and observations.
    :raises ApplicationError: Shared integrity or unexpected composition failure.
    """
    if (type(configuration) is not ForgeConfiguration or type(run_identity) is not RunPluginIdentity
            or run_identity.deployment_id != configuration.deployment_id):
        raise DiscoveryDispatchError("discovery deployment identity mismatch")
    if not callable(authorize) or not callable(authorize_observation):
        raise DiscoveryDispatchError("missing discovery authorization collaborator")
    attempts = []
    for instance in configuration.instances:
        for account in instance["accounts"]:
            for namespace in account["namespaces"]:
                context = OperationContext(
                    configuration.deployment_id, instance["id"], "forge",
                    "discover_repositories", "discovery-" + uuid4().hex,
                    forge_instance_id=instance["forge_instance_id"],
                    account_id=account["id"], namespace=namespace,
                )
                attempts.append(_attempt(
                    configuration, registry, instance, context, run_identity=run_identity,
                    working_directory=working_directory, nonsecret=nonsecret,
                    provider=provider, authorize=authorize,
                    authorize_observation=authorize_observation,
                ))
    return DiscoveryDispatch(tuple(attempts))
