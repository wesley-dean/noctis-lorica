"""Compose read-only historical generation inspection under ADR-118.

Require independent expected identities and explicit operator protection
and writer-quiescence assertion. The assertion is an administrative
prerequisite, not a measured lock. Render only selected guarded metadata.
"""

import argparse
import json

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.generation_inspection import (
    GenerationInspectionError, inspect_generation, list_generations,
)
from noctis_lorica.registry_cli import _observe_storage
from noctis_lorica.registry_reader import JsonRegistryReader
from noctis_lorica.scan_manifest import ScanManifest, _uuid


def add_generation_command(commands: argparse._SubParsersAction) -> None:
    """Register independent list, show and verify actions without I/O.

    :param commands: Root CLI subcommand collection.
    """
    group = commands.add_parser("generations", help="inspect historical scan evidence",
                                allow_abbrev=False)
    actions = group.add_subparsers(dest="generation_action", required=True)
    listing = actions.add_parser("list", help="list candidate generation UUIDs", allow_abbrev=False)
    show = actions.add_parser("show", help="inspect declared historical provenance", allow_abbrev=False)
    verify = actions.add_parser("verify", help="verify entire report inventory", allow_abbrev=False)
    for parser in (listing, show, verify):
        parser.add_argument("--storage-root", required=True, metavar="PATH")
        parser.add_argument("--deployment-id", required=True, metavar="ID")
        parser.add_argument("--storage-id", required=True, metavar="UUID")
        parser.add_argument("--registry-id", required=True, metavar="UUID")
        parser.add_argument("--project-id", required=True, metavar="UUID")
        parser.add_argument("--run-id", required=True, metavar="UUID")
        parser.add_argument("--confirm-quiescent", action="store_true", required=True,
                            help="assert protected stable storage and independent writer quiescence")
        parser.add_argument("--format", choices=("text", "json"), default="text")
    for parser in (show, verify):
        parser.add_argument("--generation-id", required=True, metavar="UUID")
    verify.add_argument("--expected-manifest-sha256", required=True, metavar="SHA256",
                        help="independently retained canonical manifest digest")


def _view(manifest: ScanManifest, observed_digest: str, canonical: bool,
          verified: bool) -> dict:
    """Project declared provenance while withholding report paths and contents.

    Preserve analyzer reasons and null observations. Scope patterns and
    per-file inventory may disclose sensitive names; display counts instead.
    The structural guard cannot prove that opaque metadata contains no secret.

    :param manifest: Validated selected manifest.
    :param observed_digest: SHA-256 of exact observed sibling bytes.
    :param canonical: Whether the observed bytes are canonical.
    :param verified: Whether independent complete inventory comparison passed.
    :returns: Selected JSON-shaped administrative metadata.
    """
    document = manifest.document()
    keys = ("deployment_id", "project_id", "run_id", "generation_id",
            "scanner_instance_id", "source", "plugin", "tool", "configuration",
            "started_at", "finished_at", "execution", "outcome", "analyzers")
    return {
        **{key: document[key] for key in keys},
        "manifest_schema_version": document["schema_version"],
        "observed_manifest_sha256": observed_digest,
        "canonical_manifest": canonical,
        "integrity": "verified" if verified else "not_verified",
        "scope": {"include_count": len(document["scope"]["include"]),
                  "exclude_count": len(document["scope"]["exclude"]),
                  "expected_analyzers": document["scope"]["expected_analyzers"]},
        "inventory_entry_count": len(document["inventory"]),
        "artifact_count": len(document["artifacts"]),
    }


def inspect_generations(arguments: argparse.Namespace) -> int:
    """Validate independent identities and dispatch one historical observation.

    Validate the complete registry and require exact UUID membership,
    regardless of lifecycle. Historical evidence can predate source migration.
    Protect the relevant registry and report namespace for the entire
    observation. No write preflight, lock acquisition or initialization.

    :param arguments: Explicit parsed command arguments.
    :returns: Zero after complete guarded output.
    :raises ApplicationError: Invalid identity, registry, evidence or disclosure.
    """
    project_id = _uuid(arguments.project_id)
    run_id = _uuid(arguments.run_id)
    identity = _observe_storage(arguments)
    reader = JsonRegistryReader(identity, registry_id=arguments.registry_id)
    if reader.read().by_id(project_id) is None:
        raise GenerationInspectionError("historical project unavailable")

    def quiescent() -> bool:
        """Carry the explicit independent operator assertion to the read boundary."""
        return arguments.confirm_quiescent is True

    if arguments.generation_action == "list":
        candidates = list_generations(identity, project_id, run_id, quiescent=quiescent)
        result = {"schema_version": 1, "project_id": project_id, "run_id": run_id,
                  "integrity": "not_verified", "candidate_generation_ids": list(candidates)}
    else:
        verified = arguments.generation_action == "verify"
        manifest, digest, canonical = inspect_generation(
            identity, project_id, run_id, arguments.generation_id, quiescent=quiescent,
            expected_sha256=arguments.expected_manifest_sha256 if verified else None)
        result = {"schema_version": 1, "generation": _view(manifest, digest, canonical, verified)}
    if reader.read().by_id(project_id) is None:
        raise GenerationInspectionError("historical project unavailable")
    guard_nonsecret_json(result)
    if arguments.format == "json":
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        fields = result.get("generation", result)
        print("\n".join(f"{key}: {json.dumps(value, ensure_ascii=True)}"
                        for key, value in fields.items()))
    return 0
