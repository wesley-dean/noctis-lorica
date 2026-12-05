"""Compose selected access, current eligibility, invocation and exact checkout.

The context manager owns its allocated workspace until exit, or borrows an
explicit fresh caller-owned source directory under ADR-120. Source is never
a trusted control directory or durable artifact. Scanner isolation and
subsequent work authorization remain separately governed.
"""

import os
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from noctis_lorica.checkout_selection import CheckoutAccess
from noctis_lorica.credentials import CredentialGrant, CredentialProvider, OperationContext
from noctis_lorica.discovery_consolidation import ConsolidatedSource
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_configuration import ForgeConfiguration
from noctis_lorica.forge_protocol import validate_repository_observation
from noctis_lorica.git_checkout import GitWorkspace, private_directory
from noctis_lorica.plugin_identity import RunPluginIdentity
from noctis_lorica.plugin_registry import PluginRegistry
from noctis_lorica.plugin_runner import invoke_plugin
from noctis_lorica.project_eligibility import EligibilityStatus, ProjectWork, run_guarded_work
from noctis_lorica.project_registry import ProjectRecord
from noctis_lorica.registry_mutation import RegistryWriter
from noctis_lorica.source_reconciliation import SourceObservation


class CheckoutError(ApplicationError):
    """Indicate unavailable authorized checkout or unsafe workspace."""


@contextmanager
def checkout_workspace(
    writer: RegistryWriter, work: ProjectWork, source: ConsolidatedSource, access: CheckoutAccess, *,
    current_configuration: Callable[[ProjectRecord], ForgeConfiguration],
    current_observation: Callable[[ProjectRecord], tuple[OperationContext, SourceObservation]],
    authorize: Callable[[ProjectRecord, ProjectWork, OperationContext, SourceObservation, dict, str], CredentialGrant | None],
    registry: PluginRegistry, run_identity: RunPluginIdentity, provider: CredentialProvider,
    scratch_root: Path, working_directory: Path, nonsecret: Mapping[str, str],
    reserved_source: Path | None = None,
) -> Iterator[Path]:
    """Yield only a verified exact checkout; clean the attempt directory on exit.

    Require the selected admitted access reference and exact planned work.
    Under current registry coordination, verify current source metadata,
    configuration, pinned plugin and full request authority. Collaborators
    under that lock must be bounded, local and independently trusted.
    Execute only after the guard releases normally. The provider resolves
    the current exact credential during invocation. No fallback occurs.
    Caller owns the private scratch/control roots and trusted tool path;
    no concurrent writer or untrusted process may access the attempt.
    A successful checkout is not a durable grant or scan authorization.

    :param writer: Current coordinated project registry.
    :param work: Intended exact checkout attempt for an existing project.
    :param source: Trusted admitted consolidated source and exact revision.
    :param access: Selected checkout context and credential reference.
    :param current_configuration: Current effective settings loader.
    :param current_observation: Independently current source evidence loader.
    :param authorize: Independent full-request authority returning an exact grant.
    :param registry: Trusted runtime plugin registry.
    :param run_identity: Previously captured/verified plugin identity.
    :param provider: Current scoped credential resolver.
    :param scratch_root: Private dedicated local attempt parent.
    :param working_directory: Trusted control-plane working directory.
    :param nonsecret: Explicit permitted child environment.
    :param reserved_source: Optional already allocated empty source under a
        private direct child of scratch_root. Caller owns retention and cleanup
        even after failure; never reuse an attempted workspace.
    :yields: Verified untrusted source directory without Git control metadata.
    :raises ApplicationError: Eligibility, authorization, invocation or cleanup failure.
    """
    if (type(work) is not ProjectWork or work.operation != "checkout"
            or type(source) is not ConsolidatedSource or type(access) is not CheckoutAccess
            or type(access.context) is not OperationContext):
        raise CheckoutError("invalid checkout attempt")
    context = access.context
    row = validate_repository_observation(source.observation(), namespace=source.metadata.namespace)
    if (row["source_state"] != "resolved" or work.source != source.source
            or context.kind != "forge" or context.operation != work.operation
            or context.deployment_id != work.deployment_id or context.instance_id != work.instance_id
            or context.request_id != work.request_id or context.native_id != source.source.native_id
            or context.forge_instance_id != source.source.forge_instance_id
            or context.namespace != source.metadata.namespace):
        raise CheckoutError("checkout attempt mismatch")
    admitted = tuple(item for item in source.access if (
        type(item) is OperationContext and item.kind == "forge"
        and item.operation == "discover_repositories" and item.deployment_id == context.deployment_id
        and item.instance_id == context.instance_id and item.forge_instance_id == context.forge_instance_id
        and item.account_id == context.account_id and item.namespace == context.namespace
        and item.request_id != context.request_id))
    if len(admitted) != 1:
        raise CheckoutError("checkout access not admitted")
    private_directory(scratch_root)
    try:
        control = working_directory.resolve(strict=True)
    except (OSError, RuntimeError):
        raise CheckoutError("invalid checkout control directory") from None
    if (control == scratch_root or control in scratch_root.parents or scratch_root in control.parents):
        raise CheckoutError("checkout and control directories overlap")
    temporary = None
    try:
        if reserved_source is None:
            temporary = tempfile.TemporaryDirectory(prefix="checkout-", dir=scratch_root)
            workspace = Path(temporary.name) / "source"
            workspace.mkdir(mode=0o700)
        else:
            workspace = reserved_source
            if (not isinstance(workspace, Path) or workspace.name != "source"
                    or workspace.parent.parent != scratch_root):
                raise CheckoutError("invalid reserved checkout workspace")
            private_directory(workspace.parent)
            private_directory(workspace)
            if (any(workspace.iterdir()) or os.path.lexists(workspace.parent / "git")
                    or os.path.lexists(workspace.parent / "home")):
                raise CheckoutError("reserved checkout workspace not fresh")
    except OSError:
        if temporary is not None:
            temporary.cleanup()
        raise CheckoutError("checkout allocation failed") from None
    try:
        state = {}

        def settings(record: ProjectRecord) -> ForgeConfiguration:
            """Capture the exact validated current snapshot checked by the guard."""
            configuration = current_configuration(record)
            state["configuration"] = configuration
            return configuration

        def permitted(record, planned, observed_context, observed) -> bool:
            """Bind current evidence, plugin identity and full request to the grant."""
            if (observed_context not in (admitted[0], context)
                    or observed != SourceObservation(source.source, source.metadata,
                                                     source.clone_url, source.default_branch,
                                                     source.fork, source.private)):
                return False
            configuration = state["configuration"]
            instance, account = configuration.select(context)
            if account["credential_id"] != access.credential_id:
                return False
            capabilities = tuple(dict.fromkeys((*instance["required_capabilities"], "checkout")))
            selected = registry.select(context.instance_id, kind="forge", required_capabilities=capabilities)
            if (selected.binding.plugin_id != instance["plugin"]
                    or selected.registration.manifest.plugin_id != instance["plugin"]):
                return False
            run_identity.verify(selected, deployment_id=context.deployment_id)
            request = {
                "contract_version": selected.registration.manifest.contract_version,
                "request_id": context.request_id, "instance_id": context.instance_id,
                "operation": "checkout", "configuration": instance["configuration"],
                "parameters": {
                    "scope": {"forge_instance_id": context.forge_instance_id,
                              "account_id": context.account_id, "namespace": context.namespace},
                    "native_id": context.native_id, "clone_url": row["clone_url"],
                    "revision": row["revision"], "workspace": str(workspace),
                },
            }
            grant = authorize(record, planned, observed_context, observed, deepcopy(request), access.credential_id)
            if (type(grant) is not CredentialGrant or grant.context != context
                    or grant.credential_id != access.credential_id):
                return False
            state.update(request=request, grant=grant,
                         timeout=instance.get("timeout_seconds", configuration.timeout_seconds))
            return True

        def execute(record, planned) -> None:
            """Invoke exactly once after the guard releases successfully."""
            response = invoke_plugin(
                registry, context, state["request"], run_identity=run_identity,
                working_directory=control, nonsecret=nonsecret, timeout_seconds=state["timeout"],
                credential_id=access.credential_id, grant=state["grant"], provider=provider,
            )
            if response["outcome"] != "success":
                raise CheckoutError("checkout plugin failed")
            git = GitWorkspace(workspace, path=nonsecret.get("PATH", os.defpath),
                               timeout_seconds=state["timeout"])
            git.verify(row["revision"])
            git.discard_metadata()

        decision, _ = run_guarded_work(
            writer, work, current_configuration=settings, current_observation=current_observation,
            authorize=permitted, execute=execute,
        )
        if decision.status is not EligibilityStatus.ALLOWED:
            raise CheckoutError("checkout not eligible")
        yield workspace
    finally:
        if temporary is not None:
            try:
                temporary.cleanup()
            except OSError:
                raise CheckoutError("checkout cleanup failed") from None
