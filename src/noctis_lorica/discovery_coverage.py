"""Aggregate expected account and namespace coverage without persistence."""

from dataclasses import dataclass

from noctis_lorica.discovery_dispatch import DiscoveryAttempt, DiscoveryDispatch, DiscoveryExclusion
from noctis_lorica.credentials import OperationContext
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.page_coverage import PageEvidence


class CoverageError(ApplicationError):
    """Indicate inconsistent trusted dispatch scope evidence."""


@dataclass(frozen=True, slots=True, repr=False)
class NamespaceCoverage:
    """Record one configured scope and its observed or missing completion evidence."""

    instance_id: str
    installation_id: str
    account_id: str
    namespace: str
    status: str
    reason: str
    admitted: int
    exclusions: tuple[DiscoveryExclusion, ...]
    page_evidence: PageEvidence | None
    error_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True, repr=False)
class AccountCoverage:
    """Group exact namespace coverage for one configured account."""

    instance_id: str
    installation_id: str
    account_id: str
    namespaces: tuple[NamespaceCoverage, ...]

    @property
    def complete(self) -> bool:
        """Report whether all required configured scopes completed."""
        return all(item.status in ("complete", "complete_empty", "excluded")
                   for item in self.namespaces)


@dataclass(frozen=True, slots=True, repr=False)
class DiscoveryCoverage:
    """Record administrative account coverage independently of source inventory."""

    deployment_id: str
    accounts: tuple[AccountCoverage, ...]

    @property
    def complete(self) -> bool:
        """Report required discovery completion, never security posture."""
        return all(account.complete for account in self.accounts)


def summarize_discovery_coverage(configuration: ForgeConfiguration,
                                 dispatch: DiscoveryDispatch) -> DiscoveryCoverage:
    """Match each expected account and namespace to its exact attempt.

    Missing attempts are incomplete, including empty/missing results.
    Legacy plugins have unknown individual page evidence; their correlated
    namespace outcomes are retained, never expanded into fictional pages.
    This trusted administrative model does not confer retention or export
    authority and does not mutate project records.

    :param configuration: Effective configuration used for this dispatch.
    :param dispatch: Trusted admitted dispatch for the same deployment.
    :returns: Ordered account and namespace coverage records.
    :raises CoverageError: Duplicate, extra or inconsistent scope.
    """
    if type(configuration) is not ForgeConfiguration or type(dispatch) is not DiscoveryDispatch:
        raise CoverageError("invalid coverage input")
    actual = {}
    requests = set()
    for attempt in dispatch.attempts:
        if type(attempt) is not DiscoveryAttempt or type(attempt.context) is not OperationContext:
            raise CoverageError("invalid coverage attempt")
        c = attempt.context
        key = c.instance_id, c.forge_instance_id, c.account_id, c.namespace
        if (c.deployment_id != configuration.deployment_id or c.operation != "discover_repositories"
                or c.kind != "forge" or key in actual or c.request_id in requests
                or attempt.outcome not in ("success", "partial", "failure", "excluded")
                or (attempt.outcome in ("failure", "excluded") and attempt.repositories)):
            raise CoverageError("inconsistent coverage attempt")
        actual[key] = attempt
        requests.add(c.request_id)
    accounts = []
    for instance in configuration.instances:
        for account in instance["accounts"]:
            scopes = []
            for namespace in account["namespaces"]:
                key = instance["id"], instance["forge_instance_id"], account["id"], namespace
                attempt = actual.pop(key, None)
                if attempt is None:
                    scopes.append(NamespaceCoverage(*key, "missing", "missing_attempt", 0, (), None, ()))
                    continue
                count = len(attempt.repositories)
                status = {"success": "complete", "partial": "partial",
                          "failure": "failed", "excluded": "excluded"}[attempt.outcome]
                evidence = attempt.page_evidence
                if (status == "complete" and count == 0 and not attempt.exclusions
                        and (evidence is None or all(page.rows == 0 for page in evidence.pages))):
                    status = "complete_empty"
                scopes.append(NamespaceCoverage(*key, status, attempt.reason, count,
                                                attempt.exclusions, evidence, attempt.error_codes))
            accounts.append(AccountCoverage(instance["id"], instance["forge_instance_id"],
                                            account["id"], tuple(scopes)))
    if actual:
        raise CoverageError("unexpected discovery coverage scope")
    return DiscoveryCoverage(configuration.deployment_id, tuple(accounts))
