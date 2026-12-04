"""Evaluate explicit current source policy under ADR-072.

This pure predicate consumes the same validated configuration snapshot as
credential scope selection. It does not obtain credentials, discover sources,
read registry state, infer lifecycle, or grant permission to retain/export
evidence. Callers must independently verify observations and current authority.
"""

from enum import StrEnum
from fnmatch import fnmatchcase

from noctis_lorica.credentials import OperationContext
from noctis_lorica.forge_configuration import ForgeConfiguration, ForgeConfigurationError
from noctis_lorica.project_registry import SourceBinding, SourceMetadata


class RepositoryPolicyDecision(StrEnum):
    """Fixed, non-reflecting reason codes for one selected account and source."""

    ALLOWED = "allowed"
    INVALID_OBSERVATION = "invalid_observation"
    SCOPE_DENIED = "scope_denied"
    EXCLUDED = "excluded"
    NOT_INCLUDED = "not_included"
    ARCHIVED = "archived"
    FORK = "fork"
    PRIVATE = "private"


def evaluate_repository_scope(
    configuration: ForgeConfiguration, context: OperationContext, *,
    source: SourceBinding, metadata: SourceMetadata, fork: bool, private: bool,
) -> RepositoryPolicyDecision:
    """Evaluate one normalized observation against one explicit account scope.

    Match the source installation and namespace to the operation context,
    and its native ID when the operation names a repository. Reuse the
    exact deployment/instance/account/namespace selection boundary. Match
    the complete canonical path case-sensitively, including slash characters;
    star matches zero or more characters, question mark exactly one.
    Explicit exclusions win over all includes. An empty include permits
    nothing. Apply all effective deployment eligibility flags.

    This is a source-policy decision only. A matching observation does
    not establish remote identity, freshness, authorization to invoke a
    plugin, lifecycle eligibility, retention authority or export authority.
    Rebuild the configuration from current effective settings before
    consequential operations and recheck independently observed metadata.
    Do not infer eligibility from another account or from visibility.

    :param configuration: Current validated forge configuration snapshot.
    :param context: Exact forge operation context for the selected account.
    :param source: Validated installation/native identity pair.
    :param metadata: Validated current observed namespace, name and archive flag.
    :param fork: Observed Boolean fork flag; unknown is not false.
    :param private: Observed Boolean nonpublic visibility flag.
    :returns: Fixed decision for this account and source.
    """
    if (type(source) is not SourceBinding or type(metadata) is not SourceMetadata
            or type(fork) is not bool or type(private) is not bool):
        return RepositoryPolicyDecision.INVALID_OBSERVATION
    if (type(configuration) is not ForgeConfiguration or type(context) is not OperationContext
            or context.forge_instance_id != source.forge_instance_id
            or context.namespace != metadata.namespace
            or (context.native_id is not None and context.native_id != source.native_id)):
        return RepositoryPolicyDecision.SCOPE_DENIED
    try:
        _, account = configuration.select(context)
    except ForgeConfigurationError:
        return RepositoryPolicyDecision.SCOPE_DENIED
    path = metadata.canonical_path
    if any(fnmatchcase(path, pattern) for pattern in account["exclude"]):
        return RepositoryPolicyDecision.EXCLUDED
    if not any(fnmatchcase(path, pattern) for pattern in account["include"]):
        return RepositoryPolicyDecision.NOT_INCLUDED
    policy = configuration.discovery_policy
    if metadata.archived and not policy["include_archived"]:
        return RepositoryPolicyDecision.ARCHIVED
    if fork and not policy["include_forks"]:
        return RepositoryPolicyDecision.FORK
    if private and not policy["include_private"]:
        return RepositoryPolicyDecision.PRIVATE
    return RepositoryPolicyDecision.ALLOWED
