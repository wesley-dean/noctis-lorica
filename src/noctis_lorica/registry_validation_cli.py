"""Validate an explicitly selected registry without adopting or writing it."""

import argparse
import json
import sys
from typing import Callable

from noctis_lorica.project_registry import RegistryValidationError, _uuid
from noctis_lorica.registry_reader import MAX_PROJECTS, JsonRegistryReader, RegistryReadError
from noctis_lorica.storage_preflight import StorageIdentity, StoragePreflightError


# Map only exact, repository-owned reader diagnostics to fixed public text.
# Unknown exceptions and arbitrary record values must not reach the console.
_READER_DIAGNOSTICS = {
    "expected registry path or file missing": "expected registry path or file missing",
    "registry identity mismatch": "registry identity mismatch",
    "invalid registry JSON or record schema": "invalid registry JSON or record schema",
    "registry contains duplicate or invalid reservations": "duplicate or invalid registry reservations",
    "duplicate registry JSON member": "duplicate registry JSON member",
    "invalid registry JSON number": "invalid registry JSON number",
    "registry filename UUID mismatch": "registry filename UUID mismatch",
    "invalid registry project filename": "invalid registry project filename",
    "invalid or excessive registry entries": "invalid or excessive registry entries",
    "unsafe registry directory": "unsafe registry directory",
    "unsafe or oversized registry file": "unsafe or oversized registry file",
    "registry file changed during read": "registry file changed during read",
    "registry directories or identity changed": "registry directories or identity changed",
    "registry file changed during snapshot": "registry file changed during snapshot",
    "registry inventory changed during snapshot": "registry inventory changed during snapshot",
}


def add_validation_action(actions: argparse._SubParsersAction) -> None:
    """Register explicit target and membership evidence choices.

    :param actions: Project command subparser collection.
    """
    parser = actions.add_parser("validate", help="validate registry or backup integrity", allow_abbrev=False)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--storage-root", metavar="PATH")
    target.add_argument("--backup-root", metavar="PATH")
    parser.add_argument("--deployment-id", required=True, metavar="ID")
    parser.add_argument("--storage-id", required=True, metavar="UUID")
    parser.add_argument("--registry-id", required=True, metavar="UUID")
    membership = parser.add_mutually_exclusive_group(required=True)
    membership.add_argument("--expected-project-id", action="append", metavar="UUID",
                            help="independently retained expected UUID (repeatable)")
    membership.add_argument("--expect-empty", action="store_true")
    membership.add_argument("--observed-only", action="store_true",
                            help="live structural validation without membership evidence")
    parser.add_argument("--format", choices=("text", "json"), default="text")


def _failure(message: str, *, status: int = 1) -> int:
    """Emit a fixed caller-selected diagnostic without partial success output.

    :param message: Repository-owned constant, never raw input or exception text.
    :param status: Nonzero CLI exit status.
    :returns: The supplied failure status.
    """
    print(f"noctis: {message}", file=sys.stderr)
    return status


def validate_registry(
    arguments: argparse.Namespace,
    *,
    observe_storage: Callable[[argparse.Namespace], StorageIdentity],
) -> int:
    """Validate observed records and, when supplied, exact expected membership.

    Reuse the read-only identity observation and existing complete registry
    reader. A backup must have independently retained expected membership,
    including tombstones. Structural-only validation is explicitly limited to
    a live root. Neither mode authenticates history, verifies backup freshness,
    or authorizes restoration. The operator ensures stable trusted access;
    no lock creation, write preflight, credentials or remote calls occur.

    :param arguments: Explicit parsed target, identities and membership options.
    :param observe_storage: Existing read-only root identity composition.
    :returns: Zero after complete validation, one for registry or membership
        inconsistency, or three for invalid independent inputs or root identity.
    """
    backup = arguments.backup_root is not None
    if backup and arguments.observed_only:
        return _failure("backup validation requires independent expected membership", status=3)
    expected = None
    if not arguments.observed_only:
        ids = arguments.expected_project_id or []
        if len(ids) > MAX_PROJECTS:
            return _failure("invalid expected project membership", status=3)
        try:
            for project_id in ids:
                _uuid(project_id)
        except RegistryValidationError:
            return _failure("invalid expected project membership", status=3)
        expected = set(ids)
        if len(expected) != len(ids):
            return _failure("duplicate expected project UUID", status=3)

    try:
        identity = observe_storage(argparse.Namespace(
            storage_root=arguments.backup_root if backup else arguments.storage_root,
            deployment_id=arguments.deployment_id, storage_id=arguments.storage_id,
        ))
    except StoragePreflightError:
        return _failure("expected storage identity or path invalid or unavailable", status=3)
    try:
        snapshot = JsonRegistryReader(identity, registry_id=arguments.registry_id).read()
    except RegistryReadError as error:
        diagnostic = _READER_DIAGNOSTICS.get(str(error), "expected registry unavailable or invalid")
        return _failure(diagnostic)

    observed = {record.project_id for record in snapshot.records}
    if expected is not None and observed != expected:
        missing = len(expected - observed)
        unexpected = len(observed - expected)
        # Counts are derived from bounded sets, not untrusted text.
        return _failure(f"registry membership mismatch (missing={missing}, unexpected={unexpected})")
    document = {
        "schema_version": 1,
        "target": "backup" if backup else "live",
        "structural_validation": "passed",
        "membership_validation": "not_verified" if expected is None else "matched",
        "observed_projects": len(observed),
    }
    if arguments.format == "json":
        print(json.dumps(document, indent=2))
    else:
        for name, value in document.items():
            print(f"{name}: {value}")
    return 0
