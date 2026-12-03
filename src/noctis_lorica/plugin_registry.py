"""Own plugin registration and explicit instance selection under ADR-041.

The application-facing port and in-memory implementation consume discovery
observations structurally, without importing the filesystem adapter.  No
configuration parsing, executable resolution, or invocation occurs here.
Registry selection establishes declared compatibility, not authority to run.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from noctis_lorica.errors import ApplicationError
from noctis_lorica.plugin_manifest import PluginManifest, validate_manifest


class RegistryValidationError(ApplicationError):
    """Indicate invalid or ambiguous registration or instance binding data."""


class DuplicatePluginIDError(RegistryValidationError):
    """Indicate ambiguous installed implementation identity."""


class PluginSelectionError(ApplicationError):
    """Indicate that an explicit instance cannot satisfy a selection request."""


class MissingPluginError(RegistryValidationError):
    """Indicate a configured implementation is not installed."""


class IncompatibleBindingError(RegistryValidationError):
    """Indicate a binding has incompatible declared requirements."""


class MissingInstanceError(PluginSelectionError):
    """Indicate the requested instance has not been configured."""


class IncompatibleSelectionError(PluginSelectionError):
    """Indicate a selected instance lacks the requested compatibility."""


class InstallationObservation(Protocol):
    """Describe the read-only input supplied by a trusted discovery adapter.

    The adapter establishes filesystem provenance.  Structural conformance
    alone does not establish that the observation was obtained safely.
    """

    @property
    def manifest(self) -> PluginManifest:
        """Return the observed installation metadata."""
        ...

    @property
    def manifest_path(self) -> Path:
        """Return the observed absolute manifest path."""
        ...

    @property
    def executable_path(self) -> Path:
        """Return the observed absolute entry-point path."""
        ...


@dataclass(frozen=True, slots=True)
class PluginRegistration:
    """Retain validated metadata and observed paths in an immutable snapshot.

    Paths are observations, not executable identities or execution authority.
    Direct construction does not establish registration validation.
    """

    manifest: PluginManifest
    manifest_path: Path
    executable_path: Path


@dataclass(frozen=True, slots=True)
class InstanceBinding:
    """Describe a configured instance independently of its implementation.

    Instance IDs are deployment-local and separate from implementation IDs.
    Required capabilities constrain the binding; they are not grants of
    execution authority.  No credentials or integration settings are stored.
    Validate bindings by constructing a registry.
    """

    instance_id: str
    plugin_id: str
    kind: str
    required_capabilities: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RegisteredInstance:
    """Associate a validated instance binding with its installed implementation."""

    binding: InstanceBinding
    registration: PluginRegistration


class PluginRegistry(Protocol):
    """Application-owned read-only registry port for a deployment snapshot."""

    def inventory(self) -> tuple[PluginRegistration, ...]:
        """Return all registrations sorted by implementation ID."""
        ...

    def instances(self) -> tuple[RegisteredInstance, ...]:
        """Return all configured instances sorted by instance ID."""
        ...

    def select(
        self, instance_id: str, *, kind: str, required_capabilities: tuple[str, ...]
    ) -> RegisteredInstance:
        """Select an explicit instance with the requested declared compatibility.

        :param instance_id: Deployment-local configured instance identifier.
        :param kind: Required plugin kind.
        :param required_capabilities: Unique required capability identifiers;
            an empty tuple requests kind-only selection.
        :returns: The selected instance and its registration, without fallback.
        :raises PluginSelectionError: Invalid or unsatisfied selection request.
        """
        ...


def _identifier(value: object) -> bool:
    """Check the same bounded identifier grammar used by ADR-039.

    :param value: Instance, implementation, or capability identifier.
    :returns: True only for a valid lower-case ASCII identifier.
    """
    return (type(value) is str and 1 <= len(value) <= 128
            and re.fullmatch(r"[a-z0-9]+(?:[-._][a-z0-9]+)*", value) is not None)


def _requirements(kind: object, capabilities: object) -> bool:
    """Validate a kind and unique immutable capability requirement set.

    :param kind: Expected plugin kind.
    :param capabilities: Tuple of capability identifiers, possibly empty.
    :returns: True for valid requirement syntax, not operation semantics.
    """
    return (type(kind) is str and kind in ("forge", "scanner", "consumer")
            and type(capabilities) is tuple and len(capabilities) <= 128
            and all(_identifier(item) for item in capabilities)
            and len(set(capabilities)) == len(capabilities))


def _registration(observation: InstallationObservation) -> PluginRegistration:
    """Copy and validate metadata and lexical path consistency without I/O.

    :param observation: Record from a trusted discovery collaborator.
    :returns: Validated immutable registration.
    :raises RegistryValidationError: Invalid or inconsistent observed paths.
    :raises ManifestValidationError: Invalid or incompatible metadata.
    """
    try:
        manifest = validate_manifest(observation.manifest)
        manifest_path = observation.manifest_path
        executable_path = observation.executable_path
    except AttributeError:
        raise RegistryValidationError("invalid installation observation") from None
    for path in (manifest_path, executable_path):
        if (not isinstance(path, Path) or path.anchor != "/"
                or ".." in path.parts or "\x00" in str(path)):
            raise RegistryValidationError("invalid registration path")
    if (manifest_path.name != "plugin.json"
            or executable_path != manifest_path.parent / manifest.entrypoint):
        raise RegistryValidationError("inconsistent registration paths")
    return PluginRegistration(manifest, manifest_path, executable_path)


def _matches(
    registration: PluginRegistration, kind: str, capabilities: tuple[str, ...]
) -> bool:
    """Check declared compatibility without interpreting operation semantics.

    :param registration: Validated installed implementation.
    :param kind: Required kind.
    :param capabilities: Required capability identifiers.
    :returns: True when the kind and every requested capability match.
    """
    return (registration.manifest.kind == kind
            and all(item in registration.manifest.capabilities for item in capabilities))


@dataclass(frozen=True, slots=True, init=False)
class InMemoryPluginRegistry:
    """Validate an entire deployment snapshot before exposing any inventory.

    Construction copies observations and bindings into immutable records;
    ordering is lexical by ID, independent of input ordering.  There is no
    mutation or global state.  Rebuild for a new configuration or discovery
    snapshot.  Duplicate IDs are errors even if records are identical.
    """

    _inventory: tuple[PluginRegistration, ...]
    _instances: tuple[RegisteredInstance, ...]

    def __init__(
        self, observations: Iterable[InstallationObservation],
        bindings: Iterable[InstanceBinding],
    ) -> None:
        """Validate all observations and explicit instance bindings atomically.

        :param observations: Trusted adapter observations; consumed once.
        :param bindings: Configured instance declarations; consumed once.
        :raises RegistryValidationError: Duplicate IDs, invalid bindings,
            unknown implementations, incompatible requirements or invalid paths.
        :raises ManifestValidationError: Invalid or incompatible metadata.
        """
        installed: dict[str, PluginRegistration] = {}
        for observation in observations:
            registration = _registration(observation)
            plugin_id = registration.manifest.plugin_id
            if plugin_id in installed:
                raise DuplicatePluginIDError("duplicate plugin ID")
            installed[plugin_id] = registration
        instances: dict[str, RegisteredInstance] = {}
        for binding in bindings:
            if (type(binding) is not InstanceBinding
                    or not _identifier(binding.instance_id)
                    or not _identifier(binding.plugin_id)
                    or not _requirements(binding.kind, binding.required_capabilities)):
                raise RegistryValidationError("invalid instance binding")
            if binding.instance_id in instances:
                raise RegistryValidationError("duplicate instance ID")
            registration = installed.get(binding.plugin_id)
            if registration is None:
                raise MissingPluginError("unknown instance implementation")
            if not _matches(registration, binding.kind, binding.required_capabilities):
                raise IncompatibleBindingError("incompatible instance requirements")
            instances[binding.instance_id] = RegisteredInstance(binding, registration)
        object.__setattr__(self, "_inventory", tuple(installed[key] for key in sorted(installed)))
        object.__setattr__(self, "_instances", tuple(instances[key] for key in sorted(instances)))

    def inventory(self) -> tuple[PluginRegistration, ...]:
        """Return all registrations, including unconfigured implementations."""
        return self._inventory

    def instances(self) -> tuple[RegisteredInstance, ...]:
        """Return all configured instances in deterministic identifier order."""
        return self._instances

    def select(
        self, instance_id: str, *, kind: str, required_capabilities: tuple[str, ...]
    ) -> RegisteredInstance:
        """Select only the named configured instance, without execution.

        :param instance_id: Deployment-local instance ID, not a plugin ID.
        :param kind: Required kind of installed implementation.
        :param required_capabilities: Unique required capability identifiers.
        :returns: Selected immutable instance if all requirements are declared.
        :raises PluginSelectionError: Invalid, unknown, or incompatible request.
        """
        if not _identifier(instance_id) or not _requirements(kind, required_capabilities):
            raise PluginSelectionError("invalid selection requirements")
        for instance in self._instances:
            if instance.binding.instance_id == instance_id:
                if _matches(instance.registration, kind, required_capabilities):
                    return instance
                raise IncompatibleSelectionError("incompatible selection requirements")
        raise MissingInstanceError("unknown configured instance")
