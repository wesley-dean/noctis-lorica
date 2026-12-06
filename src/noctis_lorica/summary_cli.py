"""Expose independently selected historical run summaries without processing.

The independently authenticated operator selects protected expected-work
evidence and maintains shared integrity and writer/retention quiescence.
These administrative observations are not measured fencing or execution grants.
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from noctis_lorica.checkpoint import CheckpointKey
from noctis_lorica.consumer_evidence import _interval, _now
from noctis_lorica.deployment_loader import _decode, _read_file
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.observation_protocol import _digest, _text
from noctis_lorica.phase_cli import _validator
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.registry_cli import _observe_storage
from noctis_lorica.resume_evidence import MAX_REFERENCES
from noctis_lorica.run_header import _hash
from noctis_lorica.run_summary import RunSummaryError, SummaryExpectation, inspect_run_summary
from noctis_lorica.storage_preflight import _root_path


def add_summary_command(commands: argparse._SubParsersAction) -> None:
    """Register read-only summary inspection without accessing resources.

    :param commands: Root CLI command collection.
    """
    parser = commands.add_parser("summary", help="inspect exact historical run execution evidence",
                                 allow_abbrev=False)
    for name, metavar in (("storage-root", "PATH"), ("deployment-id", "ID"), ("storage-id", "UUID"),
                          ("run-id", "UUID"), ("header-sha256", "SHA256"), ("selection", "PATH"),
                          ("selection-sha256", "SHA256")):
        parser.add_argument("--" + name, required=True, metavar=metavar)
    parser.add_argument("--confirm-quiescent", action="store_true", required=True,
                        help="assert independently established integrity and writer/retention protection")
    parser.add_argument("--implementation", action="append", default=[], metavar="PLUGIN=SCHEMA")
    parser.add_argument("--project-id", metavar="UUID", help="filter displayed operations only")
    parser.add_argument("--analyzer-id", metavar="ID", help="filter displayed analyzer operations only")
    parser.add_argument("--format", choices=("text", "json"), default="text")


def _object(value, fields):
    """Require exactly the declared protected selection fields."""
    if type(value) is not dict or set(value) != set(fields):
        raise ConfigurationError("invalid summary selection fields")
    return value


class _Selection:
    """Retain an independently pinned bounded administrative read selection.

    The operator independently authenticates the issuer, protects the file
    and establishes the complete expected plan and current external controls.
    All callbacks only read local protected metadata; they do not acquire
    additional application locks or contact a provider.
    """

    def __init__(self, arguments, root: Path):
        """Validate the explicit selection before observing run state."""
        self.path = _root_path(arguments.selection)
        if self.path.is_relative_to(root):
            raise ConfigurationError("summary selection overlaps runtime storage")
        _digest(arguments.selection_sha256)
        self.digest = arguments.selection_sha256
        self.scope = {"deployment_id": arguments.deployment_id, "storage_id": arguments.storage_id,
                      "run_id": arguments.run_id, "header_sha256": arguments.header_sha256}
        self.assertion = arguments.confirm_quiescent is True
        self.document = self._read()
        value = self.document
        _object(value, {"schema_version", "scope", "issued_at", "expires_at", "historical_headers",
                        "inventory", "expected_coverage", "expected"})
        if (type(value["schema_version"]) is not int or value["schema_version"] != 1
                or value["scope"] != self.scope or type(value["expected_coverage"]) is not bool
                or not self.assertion):
            raise ConfigurationError("invalid summary selection scope")
        self.headers = value["historical_headers"]
        if (type(self.headers) is not dict or len(self.headers) >= MAX_REFERENCES
                or self.scope["run_id"] in self.headers):
            raise ConfigurationError("invalid historical header selections")
        for run, digest in self.headers.items():
            _uuid(run)
            _digest(digest)
        self.inventory = value["inventory"]
        self.inventory_attempt = None
        if self.inventory is not None:
            _object(self.inventory, {"run_id", "attempt_id", "sha256"})
            _uuid(self.inventory["run_id"])
            _uuid(self.inventory["attempt_id"])
            _digest(self.inventory["sha256"])
            if self.inventory["run_id"] != self.scope["run_id"]:
                if self.inventory["run_id"] not in self.headers:
                    raise ConfigurationError("original inventory header not selected")
                self.inventory_attempt = self.inventory["attempt_id"]
        if type(value["expected"]) is not list or len(value["expected"]) > MAX_REFERENCES:
            raise ConfigurationError("invalid expected summary selection")
        self.expected = tuple(self._expectation(row) for row in value["expected"])
        if len({item.key for item in self.expected}) != len(self.expected):
            raise ConfigurationError("duplicate expected summary selection")

    def _expectation(self, row):
        """Parse exact independent checkpoint obligation and fixed exclusion."""
        _object(row, {"key", "required", "exclusion"})
        key = CheckpointKey(**row["key"])
        if (asdict(key) != row["key"] or key.deployment_id != self.scope["deployment_id"]
                or key.run_id != self.scope["run_id"]):
            raise ConfigurationError("expected checkpoint selection differs")
        return SummaryExpectation(key, row["required"], row["exclusion"])

    def _read(self):
        """Reread the exact independently selected protected bytes and validity."""
        resolved, raw = _read_file(self.path, protected=True)
        if resolved != self.path or _hash(raw) != self.digest:
            raise ConfigurationError("summary selection bytes differ")
        value = _decode(raw)
        guard_nonsecret_json(value)
        _interval(value["issued_at"], value["expires_at"], _now())
        return value

    def current(self):
        """Require continuing administrative protection and unchanged selection."""
        try:
            return self.assertion and self._read() == self.document
        except Exception:
            return False

    def authorize_run(self, header):
        """Authorize only explicitly selected original header scope for inspection."""
        digest = (self.scope["header_sha256"] if header.run_id == self.scope["run_id"]
                  else self.headers.get(header.run_id))
        return (self.current() and digest == header.sha256
                and header.deployment_id == self.scope["deployment_id"]
                and header.storage_id == self.scope["storage_id"])

    def authorize_inventory(self, header, attempt):
        """Allow exact retained inventory observations in selected original headers."""
        try:
            _uuid(attempt)
            return self.authorize_run(header)
        except Exception:
            return False

    def authorize_generation(self, header, generation):
        """Allow retained original generation observations, not delivery or replay."""
        return (self.authorize_run(header) and generation.run_id == header.run_id
                and generation.deployment_id == header.deployment_id)

    def verify_plan(self, evidence, expected):
        """Corroborate the protected independently asserted expected-work selection.

        The issuer, not this comparison, establishes complete historical
        obligations. A selected inventory mismatch is an inspection failure;
        no matching observed checkpoint set can substitute for that selection.
        """
        if not self.authorize_run(evidence.header) or expected != self.expected:
            raise RunSummaryError("summary selection changed")
        inventory = evidence.inventory
        actual = None if inventory is None else {"run_id": inventory.run_id,
                   "attempt_id": inventory.attempt_id, "sha256": inventory.sha256}
        if actual != self.inventory:
            raise RunSummaryError("selected original inventory differs")
        return self.document["expected_coverage"] is True


_GUIDANCE = {
    "verify_expected_scope": "Corroborate complete original expected work before considering recovery.",
    "expected_exclusion": "No processing is requested for this independently established exclusion.",
    "verify_missing_state": "Investigate missing durable state; do not infer no effect or initialize it.",
    "confirmed_no_repeat": "Retain the confirmed evidence; do not repeat this operation.",
    "reconciliation_required": "Obtain independent former-writer and original-effect evidence before explicit reconciliation.",
    "review_unexpected_skip": "Review original required work and the recorded exclusion.",
    "explicit_admission_required": "Obtain separate current exact operation authority before execution.",
    "explicit_known_no_effect_review": "Review exact no-effect evidence and independently authorize any retry.",
    "review_failure_evidence": "Inspect retained failure and publication evidence before selecting recovery.",
}
_HELP = {"discovery": "noctis discover --help", "scan": "noctis scan --help",
         "consume": "noctis consume --help"}


def _view(summary, *, project, analyzer):
    """Apply presentation-only exact filters after full original verification.

    Preserve whole-run counts and status even when no operation matches.
    Historical failure followed by success is visible without inventing
    an original invocation result or claiming that recovery is authorized.
    """
    result = summary.document()
    operations = result["operations"]
    recovered = 0
    selected = []
    for row in operations:
        history = row["history"]
        terminal = next((event["state"] for event in history
                         if event["state"] in ("success", "failed", "indeterminate", "skipped")), None)
        recovery = row["state"] == "success" and any(
            event["state"] in ("failed", "indeterminate") for event in history[:-1])
        recovered += int(recovery)
        key = row["key"]
        if project is not None and key["project_id"] != project:
            continue
        if analyzer is not None and key["analyzer_id"] != analyzer:
            if key["phase"] != "scan" or not any(
                    item["analyzer_id"] == analyzer for event in history
                    for item in (event.get("scan") or {}).get("analyzers", [])):
                continue
        selected.append(dict(row, first_observed_terminal_state=terminal,
                             recovered_success_observed=recovery,
                             next_review=_GUIDANCE[row["retry_context"]],
                             phase_help=_HELP[key["phase"]]))
    return {"schema_version": 1, "inspection": "completed",
            "filter": {"project_applied": project is not None, "analyzer_applied": analyzer is not None},
            "original_invocation_status": None, "recovered_operations": recovered,
            "total_operations": len(operations), "displayed_operations": len(selected),
            "summary": dict(result, operations=selected)}


def _render(document, output_format):
    """Render complete guarded metadata with ASCII escaping and no shell commands."""
    guard_nonsecret_json(document)
    if output_format == "json":
        return json.dumps(document, ensure_ascii=True, indent=2)
    summary = document["summary"]
    lines = [f"{key}: {json.dumps(value, ensure_ascii=True)}"
             for key, value in document.items() if key != "summary"]
    lines.extend(f"{key}: {json.dumps(value, ensure_ascii=True)}"
                 for key, value in summary.items() if key != "operations")
    lines.extend("operation: " + json.dumps(row, ensure_ascii=True) for row in summary["operations"])
    return "\n".join(lines)


def inspect_summary(arguments: argparse.Namespace) -> int:
    """Inspect one exact original run without executing or recovering a phase.

    :param arguments: Explicit original scope, independent selection and presentation options.
    :returns: Zero for successful inspection, even if the historical work failed.
    :raises ConfigurationError: Invalid independently selected administrative inputs.
    :raises RunSummaryError: Unknown, inconsistent or unavailable original evidence.
    """
    try:
        _identifier(arguments.deployment_id)
        for value in (arguments.storage_id, arguments.run_id):
            _uuid(value)
        _digest(arguments.header_sha256)
        if arguments.project_id is not None:
            _uuid(arguments.project_id)
        if arguments.analyzer_id is not None:
            _text(arguments.analyzer_id)
        root = _root_path(arguments.storage_root)
        selection = _Selection(arguments, root)
        validate = _validator(arguments.implementation)
    except Exception:
        raise ConfigurationError("invalid independent summary selection") from None
    identity = _observe_storage(arguments)
    result = inspect_run_summary(
        identity, arguments.run_id, header_sha256=arguments.header_sha256,
        expected=selection.expected, verify_plan=selection.verify_plan,
        historical_headers=selection.headers, inventory_attempt_id=selection.inventory_attempt,
        authorize_run=selection.authorize_run, authorize_inventory=selection.authorize_inventory,
        authorize_generation=selection.authorize_generation, integrity_verified=selection.current,
        quiescent=selection.current, validate_plugin_settings=validate)
    document = _view(result, project=arguments.project_id, analyzer=arguments.analyzer_id)
    output = _render(document, arguments.format)
    if len(output.encode("ascii")) > 64 * 1024 * 1024:
        raise RunSummaryError("summary presentation limit exceeded")
    if not selection.current():
        raise RunSummaryError("summary selection withdrawn")
    print(output)
    return 0
