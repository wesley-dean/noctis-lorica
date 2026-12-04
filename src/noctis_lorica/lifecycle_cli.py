"""Compose local administrative lifecycle commands under ADR-070.

The protected registry identity marker and root owner designate a local
POSIX administrative principal. This is not remote or human authentication.
"""

import argparse
import os
import stat

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.project_registry import ProjectRecord, _text
from noctis_lorica.registry_mutation import JsonRegistryWriter, LifecycleCommand
from noctis_lorica.registry_reader import _child, _read, _root, _stamp, registry_marker
from noctis_lorica.storage_preflight import StorageIdentity


class LifecycleAdministrationError(ApplicationError):
    """Indicate an administrative policy, confirmation or mode failure."""


def add_lifecycle_actions(actions: argparse._SubParsersAction) -> None:
    """Register administrative subcommands without accessing storage.

    :param actions: Project subcommand parser collection.
    """
    for action in ("archive", "restore", "delete"):
        parser = actions.add_parser(action, help=f"{action} a registered project", allow_abbrev=False)
        parser.add_argument("selector", metavar="UUID_NAME_OR_SOURCE_PATH")
        parser.add_argument("--storage-root", required=True, metavar="PATH")
        parser.add_argument("--deployment-id", required=True, metavar="ID")
        parser.add_argument("--storage-id", required=True, metavar="UUID")
        parser.add_argument("--registry-id", required=True, metavar="UUID")
        parser.add_argument("--reason", required=True, help="nonsecret administrative reason")
        parser.add_argument("--lock-timeout", type=float, default=10, metavar="SECONDS")
        parser.add_argument("--record-mode", choices=("0600", "0640", "0660"), default="0600")
        if action == "delete":
            parser.add_argument("--confirm-delete", metavar="PROJECT_UUID",
                                help="confirm logical deletion with the selected project UUID")


def _administrator(identity: StorageIdentity, registry_id: str) -> str:
    """Verify the local OS principal against independently identified storage.

    :param identity: Verified expected storage observation.
    :param registry_id: Independently expected registry identity.
    :returns: Numeric POSIX actor label derived from the current process.
    :raises LifecycleAdministrationError: Missing authority or unsafe marker.
    """
    uid = os.geteuid()
    if os.getuid() != uid:
        raise LifecycleAdministrationError("local administrative identity mismatch")
    try:
        with _root(identity) as root, _child(root, "registry", identity) as registry:
            if os.fstat(root).st_uid != uid:
                raise LifecycleAdministrationError("local administrative authorization denied")
            expected = registry_marker(identity, registry_id)
            marker, stamp = _read(registry, "identity", identity, len(expected))
            info = os.stat("identity", dir_fd=registry, follow_symlinks=False)
            if (marker != expected or _stamp(info) != stamp or info.st_uid != uid
                    or info.st_mode & 0o022):
                raise LifecycleAdministrationError("local administrative authorization denied")
    except OSError:
        raise LifecycleAdministrationError("local administrative identity unavailable") from None
    return f"posix-uid:{uid}"


def execute_lifecycle(arguments: argparse.Namespace) -> int:
    """Resolve and mutate one project under the coordinated registry writer.

    :param arguments: Explicit target, expected identities, action and reason.
    :returns: Zero after successful transaction exit and fixed acknowledgement.
    :raises ApplicationError: Policy, selection, confirmation or persistence failure.
    """
    from noctis_lorica.registry_cli import _observe_storage, _select

    _text(arguments.reason)
    guard_nonsecret_json(arguments.reason)
    identity = _observe_storage(arguments)
    actor = _administrator(identity, arguments.registry_id)
    mode = int(arguments.record_mode, 8)
    writer = JsonRegistryWriter(identity, registry_id=arguments.registry_id,
                                timeout_seconds=arguments.lock_timeout, mode=mode)
    with writer.transaction() as mutation:
        current = _select(mutation.snapshot, arguments.selector, include_path=True)
        if arguments.projects_action == "delete" and arguments.confirm_delete != current.project_id:
            raise LifecycleAdministrationError("logical deletion not confirmed")
        command = LifecycleCommand(current.deployment_id, current.project_id,
                                   arguments.projects_action, actor, arguments.reason)

        def authorize(record: ProjectRecord, request: LifecycleCommand) -> bool:
            """Recheck the principal and selected target's mode while coordinated."""
            if (record != current or request != command
                    or _administrator(identity, arguments.registry_id) != actor):
                return False
            with _root(identity) as root, _child(root, "registry", identity) as registry:
                with _child(registry, "projects", identity) as projects:
                    info = os.stat(record.project_id + ".json", dir_fd=projects, follow_symlinks=False)
                    return stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == mode

        mutation.transition(current, command, authorize=authorize)
    print("Project lifecycle request completed.")
    return 0
