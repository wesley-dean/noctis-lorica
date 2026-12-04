"""Dispatch explicitly authorized discovery attempts through the runtime registry.

ADR-080 preserves each account and namespace observation independently.
This is an in-memory application use case, not a durable inventory,
repository authorization decision, or a claim of remote completeness.
"""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from noctis_lorica.credentials import CredentialGrant, CredentialProvider, OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration, ForgeInstanceSettings
from noctis_lorica.plugin_identity import PluginIdentityError, RunPluginIdentity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.plugin_runner import InvocationCleanupError, invoke_plugin


class DiscoveryDispatchError(ApplicationError):
    """Indicate shared dispatch integrity or trusted composition failure."""


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryAttempt:
    """Retain one scoped outcome and its validated, sensitive observations.

    The context is an access reference, not an authorization token. The
    repository dictionaries belong to this result; consumers must validate
    current authority before retention or further use. Fixed reason codes
    are safe for aggregation; the context and observations are administrative
    data, not ordinary diagnostics.
    """

    context: OperationContext
    outcome: str
    reason: str
    repositories: tuple[dict, ...] = ()


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryDispatch:
    """Describe independently completed attempts without durable publication."""

    attempts: tuple[DiscoveryAttempt, ...]

    @property
    def complete(self) -> bool:
        """Distinguish incomplete required attempts from disabled declarations.

        This is dispatch completion only, not proof of remote coverage or
        authorization of individual repository observations.

        :returns: True when every enabled attempt reported success.
        """
        return all(item.outcome in ("success", "excluded") for item in self.attempts)


def _attempt(
    configuration: ForgeConfiguration, registry: PluginRegistry,
    instance: ForgeInstanceSettings, context: OperationContext, *,
    run_identity: RunPluginIdentity, working_directory: Path,
    nonsecret: Mapping[str, str], provider: CredentialProvider,
    authorize: Callable[[OperationContext, dict, str], CredentialGrant | None],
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
    :returns: Scoped success, partial, failure or disabled outcome.
    :raises ApplicationError: Shared integrity or unexpected composition failure.
    """
    if not configuration.permits_instance(instance["id"], kind="forge"):
        return DiscoveryAttempt(context, "excluded", "instance_disabled")
    try:
        selected_settings, account = configuration.select(context)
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
        if outcome == "failure":
            return DiscoveryAttempt(context, "failure", "plugin_failure")
        return DiscoveryAttempt(
            context, outcome, "incomplete" if outcome == "partial" else "completed",
            tuple(deepcopy(response["result"]["repositories"])),
        )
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

    Repository include/exclude rules, source eligibility, cross-account
    consolidation, coverage reconciliation and durable inventory remain
    separate. Only trusted callers may retain observations; complete here
    means all enabled invocations reported success, not account completeness.

    :param configuration: Current validated effective deployment snapshot.
    :param registry: Trusted configured runtime registry.
    :param run_identity: Exact previously resolved run identity.
    :param working_directory: Trusted absolute control-plane directory.
    :param nonsecret: Explicit permitted child environment values.
    :param provider: Trusted scoped credential provider.
    :param authorize: Independent exact-request grant collaborator.
    :returns: Ordered scoped attempt outcomes and observations.
    :raises ApplicationError: Shared integrity or unexpected composition failure.
    """
    if (type(configuration) is not ForgeConfiguration or type(run_identity) is not RunPluginIdentity
            or run_identity.deployment_id != configuration.deployment_id):
        raise DiscoveryDispatchError("discovery deployment identity mismatch")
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
                ))
    return DiscoveryDispatch(tuple(attempts))
