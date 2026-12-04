"""Select an independently authorized checkout reference without resolving secrets.

ADR-083 applies current configuration order to admitted access references.
Selection is not an invocation, a credential grant, or a lifecycle check.
"""

from collections.abc import Callable
from dataclasses import dataclass

from noctis_lorica.credentials import OperationContext, _identifier
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration, ForgeInstanceSettings
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope


class CheckoutSelectionError(ApplicationError):
    """Indicate invalid evidence or unavailable authorized checkout access."""


@dataclass(frozen=True, slots=True, repr=False)
class CheckoutAccess:
    """Identify a selected exact checkout scope and external credential reference.

    The reference is not the secret value or a reusable grant. The caller
    must independently authorize the actual checkout and resolve the current
    credential through the existing provider and runner.
    """

    context: OperationContext
    credential_id: str


def select_checkout_access(
    configuration: ForgeConfiguration, source: ConsolidatedSource, *,
    request_id: str,
    authorize: Callable[[OperationContext, ConsolidatedSource, ForgeInstanceSettings, str], bool],
    account_override: str | None = None,
) -> CheckoutAccess:
    """Select one currently eligible admitted access reference in declared order.

    The trusted caller supplies current effective settings, a consistent
    admitted source from this deployment and a fresh checkout request ID.
    Require resolved exact revision evidence. Independently validate the
    selected installation, account, namespace, source policy, current
    endpoint and credential-reference authority. The callback receives
    the exact proposed checkout context, immutable source evidence, a
    caller-owned copy of the current integration settings and reference.
    It must establish current source and checkout permission and usable
    credential authority without returning a secret. Only True permits.

    Explicit False denies one candidate; without an override, another
    independently admitted candidate may be considered. An unavailable or
    malformed authorization decision fails selection rather than treating
    uncertainty as denial. An explicit override never falls back.
    No newly configured but unobserved account, cross-installation access,
    ambient credential, remote retry or secret resolution occurs. The
    caller must perform ADR-074 lifecycle and full invocation checks again
    before checkout, including actual current provider resolution.

    :param configuration: Current validated effective forge settings.
    :param source: Trusted consistent admitted source with access contexts.
    :param request_id: Fresh intended checkout invocation identifier.
    :param authorize: Independent current exact-source checkout authority.
    :param account_override: Optional exact installation-local account ID.
    :returns: Selected scope and external credential reference only.
    :raises CheckoutSelectionError: Invalid evidence or no authorized selection.
    """
    if (type(configuration) is not ForgeConfiguration or type(source) is not ConsolidatedSource
            or not _identifier(request_id) or not callable(authorize)
            or (account_override is not None and not _identifier(account_override))
            or type(source.source) is not SourceBinding or type(source.metadata) is not SourceMetadata
            or type(source.access) is not tuple or not source.access):
        raise CheckoutSelectionError("invalid checkout selection input")
    try:
        row = validate_repository_observation(source.observation(), namespace=source.metadata.namespace)
    except ApplicationError:
        raise CheckoutSelectionError("invalid checkout observation") from None
    if row["source_state"] != "resolved":
        raise CheckoutSelectionError("checkout revision unavailable")

    admitted = {}
    for context in source.access:
        if (type(context) is not OperationContext or context.kind != "forge"
                or context.operation != "discover_repositories"
                or context.deployment_id != configuration.deployment_id
                or context.forge_instance_id != source.source.forge_instance_id
                or context.namespace != source.metadata.namespace
                or context.request_id == request_id or context.account_id in admitted):
            raise CheckoutSelectionError("invalid admitted checkout reference")
        admitted[context.account_id] = context

    for instance in configuration.instances:
        if instance["forge_instance_id"] != source.source.forge_instance_id:
            continue
        for account in instance["accounts"]:
            account_id = account["id"]
            if account_override is not None and account_id != account_override:
                continue
            previous = admitted.get(account_id)
            if previous is None or previous.instance_id != instance["id"]:
                continue
            context = OperationContext(
                configuration.deployment_id, instance["id"], "forge", "checkout", request_id,
                forge_instance_id=source.source.forge_instance_id, account_id=account_id,
                namespace=source.metadata.namespace, native_id=source.source.native_id,
            )
            policy = evaluate_repository_scope(
                configuration, context, source=source.source, metadata=source.metadata,
                fork=source.fork, private=source.private,
            )
            if policy is not RepositoryPolicyDecision.ALLOWED:
                continue
            selected, current_account = configuration.select(context)
            reference = current_account["credential_id"]
            try:
                allowed = authorize(context, source, selected, reference)
            except Exception:
                raise CheckoutSelectionError("checkout authority unavailable") from None
            if allowed is True:
                return CheckoutAccess(context, reference)
            if allowed is not False:
                raise CheckoutSelectionError("invalid checkout authority decision")
    raise CheckoutSelectionError("no authorized checkout reference")
