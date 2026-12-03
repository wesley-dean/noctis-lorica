"""Define application-owned deployment configuration loading contracts.

The application consumes an explicit validated settings record without depending
on the filesystem adapter.  The record carries the source location so later
integration-specific path handling can use the same base.  It grants no
execution authority and does not resolve credentials or effective settings.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TypedDict


class StorageSettings(TypedDict):
    """Operator-owned persistent and temporary storage declarations."""

    root: str
    workspace_root: str
    retention_days: int


class PluginPaths(TypedDict):
    """Explicit plugin discovery and exclusion path declarations."""

    search_paths: list[str]
    excluded_roots: list[str]


class ExecutionSettings(TypedDict):
    """Deployment execution limits before instance or runtime overrides."""

    timeout_seconds: int
    workers: int


class DiscoveryPolicy(TypedDict):
    """Declared deployment eligibility and destination upper boundaries."""

    include_archived: bool
    include_forks: bool
    include_private: bool
    allowed_consumers: list[str]


class DeploymentSettings(TypedDict):
    """Validated version-one core shape with instance records in JSON form.

    Instance records retain their kind-specific fields and independently
    validated integration settings for later resolution.  The schema, not
    this annotation, is the authority for their contents.
    """

    schema_version: int
    deployment_id: str
    enabled: bool
    storage: StorageSettings
    plugins: PluginPaths
    execution: ExecutionSettings
    policy: DiscoveryPolicy
    instances: list[dict]


@dataclass(frozen=True)
class DeploymentConfiguration:
    """Carry one validated, caller-owned deployment document and its location.

    The source is an absolute resolved file path.  The settings are a fresh,
    mutable JSON tree owned by the caller; freezing this envelope does not
    freeze the nested data.  A modified or directly constructed record must
    not be treated as proof of validation or authorization.  Neither field
    belongs in automatic diagnostic representations.
    """

    source: Path = field(repr=False)
    settings: DeploymentSettings = field(repr=False)

    @property
    def base_directory(self) -> Path:
        """Return the resolved containing directory for relative declarations.

        :returns: Absolute configuration directory, without additional I/O.
        """
        return self.source.parent


class DeploymentConfigurationLoader(Protocol):
    """Application port for explicit read-only deployment configuration loading."""

    def load(self, location: str | Path) -> DeploymentConfiguration:
        """Read and validate the selected deployment without executing settings.

        :param location: Explicit operator-selected configuration file location.
        :returns: Validated settings and the resolved source location.
        :raises ConfigurationError: Missing, unreadable or invalid configuration.
        """
        ...
