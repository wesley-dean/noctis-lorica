"""Reconcile an explicitly authorized current source without changing identity.

ADR-073 composes the existing source policy and registry mutation port.
The caller supplies trusted observation provenance and current configuration;
no remote access, registration, migration, or credential retrieval occurs.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from noctis_lorica.credentials import OperationContext
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.project_registry import ProjectRecord, SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import RegistryMutationError, RegistryWriter
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope


@dataclass(frozen=True, slots=True, repr=False)
class SourceObservation:
    """Carry validated current source metadata, including transient access data.

    Construction alone does not prove authenticity, endpoint trust or freshness.
    URL and branch remain in memory and are not registry fields.
    """

    source: SourceBinding
    metadata: SourceMetadata
    clone_url: str
    default_branch: str | None
    fork: bool
    private: bool


@dataclass(frozen=True, slots=True, repr=False)
class ReconciledSource:
    """Return the committed record and associated transient observation.

    Success does not authorize checkout or establish current availability.
    The caller must independently revalidate authority before later work.
    """

    record: ProjectRecord
    observation: SourceObservation


def reconcile_source(
    writer: RegistryWriter, context: OperationContext, observation: object, *,
    current_configuration: Callable[[], ForgeConfiguration],
    authorize: Callable[[ProjectRecord, OperationContext, SourceObservation], bool],
) -> ReconciledSource | None:
    """Refresh one active current source owner under registry coordination.

    Require an independently trusted normalized discovery observation from
    the exact account and namespace represented by context. Revalidate its
    shape, including URL and branch, without interpreting it as authority.
    Match only the stable installation/native ID pair. Return None for an
    unreserved, unmatched identity; refuse retired identities and inactive
    owners. Never register or match by path, rename an allocated name,
    alter consumer associations, or reactivate a project.

    Refresh configuration and check source policy inside the mutation scope.
    The trusted authorizer must separately verify observation provenance,
    freshness, endpoint/account authority and permission to retain metadata;
    it must not perform remote calls or nested registry mutations under
    this lock. A stale or denied observation cannot publish a change.
    Configuration may change after the check; this is not a distributed
    transaction with the operator or forge. The existing writer detects
    stale registry state and reports uncertain publication outcomes.

    :param writer: Coordinated registry writer for the selected deployment.
    :param context: Exact independently selected discovery invocation context.
    :param observation: Normalized discovery repository object.
    :param current_configuration: Trusted callback returning current effective configuration.
    :param authorize: Trusted independent authorization check, exactly True to allow.
    :returns: Reconciled record and transient metadata, or None for an unknown identity.
    :raises ApplicationError: Invalid observation, mismatch, denial or registry failure.
    """
    if type(context) is not OperationContext or context.operation != "discover_repositories":
        raise RegistryMutationError("invalid source reconciliation context")
    observed = validate_repository_observation(observation, namespace=context.namespace)
    candidate = SourceObservation(
        SourceBinding(context.forge_instance_id, observed["native_id"]),
        SourceMetadata(observed["namespace"], observed["name"], observed["archived"]),
        observed["clone_url"], observed["default_branch"], observed["fork"], observed["private"],
    )
    with writer.transaction() as transaction:
        snapshot = transaction.snapshot
        # Even an unknown identity must pass current source policy before it
        # can be returned to a later, independently authorized onboarding path.
        configuration = current_configuration()
        if evaluate_repository_scope(
            configuration, context, source=candidate.source, metadata=candidate.metadata,
            fork=candidate.fork, private=candidate.private,
        ) is not RepositoryPolicyDecision.ALLOWED:
            raise RegistryMutationError("source reconciliation policy denied")
        record = snapshot.by_source(candidate.source)
        if record is None:
            if snapshot.source_reservations(candidate.source):
                raise RegistryMutationError("source has a historical reservation")
            return None
        if record.deployment_id != context.deployment_id or record.lifecycle != "active":
            raise RegistryMutationError("source reconciliation target is ineligible")
        try:
            allowed = authorize(record, context, candidate)
        except Exception:
            raise RegistryMutationError("source reconciliation authorization unavailable") from None
        if allowed is not True:
            raise RegistryMutationError("source reconciliation authorization denied")
        replacement = replace(record, metadata=candidate.metadata)
        updated = transaction.update(record, replacement)
        return ReconciledSource(updated, candidate)
