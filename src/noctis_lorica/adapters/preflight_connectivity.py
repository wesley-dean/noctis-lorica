"""Compose reference read-only connectivity probes under ADR-088.

Only trusted composition chooses implementations and exact endpoints.
Authorization and credential resolution are dedicated to the selected
probe, not borrowed from a fabricated processing operation. Actual remote
permissions and DefectDojo compatibility remain independently unverified.
"""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import dataclass

from noctis_lorica.adapters.defectdojo_client import DefectDojoClient, DefectDojoClientError, _literal_path
from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.gitea_client import GiteaClient, validate_gitea_settings
from noctis_lorica.adapters.github_client import GitHubClient, validate_github_settings
from noctis_lorica.adapters.rest_transport import RestClientError
from noctis_lorica.credentials import ChildEnvironment
from noctis_lorica.errors import ConfigurationError
from noctis_lorica.preflight import ProbeFailure, ProbeScope


@dataclass(frozen=True, slots=True, repr=False)
class ProbeTarget:
    """Identify the exact GET target and configured scope for authorization.

    A target is not an authorization token. The caller must independently
    authorize the selected deployment, phase, instance, credential reference,
    origin, route and expected forge account identity, if present.
    """

    scope: ProbeScope
    url: str
    expected_login: str | None = None
    expected_native_id: str | None = None


def _failure(error: RestClientError | DefectDojoClientError) -> ProbeFailure:
    """Translate known client failure codes without exposing remote details.

    :param error: Adapter-local fixed-category exception.
    :returns: Redacted preflight category.
    """
    code = error.args[0] if error.args else None
    if type(code) is not str:
        return ProbeFailure("response")
    if code == "credential_unavailable":
        return ProbeFailure("credential")
    if code in ("unauthenticated", "identity_mismatch"):
        return ProbeFailure("authentication")
    if code == "forbidden":
        return ProbeFailure("permission")
    if code in ("timeout", "tls_failure", "transport_failure"):
        return ProbeFailure("transport")
    if code == "rate_limited":
        return ProbeFailure("rate_limit")
    return ProbeFailure("response")


class ReferenceConnectivity:
    """Select one reference client only after exact independent probe authority.

    The caller supplies a trusted plugin-ID mapping and exact DefectDojo
    GET paths; no endpoint or implementation is guessed. The resolver
    independently enforces the target/reference scope and returns a fresh
    value, never an ambient or fallback credential. Both collaborators are
    trusted control-plane code, not untrusted plugin callbacks.

    The existing transport bounds socket waits, not the complete probe.
    The caller must impose its own whole-attempt deadline and egress policy.
    """

    def __init__(
        self, *, implementations: Mapping[str, str], defectdojo_paths: Mapping[str, str],
        authorize: Callable[[ProbeTarget], bool], resolve: Callable[[ProbeTarget], str | None],
    ) -> None:
        """Retain explicit trusted selection and probe-specific collaborators.

        :param implementations: Installed plugin IDs mapped to github, gitea or defectdojo.
        :param defectdojo_paths: Configured consumer instance IDs mapped to authorized GET paths.
        :param authorize: Independent current authority check for the exact target.
        :param resolve: Scope-enforcing resolver for the current credential reference.
        """
        self._implementations = dict(implementations)
        self._paths = dict(defectdojo_paths)
        self._authorize = authorize
        self._resolve = resolve

    def _environment(self, target: ProbeTarget) -> ChildEnvironment:
        """Authorize before resolving exactly one current probe credential.

        :param target: Complete read-only probe target.
        :returns: Sensitive, probe-local transport mapping.
        :raises ProbeFailure: Authority denied or credential unavailable.
        """
        try:
            allowed = self._authorize(target) is True
        except Exception:
            allowed = False
        if not allowed:
            raise ProbeFailure("authorization")
        try:
            credential = self._resolve(target)
        except Exception:
            credential = None
        if type(credential) is not str or not credential:
            raise ProbeFailure("credential")
        return ChildEnvironment({"NOCTIS_CREDENTIAL": credential})

    def __call__(self, scope: ProbeScope, configuration: dict) -> bool:
        """Perform one authorized reference GET using the selected credential.

        Forge probes check the configured login and native account ID through
        GET user. DefectDojo uses only an explicitly selected GET path and
        checks the transport's guarded 200 JSON object response. That does not
        establish identity, permission to mutate, or installed compatibility.

        :param scope: Selected effective deployment probe scope.
        :param configuration: Current trusted integration settings.
        :returns: True after the selected read-only request succeeds.
        :raises ProbeFailure: Fixed configuration, authority or observed failure.
        """
        settings = deepcopy(configuration)
        implementation = self._implementations.get(scope.plugin_id)
        if (scope.kind == "forge" and scope.phase in ("discovery", "scan")
                and implementation in ("github", "gitea")):
            validator, client = ((validate_github_settings, GitHubClient) if implementation == "github"
                                 else (validate_gitea_settings, GiteaClient))
            try:
                validator(settings)
                identity = settings["account_identities"][scope.account_id]
            except (RestClientError, KeyError, TypeError):
                raise ProbeFailure("configuration") from None
            target = ProbeTarget(scope, settings["api_url"] + "/user",
                                 identity["login"], identity["native_id"])
            environment = self._environment(target)
            try:
                client(settings, scope.account_id, environment).authenticate()
            except RestClientError as error:
                raise _failure(error) from None
            return True
        if scope.kind == "consumer" and scope.phase == "consume" and implementation == "defectdojo":
            path = self._paths.get(scope.instance_id)
            if not _literal_path(path):
                raise ProbeFailure("configuration")
            try:
                parsed = parse_defectdojo_settings(settings)
            except ConfigurationError:
                raise ProbeFailure("configuration") from None
            target = ProbeTarget(scope, parsed["server_url"] + parsed["api_path"] + path)
            environment = self._environment(target)
            try:
                DefectDojoClient(settings, environment, allowed_endpoints=(("GET", path),)).get(path)
            except DefectDojoClientError as error:
                raise _failure(error) from None
            return True
        raise ProbeFailure("configuration")
