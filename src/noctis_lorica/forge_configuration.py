"""Project validated deployment settings into explicit forge account scopes.

ADR-071 refines ADR-046 without changing the JSON schema. The existing
deployment validator owns shape, identity and trusted plugin configuration
validation. This boundary retains an independent snapshot for explicit
selection; it never authorizes requests, resolves secrets or contacts a forge.
"""

from collections.abc import Callable
from copy import deepcopy
from typing import Literal, NotRequired, TypedDict

from noctis_lorica.credentials import OperationContext
from noctis_lorica.deployment_configuration import DiscoveryPolicy
from noctis_lorica.deployment_schema import validate_deployment
from noctis_lorica.errors import ConfigurationError


class ForgeAccountSettings(TypedDict):
    """Declare one installation-local access identity and its scope.

    A credential ID is an external reference. Namespace and pattern
    declarations are not a grant; repository policy is evaluated separately.
    """

    id: str
    credential_id: str
    namespaces: list[str]
    include: list[str]
    exclude: list[str]


class ForgeInstanceSettings(TypedDict):
    """Describe one configured forge installation independently of its endpoint.

    Integration settings remain opaque to the core and require validation by
    the independently trusted implementation schema. Numeric limits may be
    absent in a deployment document or resolved by the existing resolver.
    """

    id: str
    plugin: str
    kind: Literal["forge"]
    enabled: bool
    required_capabilities: list[str]
    forge_instance_id: str
    accounts: list[ForgeAccountSettings]
    configuration: dict
    timeout_seconds: NotRequired[int]
    workers: NotRequired[int]


class ForgeConfigurationError(ConfigurationError):
    """Indicate a missing, disabled or inconsistent explicit forge scope."""


class ForgeConfiguration:
    """Retain validated forge declarations without sharing mutable settings.

    Construct from current decoded deployment or effective settings with the
    existing trusted plugin-settings validator. Returned records are fresh
    copies. The snapshot must be rebuilt when current configuration changes;
    it is neither a durable identity record nor an authorization token.
    """

    __slots__ = ("_deployment_id", "_enabled", "_instances", "_policy", "_enabled_instances", "_timeout_seconds")

    def __init__(
        self, deployment: object, *,
        validate_plugin_settings: Callable[[str, str, dict], None] | None = None,
    ) -> None:
        """Validate and retain an independent snapshot of all forge declarations.

        Validate the complete deployment, including non-forge records, to
        preserve uniqueness and cross-reference checks. No secret provider or
        remote service is consulted. The caller owns finite decoded JSON data
        and must prevent concurrent changes while the snapshot is constructed.

        :param deployment: Current decoded deployment or effective settings.
        :param validate_plugin_settings: Existing trusted schema collaborator;
            required for nonempty integration settings.
        :raises ConfigurationError: Invalid deployment or integration settings.
        """
        snapshot = deepcopy(deployment)
        validate_deployment(snapshot, validate_plugin_settings=validate_plugin_settings)
        self._deployment_id = snapshot["deployment_id"]
        self._enabled = snapshot["enabled"]
        self._timeout_seconds = snapshot["execution"]["timeout_seconds"]
        self._policy: DiscoveryPolicy = snapshot["policy"]
        self._enabled_instances = frozenset(
            (item["id"], item["kind"]) for item in snapshot["instances"]
            if self._enabled and item["enabled"]
            and (item["kind"] != "consumer" or item["id"] in self._policy["allowed_consumers"])
        )
        self._instances: dict[str, ForgeInstanceSettings] = {
            item["id"]: item for item in snapshot["instances"] if item["kind"] == "forge"
        }

    @property
    def deployment_id(self) -> str:
        """Return the validated deployment identifier.

        :returns: Stable administrative deployment identifier.
        """
        return self._deployment_id

    @property
    def timeout_seconds(self) -> int:
        """Return the validated deployment-level invocation timeout.

        Resolved per-instance settings take precedence when supplied.

        :returns: Deployment-level process deadline in seconds.
        """
        return self._timeout_seconds

    def permits_instance(self, instance_id: str, *, kind: str) -> bool:
        """Check the current configured enable and destination allowlist bounds.

        This declaration check neither selects a plugin nor authorizes an
        operation. Consumers must also be explicitly allowed destinations.

        :param instance_id: Exact selected configured instance identifier.
        :param kind: Required plugin kind.
        :returns: Whether that instance satisfies the declared upper bounds.
        """
        return (type(instance_id) is str and type(kind) is str
                and (instance_id, kind) in self._enabled_instances)

    @property
    def discovery_policy(self) -> DiscoveryPolicy:
        """Return an independent copy of the deployment eligibility declarations.

        These are upper bounds from the same snapshot as the selected account.
        They do not confer consumer authority or establish remote observations.

        :returns: Caller-owned copy of the policy mapping.
        """
        return deepcopy(self._policy)

    @property
    def instances(self) -> tuple[ForgeInstanceSettings, ...]:
        """Return forge declarations, including disabled ones, in document order.

        :returns: Independent copies of configured forge instances.
        """
        return tuple(deepcopy(item) for item in self._instances.values())

    def select(
        self, context: OperationContext,
    ) -> tuple[ForgeInstanceSettings, ForgeAccountSettings]:
        """Match an explicit invocation scope to its configured account.

        Match deployment, configured instance, installation, account and
        namespace exactly. Disabled deployment or instance settings deny
        selection. Never infer an account from hostname, repository ID,
        credential availability or declaration order. The returned reference
        must match an independently authorized grant when the existing
        environment builder is used. This lookup does not evaluate repository
        patterns, plugin capabilities, endpoint authority, current lifecycle
        or remote permissions.

        :param context: Explicit per-attempt forge operation context.
        :returns: Independent copies of the matching instance and account.
        :raises ForgeConfigurationError: Missing, disabled or mismatched scope.
        """
        if (type(context) is not OperationContext or context.kind != "forge"
                or context.deployment_id != self._deployment_id or not self._enabled):
            raise ForgeConfigurationError("invalid or disabled forge configuration scope")
        instance = self._instances.get(context.instance_id)
        if (instance is None or not instance["enabled"]
                or instance["forge_instance_id"] != context.forge_instance_id):
            raise ForgeConfigurationError("invalid or disabled forge configuration scope")
        for account in instance["accounts"]:
            if (account["id"] == context.account_id
                    and context.namespace in account["namespaces"]):
                return deepcopy(instance), deepcopy(account)
        raise ForgeConfigurationError("invalid or disabled forge configuration scope")
