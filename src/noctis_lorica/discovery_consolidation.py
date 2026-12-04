"""Consolidate independently admitted discovery observations without I/O.

ADR-082 groups by stable installation/native identity, preserves exact
access references, and withholds conflicting evidence. The input must
come from the trusted admission boundary of one deployment dispatch.
"""

from collections import Counter
from dataclasses import dataclass

from noctis_lorica.credentials import OperationContext
from noctis_lorica.discovery_dispatch import DiscoveryAttempt, DiscoveryDispatch, DiscoveryExclusion
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.project_registry import SourceBinding, SourceMetadata
from noctis_lorica.repository_policy import RepositoryPolicyDecision, evaluate_repository_scope


class ConsolidationError(ApplicationError):
    """Indicate malformed or mixed-deployment trusted dispatch input."""


@dataclass(frozen=True, slots=True, repr=False)
class ConsolidatedSource:
    """Retain consistent immutable source evidence and admitted access references.

    References preserve the original discovery context, not a credential,
    checkout authorization or current retention grant. Revalidate before use.
    """

    source: SourceBinding
    metadata: SourceMetadata
    clone_url: str
    default_branch: str | None
    source_state: str
    revision_algorithm: str | None
    revision_oid: str | None
    fork: bool
    private: bool
    access: tuple[OperationContext, ...]

    def observation(self) -> dict:
        """Return an independent normalized observation for later validation.

        :returns: Fresh version-one normalized repository row.
        """
        revision = None if self.revision_algorithm is None else {
            "algorithm": self.revision_algorithm, "oid": self.revision_oid,
        }
        return {
            "native_id": self.source.native_id, "namespace": self.metadata.namespace,
            "name": self.metadata.name, "canonical_path": self.metadata.canonical_path,
            "clone_url": self.clone_url, "default_branch": self.default_branch,
            "source_state": self.source_state, "revision": revision,
            "archived": self.metadata.archived, "fork": self.fork, "private": self.private,
        }


@dataclass(frozen=True, slots=True, repr=False)
class SourceConflict:
    """Identify an admitted source withheld because its observations disagree."""

    source: SourceBinding
    reason: str = "conflicting_observations"


@dataclass(frozen=True, slots=True, repr=False)
class ConsolidatedInventory:
    """Retain admitted consistent sources and explicit incomplete-work evidence.

    Conflict identities and source/access records are protected administrative
    metadata. Rejected rows contribute only fixed aggregate reason/count data.
    Original attempt coverage remains separately available in the dispatch.
    """

    deployment_id: str
    sources: tuple[ConsolidatedSource, ...]
    conflicts: tuple[SourceConflict, ...]
    rejected: tuple[DiscoveryExclusion, ...]
    dispatch_complete: bool

    @property
    def complete(self) -> bool:
        """Return whether dispatch and consolidation completed without errors.

        :returns: False on incomplete dispatch, rejected rows or conflicts.
        """
        return self.dispatch_complete and not self.conflicts and not self.rejected


def _key(context: OperationContext) -> tuple[str, str, str, str]:
    """Order access references deterministically, without selecting credentials.

    :param context: Exact original discovery context.
    :returns: Configured instance, account, namespace and request identifiers.
    """
    return context.instance_id, context.account_id, context.namespace, context.request_id


def consolidate_discovery(configuration: ForgeConfiguration,
                          dispatch: DiscoveryDispatch) -> ConsolidatedInventory:
    """Group one trusted admitted dispatch by installation and opaque native ID.

    Revalidate the normalized shape and current declared source policy for
    every admitted row. Never manufacture an access reference from visibility,
    a different account, a matching path, or an excluded attempt. Previously
    admitted provenance and retention permission are trusted inputs, not
    established by this pure function; the caller must independently refresh
    that authority before retention and consequential work.

    Require exactly one attempt per declared instance/account/namespace
    within this dispatch, and distinct request IDs. A malformed shared
    envelope fails closed. A rejected row contributes only a fixed count
    and makes consolidation incomplete. For each stable identity, compare
    every normalized field exactly, including branch, revision, source
    state and visibility. Withhold the entire conflicting identity rather
    than choosing a preferred account or a newer-looking observation.
    Independent consistent identities remain available. Equal paths or
    native IDs on different installations do not establish identity.

    :param configuration: Current validated effective deployment snapshot.
    :param dispatch: Trusted result of a single admitted discovery dispatch.
    :returns: Deterministically ordered immutable candidates and errors.
    :raises ConsolidationError: Malformed or mixed-deployment dispatch.
    """
    if type(configuration) is not ForgeConfiguration or type(dispatch) is not DiscoveryDispatch:
        raise ConsolidationError("invalid consolidation input")
    grouped = {}
    conflicts = set()
    rejected = Counter()
    requests, scopes = set(), set()
    for attempt in dispatch.attempts:
        if type(attempt) is not DiscoveryAttempt:
            raise ConsolidationError("invalid discovery attempt")
        context = attempt.context
        if (type(context) is not OperationContext or context.kind != "forge"
                or context.operation != "discover_repositories"
                or context.deployment_id != configuration.deployment_id
                or attempt.outcome not in ("success", "partial", "failure", "excluded")
                or type(attempt.repositories) is not tuple
                or (attempt.outcome in ("failure", "excluded") and attempt.repositories)):
            raise ConsolidationError("invalid discovery attempt")
        scope = _key(context)[:3]
        if context.request_id in requests or scope in scopes:
            raise ConsolidationError("duplicate discovery attempt")
        requests.add(context.request_id)
        scopes.add(scope)
        seen = set()
        for raw in attempt.repositories:
            try:
                row = validate_repository_observation(raw, namespace=context.namespace)
                source = SourceBinding(context.forge_instance_id, row["native_id"])
                metadata = SourceMetadata(row["namespace"], row["name"], row["archived"])
            except ApplicationError:
                rejected["invalid_observation"] += 1
                continue
            decision = evaluate_repository_scope(
                configuration, context, source=source, metadata=metadata,
                fork=row["fork"], private=row["private"],
            )
            if decision is not RepositoryPolicyDecision.ALLOWED:
                rejected[decision.value] += 1
                continue
            if source in seen:
                conflicts.add(source)
            seen.add(source)
            existing = grouped.get(source)
            if existing is None:
                grouped[source] = (row, metadata, [context])
            elif existing[0] != row:
                conflicts.add(source)
            else:
                existing[2].append(context)
    sources = []
    ordered = sorted(grouped, key=lambda source: (source.forge_instance_id, source.native_id))
    for source in ordered:
        if source in conflicts:
            continue
        row, metadata, access = grouped[source]
        revision = row["revision"]
        sources.append(ConsolidatedSource(
            source, metadata, row["clone_url"], row["default_branch"], row["source_state"],
            None if revision is None else revision["algorithm"],
            None if revision is None else revision["oid"], row["fork"], row["private"],
            tuple(sorted(access, key=_key)),
        ))
    return ConsolidatedInventory(
        configuration.deployment_id, tuple(sources),
        tuple(SourceConflict(source) for source in ordered if source in conflicts),
        tuple(DiscoveryExclusion(reason, rejected[reason]) for reason in sorted(rejected)),
        dispatch.complete,
    )
