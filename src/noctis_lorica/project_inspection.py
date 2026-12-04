"""Inspect UUID-keyed project paths and settings under ADR-065.

Require a validated registry selection and independently verified storage.
No directories or settings are created, and no credential provider is used.
"""

import os
import stat
from contextlib import ExitStack

from noctis_lorica.errors import ConfigurationError
from noctis_lorica.project_registry import ProjectRecord
from noctis_lorica.registry_reader import RegistryReadError, _child, _read, _root
from noctis_lorica.storage_preflight import StorageIdentity, StoragePreflightError


def _paths(record: ProjectRecord) -> tuple[tuple[str, tuple[str, ...], bool], ...]:
    """Derive the reserved layout from a validated application UUID only.

    :param record: Selected immutable registry record.
    :returns: Labeled relative paths and directory indicators.
    """
    filename = record.project_id + ".json"
    return (("registry_record", ("registry", "projects", filename), False),
            ("project_settings", ("config", "projects", filename), False),
            ("reports", ("reports", record.project_id), True))


def _exists(root: int, parts: tuple[str, ...], directory: bool, identity: StorageIdentity) -> bool:
    """Check a literal path without following links or creating absent parents.

    :param root: Verified root descriptor.
    :param parts: Internal UUID-keyed relative path components.
    :param directory: Whether the final component must be a directory.
    :param identity: Independently observed storage identity.
    :returns: True for an observed suitable entry; false for absence.
    :raises RegistryReadError: Unsafe entry or directory.
    :raises OSError: Other filesystem failure.
    """
    try:
        with ExitStack() as stack:
            parent = root
            for component in parts[:-1]:
                parent = stack.enter_context(_child(parent, component, identity))
            if directory:
                stack.enter_context(_child(parent, parts[-1], identity))
            else:
                info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
                if (not stat.S_ISREG(info.st_mode) or info.st_dev != identity.device
                        or info.st_nlink != 1 or info.st_mode & 0o7007):
                    raise RegistryReadError("unsafe project file")
    except FileNotFoundError:
        return False
    return True


def locate_project_paths(identity: StorageIdentity, record: ProjectRecord) -> dict:
    """Report canonical UUID-keyed locations and locally observed presence.

    The caller must hold stable coordinated access across selection and this
    observation. Presence is not evidence of valid settings or scan artifacts.

    :param identity: Verified local storage identity.
    :param record: Validated selected project record from that deployment.
    :returns: Fresh JSON-shaped path and presence projection.
    :raises RegistryReadError: Unsafe, missing required, or inaccessible state.
    """
    if type(record) is not ProjectRecord or record.deployment_id != identity.deployment_id:
        raise RegistryReadError("project storage deployment mismatch")
    paths = {}
    try:
        with _root(identity) as root:
            for label, parts, directory in _paths(record):
                present = _exists(root, parts, directory, identity)
                if label == "registry_record" and not present:
                    raise RegistryReadError("selected registry record is missing")
                paths[label] = {"path": str(identity.root.joinpath(*parts)), "present": present}
    except (OSError, ValueError, StoragePreflightError):
        raise RegistryReadError("cannot inspect project paths") from None
    return {"schema_version": 1, "project_id": record.project_id, "paths": paths}


def load_project_settings(identity: StorageIdentity, record: ProjectRecord) -> dict:
    """Read protected UUID-keyed settings with the strict configuration decoder.

    Missing settings are an error, not an instruction to generate a skeleton
    or substitute inherited defaults. The resolver validates the decoded
    document against the selected UUID and deployment before use.

    :param identity: Verified local storage identity.
    :param record: Validated selected project record from that deployment.
    :returns: Decoded project settings object, not yet schema-validated.
    :raises ConfigurationError: Missing, unsafe or malformed settings.
    """
    from noctis_lorica.deployment_loader import MAX_CONFIGURATION_BYTES, _decode

    if type(record) is not ProjectRecord or record.deployment_id != identity.deployment_id:
        raise ConfigurationError("project storage deployment mismatch")
    try:
        with _root(identity) as root, _child(root, "config", identity) as config:
            with _child(config, "projects", identity) as projects:
                data, _ = _read(projects, record.project_id + ".json", identity, MAX_CONFIGURATION_BYTES)
        document = _decode(data)
    except (OSError, ValueError, StoragePreflightError, RegistryReadError):
        raise ConfigurationError("project settings unavailable or unsafe") from None
    if not isinstance(document, dict):
        raise ConfigurationError("invalid project settings object")
    return document
