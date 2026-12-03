"""Provide source-checkout-only fixtures for trusted synthetic executables.

Use actual discovery, registration and bounded invocation. Never supply real
credentials or private data. The temporary directory is not a sandbox.
"""

import re
import tempfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from noctis_lorica.credentials import CredentialGrant, OperationContext
from noctis_lorica.plugin_identity import capture_run_identity
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_protocol import MAX_RESPONSE_BYTES, MAX_STDERR_BYTES
from noctis_lorica.plugin_registry import InstanceBinding, InMemoryPluginRegistry
from noctis_lorica.plugin_runner import invoke_plugin

SYNTHETIC_CREDENTIAL = "noctis-conformance-synthetic-token"
_REFERENCE = "conformance-reference"
_ENTRY_COMPONENT = r"[A-Za-z0-9_][A-Za-z0-9._+-]*"


@dataclass(frozen=True, slots=True)
class _FixtureProvider:
    """Supply one synthetic value to the exact fixture attempt only."""

    context: OperationContext

    def resolve(self, credential_id: str, *, context: OperationContext) -> str | None:
        """Resolve the fixture reference without reading external state.

        :param credential_id: Requested synthetic reference.
        :param context: Requested invocation context.
        :returns: Fixed synthetic value for the matching scope, otherwise None.
        """
        if credential_id == _REFERENCE and context == self.context:
            return SYNTHETIC_CREDENTIAL
        return None


@dataclass(frozen=True, slots=True)
class PluginFixture:
    """Represent a temporary installed plugin and separate control directory."""

    root: Path
    search_root: Path
    installation: Path
    control: Path
    executable: Path

    def registry(self, bindings: Iterable[InstanceBinding] = ()) -> InMemoryPluginRegistry:
        """Discover and register the fixture using the production validators.

        :param bindings: Explicit configured instance bindings, or none.
        :returns: Validated registry snapshot.
        :raises ApplicationError: Discovery or registry validation fails.
        """
        return InMemoryPluginRegistry(
            discover_plugins([self.search_root], excluded_roots=[self.control]), bindings,
        )

    def invoke(
        self, context: OperationContext, request: dict, *, plugin_id: str,
        timeout_seconds: int = 5, stdout_limit: int = MAX_RESPONSE_BYTES,
        stderr_limit: int = MAX_STDERR_BYTES,
    ) -> dict[str, object]:
        """Bind and invoke one explicit fixture implementation with synthetic inputs.

        The caller supplies the independently constructed synthetic context and
        expected request; no real authorization or endpoint is established.

        :param context: Synthetic operation context.
        :param request: Nonsecret synthetic request document.
        :param plugin_id: Explicit implementation ID to bind.
        :param timeout_seconds: Bounded fixture process timeout.
        :param stdout_limit: Response byte limit.
        :param stderr_limit: Diagnostic byte limit.
        :returns: Validated response, including its original outcome.
        :raises ApplicationError: Discovery, selection, protocol or invocation fails.
        """
        registry = self.registry([InstanceBinding(context.instance_id, plugin_id, context.kind)])
        auth = {} if context.kind == "scanner" else {
            "credential_id": _REFERENCE,
            "grant": CredentialGrant(context, _REFERENCE),
            "provider": _FixtureProvider(context),
        }
        return invoke_plugin(
            registry, context, request, run_identity=capture_run_identity(
                registry, deployment_id=context.deployment_id, run_id="fixture-run"),
            working_directory=self.control,
            nonsecret={"PATH": "/usr/bin:/bin", "HOME": str(self.control / "home"),
                       "TMPDIR": str(self.control / "tmp"), "LC_ALL": "C"},
            timeout_seconds=timeout_seconds, stdout_limit=stdout_limit,
            stderr_limit=stderr_limit, **auth,
        )


@contextmanager
def installed_plugin(
    manifest: bytes, executable: bytes, *, entrypoint: str = "plugin",
) -> Iterator[PluginFixture]:
    """Install literal fixture bytes without interpreting the supplied manifest.

    Keep the explicit fixture path separate from manifest contents so malformed
    or incompatible manifests can be tested by production discovery. Only
    execute trusted test software; temporary roots do not prevent network or
    filesystem access. Cleanup is scoped to the allocated temporary tree.

    :param manifest: Exact synthetic manifest bytes, including invalid fixtures.
    :param executable: Trusted executable bytes (script or binary).
    :param entrypoint: Relative installation path for the executable bytes.
    :yields: Private fixture with installation and control paths.
    :raises ValueError: Unsafe fixture entrypoint or non-byte inputs.
    """
    if (type(manifest) is not bytes or type(executable) is not bytes
            or type(entrypoint) is not str or not 1 <= len(entrypoint) <= 1024
            or any(re.fullmatch(_ENTRY_COMPONENT, p) is None for p in entrypoint.split("/"))
            or entrypoint.split("/")[0] == "plugin.json"):
        raise ValueError("invalid conformance fixture input")
    with tempfile.TemporaryDirectory(prefix="noctis-conformance-") as temporary:
        root = Path(temporary).resolve()
        search = root / "plugins"
        installation = search / "fixture"
        control = root / "control"
        path = installation / entrypoint
        for directory in (search, installation):
            directory.mkdir(mode=0o700)
            directory.chmod(0o700)
        parent = installation
        for component in entrypoint.split("/")[:-1]:
            parent = parent / component
            parent.mkdir(mode=0o700)
            parent.chmod(0o700)
        for directory in (control, control / "home", control / "tmp"):
            directory.mkdir(mode=0o700)
            directory.chmod(0o700)
        document = installation / "plugin.json"
        document.write_bytes(manifest)
        document.chmod(0o600)
        path.write_bytes(executable)
        path.chmod(0o700)
        yield PluginFixture(root, search, installation, control, path)
