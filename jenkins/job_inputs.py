"""Validate protected Jenkins metadata and exact original-phase input projections.

ADR-102, ADR-103, ADR-166 and ADR-167 govern this external orchestration
helper. Load it from reviewed tooling using the matching installed Noctis
package, not from a scanned repository. No Jenkins API, process launch,
credential resolution, storage initialization or evidence issuance occurs.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from noctis_lorica.deployment_loader import _decode, _read_file
from noctis_lorica.deployment_schema import _identifier, _path, _text
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.project_registry import _uuid

_PHASES = ("discovery", "scan", "consume")
_JOBS = ("parent", *_PHASES)
_FIELDS = (
    "schema_version", "enabled", "deployment_id", "deployment_config_path",
    "expected_storage_id", "expected_registry_id", "schedule", "jobs",
    "runner_labels", "credential_bindings",
)
_COMMON = (
    "phase", "mode", "deployment_id", "storage_id", "registry_id", "run_id",
    "header_sha256", "authority_path", "authority_sha256", "evidence_directory",
    "implementations",
)
_PHASE_FIELDS = {
    "discovery": (),
    "scan": ("supervision_directory",),
    "consume": ("consumer_id", "plan_path", "plan_sha256", "project_id"),
}
_SCHEMAS = ("github", "gitea", "megalinter", "defectdojo")


class JenkinsInputError(ConfigurationError):
    """Report invalid or unavailable orchestration inputs without reflecting values."""


@dataclass(frozen=True, repr=False)
class PhaseJob:
    """Hold validated placement metadata and an immutable CLI argument vector.

    The vector excludes the executable, environment and credential delivery
    capability. It is not an authorization grant or an executable shell script.
    A trusted caller must independently select the installation and verify
    actual current admission, scheduler placement and protection before use.
    """

    job_name: str
    runner_label: str
    arguments: tuple[str, ...]


def _deny() -> None:
    """Reject the current input with a fixed nonsecret diagnostic."""
    raise JenkinsInputError("invalid or unavailable Jenkins job input")


def _closed(value: object, fields: tuple[str, ...]) -> dict:
    """Require an exact object shape without accepting unknown metadata.

    :param value: Decoded or trusted in-memory projection.
    :param fields: Complete set of required member names.
    :returns: Validated object; the caller does not modify it.
    """
    if type(value) is not dict or set(value) != set(fields):
        _deny()
    return value


def _operator_text(value: object, limit: int = 1024) -> str:
    """Reject blank, unsafe text and documented illustrative placeholders.

    Placeholder detection is deliberately limited to reserved token forms,
    not a determination that an arbitrary real-world setting is meaningful.
    Independent operator review remains necessary.

    :param value: Nonsecret operator-selected metadata.
    :param limit: Maximum number of characters.
    :returns: Exact unmodified text.
    """
    text = _text(value, limit)
    tokens = re.split(r"[/\\\s,()&|!<>=]+", text.casefold())
    if any(token in ("example", "placeholder", "changeme", "replace-me", "todo", "tbd")
           or token.startswith(("example-", "placeholder-", "replace-me-"))
           for token in tokens):
        _deny()
    if "<" in text or ">" in text:
        _deny()
    return text


def _operator_path(value: object) -> str:
    """Require a canonical lexical POSIX selection without resolving resources.

    :param value: Independently selected path string.
    :returns: Original absolute non-root path.
    """
    return _path(_operator_text(value, 4096))


def _operator_id(value: object) -> str:
    """Validate an explicit configured identifier and reject placeholders.

    :param value: Operator-selected identifier.
    :returns: Exact configured identifier.
    """
    return _identifier(_operator_text(value, 128))


def _digest(value: object) -> str:
    """Validate an independently retained lowercase raw SHA-256 pin.

    :param value: Digest string, not candidate bytes.
    :returns: Original digest; no claim of content verification.
    """
    if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None or value == "0" * 64:
        _deny()
    return value


def _job_name(value: object) -> str:
    """Validate an explicit full Jenkins job name without interpreting labels.

    :param value: Protected job-name declaration.
    :returns: Exact name; Jenkins existence is separately verified.
    """
    name = _operator_text(value)
    if "\\" in name or any(part in ("", ".", "..") or part != part.strip()
                            for part in name.split("/")):
        _deny()
    return name


def _schedule(value: object) -> None:
    """Check a single explicit cron expression and a locally known timezone.

    Accept the lexical five-field Jenkins numeric/H form or its daily
    aliases. Reject embedded timezone directives and multiline schedules.
    Local zoneinfo availability does not establish the installed Jenkins
    timezone database, actual cadence, DST behavior or trigger validity.

    :param value: Protected schedule object.
    """
    schedule = _closed(value, ("cron", "timezone"))
    cron = _operator_text(schedule["cron"], 1024)
    if cron not in ("@daily", "@midnight"):
        fields = cron.split()
        if len(fields) != 5 or any(re.fullmatch(r"[0-9H*(),/-]+", field) is None for field in fields):
            _deny()
    timezone = _operator_text(schedule["timezone"], 255)
    if (re.fullmatch(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*", timezone) is None
            or any(part in (".", "..", "localtime", "posix", "right")
                   for part in timezone.split("/"))):
        _deny()
    ZoneInfo(timezone)


def _bindings(value: object) -> None:
    """Reject malformed or ambiguous credential routing without reading secrets.

    :param value: Exact reference-to-Jenkins-ID and environment-name records.
    """
    if type(value) is not list or len(value) > 1000:
        _deny()
    references, external_ids, names = set(), set(), set()
    for row in value:
        row = _closed(row, ("credential_id", "jenkins_credential_id", "environment_name"))
        reference = _operator_id(row["credential_id"])
        external = _operator_text(row["jenkins_credential_id"], 255)
        name = _operator_text(row["environment_name"], 255)
        if (re.fullmatch(r"[!-~](?:[ -~]*[!-~])?", external) is None
                or re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", name) is None
                or reference in references or external in external_ids or name in names):
            _deny()
        references.add(reference)
        external_ids.add(external)
        names.add(name)


def load_configuration(location: str) -> dict:
    """Load one enabled protected ADR-102 configuration without side effects.

    Use the existing bounded strict JSON and protected regular-file reader.
    Require the selected path to match the resolved file path; the caller
    independently protects ancestry, stable publication and file selection.
    Referenced deployment and authority paths are checked lexically only.
    No scheduler, provider, installation or storage qualification occurs.

    :param location: Independently selected canonical absolute file path.
    :returns: Fresh validated JSON mapping containing routing metadata only.
    :raises JenkinsInputError: Disabled, malformed or unavailable input.
    """
    try:
        location = _operator_path(location)
        source, raw = _read_file(location, protected=True)
        if source != Path(location):
            _deny()
        config = _closed(_decode(raw), _FIELDS)
        guard_nonsecret_json(config)
        if type(config["schema_version"]) is not int or config["schema_version"] != 1:
            _deny()
        if config["enabled"] is not True:
            _deny()
        _operator_id(config["deployment_id"])
        _operator_path(config["deployment_config_path"])
        _uuid(config["expected_storage_id"])
        _uuid(config["expected_registry_id"])
        _schedule(config["schedule"])
        jobs = _closed(config["jobs"], _JOBS)
        if len({_job_name(jobs[phase]) for phase in _JOBS}) != len(_JOBS):
            _deny()
        labels = _closed(config["runner_labels"], _PHASES)
        for phase in _PHASES:
            _operator_text(labels[phase])
        _bindings(config["credential_bindings"])
        return config
    except (ApplicationError, ValueError, TypeError, OSError, ZoneInfoNotFoundError):
        raise JenkinsInputError("invalid or unavailable Jenkins configuration") from None


def _implementation_arguments(value: object) -> tuple[str, ...]:
    """Translate explicit unique known schema selections into argument pairs.

    :param value: Ordered list of PLUGIN=SCHEMA strings.
    :returns: Immutable sequence of CLI arguments, without shell quoting.
    """
    if type(value) is not list or len(value) > 1000:
        _deny()
    seen = set()
    arguments = []
    for entry in value:
        plugin, separator, schema = _operator_text(entry, 256).partition("=")
        _operator_id(plugin)
        if not separator or schema not in _SCHEMAS or plugin in seen:
            _deny()
        seen.add(plugin)
        arguments.extend(("--implementation", entry))
    return tuple(arguments)


def select_phase_job(location: str, phase: str, run_id: str, selection: dict) -> PhaseJob:
    """Validate the actual original-phase selectors against protected configuration.

    The phase is fixed by trusted job composition. The explicit RUN_ID
    is only a correlation value; selection must independently originate
    from the authenticated ADR-166 handoff or manual operator authority.
    This helper checks exact input consistency, not the handoff signature,
    authority bytes, current admission, storage or actual installation.
    It does not accept executable names, shell text, runtime overrides,
    arbitrary extra options, or job/runner selection from build parameters.
    The future job must use a reviewed fixed executable and the existing
    runtime authorization and supervision checks.

    :param location: Protected ADR-102 configuration path.
    :param phase: Trusted configured child phase, not a CLI command string.
    :param run_id: Explicit dispatch RUN_ID to match, never generated here.
    :param selection: Independently selected original-phase input projection.
    :returns: Placement metadata and exact immutable nonsecret CLI arguments.
    :raises JenkinsInputError: Invalid configuration or inconsistent selection.
    """
    config = load_configuration(location)
    try:
        if phase not in _PHASES:
            _deny()
        _uuid(run_id)
        row = _closed(selection, _COMMON + _PHASE_FIELDS[phase])
        guard_nonsecret_json(row)
        if (row["phase"] != phase or row["run_id"] != run_id
                or row["deployment_id"] != config["deployment_id"]
                or row["storage_id"] != config["expected_storage_id"]
                or row["registry_id"] != config["expected_registry_id"]):
            _deny()
        command = "discover" if phase == "discovery" else phase
        arguments = [
            command, "--config", config["deployment_config_path"],
            "--deployment-id", config["deployment_id"],
            "--storage-id", config["expected_storage_id"],
            "--registry-id", config["expected_registry_id"],
            "--run-id", run_id,
        ]
        if phase == "discovery" and row["mode"] == "new":
            if row["header_sha256"] is not None or UUID(run_id).version != 4:
                _deny()
            arguments.append("--new-run")
        else:
            expected_mode = "pending" if phase == "discovery" else "original"
            if row["mode"] != expected_mode:
                _deny()
            arguments.extend(("--header-sha256", _digest(row["header_sha256"])))
        arguments.extend((
            "--authority", _operator_path(row["authority_path"]),
            "--authority-sha256", _digest(row["authority_sha256"]),
            "--evidence-directory", _operator_path(row["evidence_directory"]),
        ))
        if phase == "scan":
            arguments.extend(("--supervision-directory", _operator_path(row["supervision_directory"])))
        elif phase == "consume":
            arguments.extend((
                "--consumer", _operator_id(row["consumer_id"]),
                "--plan", _operator_path(row["plan_path"]),
                "--plan-sha256", _digest(row["plan_sha256"]),
            ))
            if row["project_id"] is not None:
                _uuid(row["project_id"])
                arguments.extend(("--project", row["project_id"]))
        arguments.extend(_implementation_arguments(row["implementations"]))
        arguments.extend(("--format", "json"))
        return PhaseJob(config["jobs"][phase], config["runner_labels"][phase], tuple(arguments))
    except (ApplicationError, ValueError, TypeError, KeyError):
        raise JenkinsInputError("invalid or unavailable Jenkins phase selection") from None
