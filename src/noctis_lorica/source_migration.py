"""Compose explicit source migration with current target policy and registry mutation.

ADR-075 requires verified target provenance and independent administrative
authority. No automatic migration, remote I/O or credential lookup occurs.
"""

from collections.abc import Callable

from noctis_lorica.credentials import OperationContext
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.project_registry import ProjectRecord, SourceBinding, SourceMetadata
from noctis_lorica.registry_mutation import RegistryMutationError, RegistryWriter, SourceMigrationCommand
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope
from noctis_lorica.source_reconciliation import SourceObservation


def migrate_source(
    writer: RegistryWriter, command: SourceMigrationCommand, context: OperationContext,
    observation: object, *, current_configuration: Callable[[], ForgeConfiguration],
    authorize: Callable[[ProjectRecord, SourceMigrationCommand, OperationContext, SourceObservation], bool],
) -> ProjectRecord:
    """Explicitly rebind one active project to an independently verified new source.

    Require exact UUID and prior binding, distinct unreserved target binding,
    current target scope, and independent authority to migrate and retain
    existing associations. The trusted caller must verify target identity,
    provenance, freshness and administrative permission; no path inference.
    The old source may be unavailable. The target observation must be from
    an independently selected, correlated discovery operation.

    :param writer: Coordinated registry writer.
    :param command: Explicit scoped administrative migration request.
    :param context: Exact target discovery invocation context.
    :param observation: Normalized target repository object.
    :param current_configuration: Trusted current effective settings collaborator.
    :param authorize: Independent full migration authorizer, exactly True to allow.
    :returns: Committed record, including the appended reservation and audit event.
    :raises ApplicationError: Invalid, denied, conflicting or failed migration.
    """
    if (type(command) is not SourceMigrationCommand or type(context) is not OperationContext
            or context.operation != "discover_repositories"
            or context.deployment_id != command.deployment_id):
        raise RegistryMutationError("invalid source migration context")
    observed = validate_repository_observation(observation, namespace=context.namespace)
    target = SourceObservation(
        SourceBinding(context.forge_instance_id, observed["native_id"]),
        SourceMetadata(observed["namespace"], observed["name"], observed["archived"]),
        observed["clone_url"], observed["default_branch"], observed["fork"], observed["private"],
    )
    if target.source != command.target:
        raise RegistryMutationError("source migration observation mismatch")

    def check(record: ProjectRecord, request: SourceMigrationCommand, metadata: SourceMetadata) -> bool:
        """Recheck current target policy and exact migration authority under lock.

        :param record: Current registry owner.
        :param request: Validated explicit migration request.
        :param metadata: Verified target metadata.
        :returns: True only for a permitted target and independently authorized migration.
        """
        configuration = current_configuration()
        return (
            metadata == target.metadata
            and evaluate_repository_scope(configuration, context, source=target.source,
                                          metadata=metadata, fork=target.fork, private=target.private)
            is RepositoryPolicyDecision.ALLOWED
            and authorize(record, request, context, target) is True
        )

    with writer.transaction() as transaction:
        record = transaction.snapshot.by_id(command.project_id)
        if record is None:
            raise RegistryMutationError("source migration project not found")
        return transaction.migrate_source(record, command, target.metadata, authorize=check)
