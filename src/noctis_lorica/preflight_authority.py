"""Load independent operator authorization metadata for preflight only.

The selected protected file is not deployment configuration. Trusted
operators approve its contents and protect its ancestors and publication.
No secret is read while validating the file, and no operational grant is
manufactured. ADR-089 governs the exact read-only probe boundary.
"""

import re
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

from noctis_lorica.adapters.defectdojo_client import _literal_path
from noctis_lorica.adapters.defectdojo_configuration import validate_defectdojo_settings
from noctis_lorica.adapters.gitea_client import validate_gitea_settings
from noctis_lorica.adapters.github_client import validate_github_settings
from noctis_lorica.adapters.preflight_connectivity import ProbeTarget
from noctis_lorica.credentials import _identifier
from noctis_lorica.deployment_loader import _decode, _read_file
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError, ConfigurationError
from noctis_lorica.preflight import ProbeScope

_IMPLEMENTATIONS = {"github": "forge", "gitea": "forge",
                    "defectdojo": "consumer", "megalinter": "scanner"}
_SCOPE_FIELDS = {"phase", "deployment_id", "instance_id", "plugin_id", "kind",
                 "credential_id", "forge_instance_id", "account_id"}
_TARGET_FIELDS = _SCOPE_FIELDS | {"url", "expected_login", "expected_native_id", "environment_name"}


def _https_target(value: object) -> bool:
    """Check metadata shape for a literal HTTPS URL without ambient authority.

    The actual adapter independently validates its endpoint and constructs
    the exact target for comparison. No URL from this file is contacted directly.

    :param value: Candidate exact GET URL.
    :returns: Whether the URL has the permitted nonsecret lexical shape.
    """
    if (type(value) is not str or not 1 <= len(value) <= 8192
            or not value.startswith("https://")
            or any(not 33 <= ord(char) <= 126 or char in "%\\?#" for char in value)):
        return False
    try:
        parsed = urlsplit(value)
        return bool(parsed.hostname and parsed.path and parsed.port != 0
                    and parsed.username is None and parsed.password is None)
    except ValueError:
        return False


def _target(row: object) -> tuple[ProbeTarget, str]:
    """Decode a closed exact-scope authorization record and variable name.

    :param row: Operator-owned decoded metadata, never a secret value.
    :returns: Immutable target and explicit reserved environment name.
    :raises ConfigurationError: Invalid scope or metadata.
    """
    if type(row) is not dict or set(row) != _TARGET_FIELDS:
        raise ConfigurationError("invalid probe authorization record")
    if not all(_identifier(row[key]) for key in
               ("deployment_id", "instance_id", "plugin_id", "credential_id")):
        raise ConfigurationError("invalid probe authorization identity")
    if not _https_target(row["url"]):
        raise ConfigurationError("invalid probe authorization endpoint")
    name = row["environment_name"]
    if (type(name) is not str or len(name) > 255
            or not re.fullmatch(r"NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*", name)):
        raise ConfigurationError("invalid probe credential binding")
    if row["kind"] == "forge" and row["phase"] in ("discovery", "scan"):
        if not all(_identifier(row[key]) for key in ("forge_instance_id", "account_id")):
            raise ConfigurationError("invalid forge probe scope")
        if (type(row["expected_login"]) is not str
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}|_[A-Za-z0-9._-]{0,99}",
                                    row["expected_login"])
                or type(row["expected_native_id"]) is not str
                or not re.fullmatch(r"[1-9][0-9]{0,127}", row["expected_native_id"])):
            raise ConfigurationError("invalid forge probe identity")
    elif row["kind"] == "consumer" and row["phase"] == "consume":
        if any(row[key] is not None for key in
               ("forge_instance_id", "account_id", "expected_login", "expected_native_id")):
            raise ConfigurationError("invalid consumer probe scope")
    else:
        raise ConfigurationError("invalid preflight probe phase or kind")
    scope = ProbeScope(**{key: row[key] for key in _SCOPE_FIELDS})
    return ProbeTarget(scope, row["url"], row["expected_login"], row["expected_native_id"]), name


class PreflightAuthority:
    """Keep independent schema selection and exact probe credential bindings.

    The explicitly supplied environment remains live and is not enumerated.
    Authorization compares the entire candidate target, including endpoint,
    deployment, phase and configured reference. Resolution repeats that exact
    comparison and reads only the selected variable. This is an operator
    policy boundary, not evidence of remote permissions or process isolation.
    """

    def __init__(self, value: object, *, environment: Mapping[str, str]) -> None:
        """Validate a closed policy without retrieving any credentials.

        :param value: Strict decoded nonsecret operator policy.
        :param environment: Explicit live parent environment mapping.
        :raises ConfigurationError: Invalid or ambiguous authority metadata.
        """
        if (type(value) is not dict
                or set(value) != {"schema_version", "implementations", "defectdojo_paths", "probes"}
                or type(value["schema_version"]) is not int or value["schema_version"] != 1):
            raise ConfigurationError("invalid preflight authority configuration")
        try:
            guard_nonsecret_json(value)
        except ApplicationError:
            raise ConfigurationError("invalid preflight authority metadata") from None
        implementations = value["implementations"]
        paths = value["defectdojo_paths"]
        probes = value["probes"]
        if (type(implementations) is not dict
                or any(not _identifier(key) or type(item) is not str or item not in _IMPLEMENTATIONS
                       for key, item in implementations.items())
                or type(paths) is not dict
                or any(not _identifier(key) or not _literal_path(item) for key, item in paths.items())
                or type(probes) is not list or len(probes) > 1000):
            raise ConfigurationError("invalid preflight authority selections")
        bindings = {}
        scopes = set()
        owners = {}
        references = {}
        for row in probes:
            target, name = _target(row)
            scope = target.scope
            implementation = implementations.get(scope.plugin_id)
            if (_IMPLEMENTATIONS.get(implementation) != scope.kind or scope in scopes
                    or (scope.kind == "consumer" and scope.instance_id not in paths)):
                raise ConfigurationError("duplicate or inconsistent probe authority")
            owner = (scope.deployment_id, scope.instance_id, scope.plugin_id,
                     scope.forge_instance_id, scope.account_id, scope.credential_id)
            reference = (scope.deployment_id, scope.credential_id)
            if ((name in owners and owners[name] != owner)
                    or (reference in references and references[reference] != (owner, name))):
                raise ConfigurationError("ambiguous preflight credential binding")
            owners[name] = owner
            references[reference] = (owner, name)
            scopes.add(scope)
            bindings[target] = name
        self._implementations = dict(implementations)
        self._paths = dict(paths)
        self._bindings = bindings
        self._environment = environment

    @classmethod
    def load(cls, location: str | Path, *, environment: Mapping[str, str]) -> "PreflightAuthority":
        """Read one explicitly selected protected bounded policy file.

        :param location: Trusted independent operator authority file.
        :param environment: Explicit live environment, not copied.
        :returns: Validated policy without any secret lookup.
        :raises ConfigurationError: Unreadable or invalid policy.
        """
        _, document = _read_file(location, protected=True)
        return cls(_decode(document), environment=environment)

    @property
    def implementations(self) -> dict[str, str]:
        """Return a copy of the explicit trusted implementation mapping."""
        return dict(self._implementations)

    @property
    def defectdojo_paths(self) -> dict[str, str]:
        """Return a copy of the explicit read-only consumer path mapping."""
        return dict(self._paths)

    def authorize(self, target: ProbeTarget) -> bool:
        """Compare the exact requested target to the independent policy.

        :param target: Adapter-derived exact current read-only GET target.
        :returns: Whether the complete scope and target match.
        """
        return type(target) is ProbeTarget and target in self._bindings

    def resolve(self, target: ProbeTarget) -> str | None:
        """Recheck exact authority and retrieve only the selected variable.

        :param target: Current exact target, never a fabricated operation grant.
        :returns: Current selected value, or None if denied or unavailable.
        """
        if not self.authorize(target):
            return None
        try:
            value = self._environment[self._bindings[target]]
        except Exception:
            return None
        return value if type(value) is str else None

    def validate_settings(self, plugin_id: str, kind: str, settings: dict) -> None:
        """Apply only explicitly mapped reference schemas without remote I/O.

        Unmapped implementations may declare empty settings only. The
        preliminary MegaLinter preflight schema checks only the declared
        image/tag token shape and central path, not runtime compatibility.

        :param plugin_id: Configured installed implementation ID.
        :param kind: Configured plugin kind.
        :param settings: Decoded integration configuration.
        :raises ConfigurationError: Invalid or unrecognized settings.
        """
        implementation = self._implementations.get(plugin_id)
        if implementation is None and not settings:
            return
        if _IMPLEMENTATIONS.get(implementation) != kind:
            raise ConfigurationError("unrecognized preflight implementation")
        if implementation == "github":
            validate_github_settings(settings)
        elif implementation == "gitea":
            validate_gitea_settings(settings)
        elif implementation == "defectdojo":
            validate_defectdojo_settings(settings)
        elif implementation == "megalinter":
            if (set(settings) != {"image", "tag", "config_path"}
                    or any(type(settings[key]) is not str or len(settings[key]) > 1024
                           or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]*", settings[key])
                           for key in ("image", "tag"))
                    or type(settings["config_path"]) is not str
                    or not 1 <= len(settings["config_path"]) <= 4096
                    or not settings["config_path"].startswith("/")
                    or any(part in ("", ".", "..") for part in settings["config_path"][1:].split("/"))
                    or any(ord(char) < 32 or ord(char) == 127 or char == "\\" for char in settings["config_path"])):
                raise ConfigurationError("invalid scanner preflight settings")

    def scanner_path(self, instance: dict) -> str:
        """Select only the mapped reference scanner's validated config path.

        :param instance: Current effective scanner declaration.
        :returns: Explicit central YAML path.
        :raises ConfigurationError: No trusted scanner path selector.
        """
        if self._implementations.get(instance["plugin"]) != "megalinter":
            raise ConfigurationError("unrecognized scanner implementation")
        return instance["configuration"]["config_path"]
