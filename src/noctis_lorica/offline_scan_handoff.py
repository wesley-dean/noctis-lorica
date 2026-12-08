"""Corroborate an exact prepared-profile executable handoff under ADR-173.

The trusted application selects the phase authority, issuer and supervisor
directories, scope and actual started checkpoint attempt. The executable
reads the same independent records and requires claim-specific current
observations that bind the complete actual request and created container.
Neither the application nor the executable produces affirmative records.
No scanner process, network access, credentials or durable mutation occurs
in this module. Actual launch integration is a separate caller obligation.
"""

import json
import re
from dataclasses import asdict
from datetime import timedelta

from noctis_lorica.consumer_evidence import _interval, _now, _time
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.intelligence_selection import check_intelligence_scope, parse_intelligence_selection
from noctis_lorica.observation_protocol import _digest, parse_observation_request
from noctis_lorica.phase_authority import PhaseScope, read_phase_authority
from noctis_lorica.project_registry import _identifier, _uuid
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.scan_manifest import GenerationIdentity
from noctis_lorica.scan_supervision import ProtectedScanSupervisor
from noctis_lorica.scanner_execution_identity import parse_execution_identity
from noctis_lorica.storage_preflight import _root_path

_FIELDS = {"schema_version", "scope", "authority_path", "authority_sha256",
           "evidence_directory", "supervision_directory", "attempt_id"}
_CLAIMS = {"offline_prepare", "offline_launch", "offline_quiescent"}


class OfflineHandoffError(ApplicationError):
    """Indicate an unavailable or inconsistent independent executable handoff."""


def _reject():
    """Raise a fixed diagnostic without reflecting protected metadata."""
    raise OfflineHandoffError("independent offline scanner handoff rejected")


def _path(value):
    """Require an exact absolute literal selection without resolving aliases."""
    if type(value) is not str:
        _reject()
    return _root_path(value)


def _overlap(left, right):
    """Reject lexical containment; external protection establishes actual aliases."""
    return left.is_relative_to(right) or right.is_relative_to(left)


class OfflineScanHandoff:
    """Retain the exact request and independently selected read-only control inputs.

    This child boundary independently rereads all five protected issuer
    records and current authority. It is not a replacement for parent
    verification of the actual durable running checkpoint or header.
    The independent supervisor must corroborate that exact intent and
    actual protection on each query, including the real container's
    effective identity/mount controls and eventual former-writer absence.
    """

    def __init__(self, document: bytes, *, clock=_now):
        """Select the complete bounded request and corroborate phase authority.

        :param document: Exact common protocol request bytes, including handoff.
        :param clock: Trusted UTC clock collaborator; production uses local UTC.
        :raises OfflineHandoffError: Missing, invalid or inconsistent selection.
        """
        try:
            request = parse_observation_request(document)
            config, params = request["configuration"], request["parameters"]
            guard_nonsecret_json(request)
            handoff = config["offline_handoff"]
            if (request["operation"] != "scan" or type(handoff) is not dict
                    or set(handoff) != _FIELDS or type(handoff["schema_version"]) is not int
                    or handoff["schema_version"] != 1 or not callable(clock)):
                _reject()
            scope = PhaseScope(**handoff["scope"])
            if scope.phase != "scan":
                _reject()
            _uuid(handoff["attempt_id"])
            _digest(handoff["authority_sha256"])
            generation = GenerationIdentity(scope.deployment_id, scope.run_id,
                params["project_id"], request["instance_id"], params["generation_id"])
            if handoff["attempt_id"] in (scope.run_id, generation.project_id, generation.generation_id):
                _reject()
            path = _path(handoff["authority_path"])
            evidence = _path(handoff["evidence_directory"])
            supervision = _path(handoff["supervision_directory"])
            runtime = config["runtime"]
            protected_paths = (path, evidence, supervision)
            if any(_overlap(left, right) for index, left in enumerate(protected_paths)
                   for right in protected_paths[index + 1:]):
                _reject()
            excluded = tuple(_path(item) for item in (
                config["storage_root"], config["workspace_root"],
                config["policy"]["config_path"], *runtime.values(), *config["excluded_roots"]))
            if any(_overlap(selected, root) for selected in protected_paths for root in excluded):
                _reject()
            pins = parse_intelligence_selection(config["policy"]["prepared_intelligence"])
            check_intelligence_scope(pins, expected_analyzers=params["expected_analyzers"],
                local_image_id=config["local_image_id"], excluded_roots=(*excluded, *protected_paths))
            identity = parse_execution_identity(config["policy"]["execution_identity"])
            source, output = _path(params["source_workspace"]), _path(params["output_root"])
            workspace_root = _path(config["workspace_root"])
            if (source.parent != output.parent or source == output or source.parent == workspace_root
                    or not source.parent.is_relative_to(workspace_root)):
                _reject()
            self._scope, self._path, self._pin = scope, path, handoff["authority_sha256"]
            self._directory, self._clock = evidence, clock
            self._protected_paths = protected_paths
            self._observer = ProtectedScanSupervisor(supervision)
            self._document = document
            self._request = _canonical(request)
            self._generation = generation
            self._attempt = handoff["attempt_id"]
            self._workspace = source.parent
            self._identity = identity
            self._pins = pins
            value, self._valid_until = self._authority()
            self._value = _canonical(value)
        except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError):
            raise OfflineHandoffError("independent offline scanner selection rejected") from None

    def _authority(self):
        """Reread current authority and corroborate exact request-relevant selection."""
        value, valid_until = read_phase_authority(
            scope=self._scope, path=self._path, pin=self._pin,
            directory=self._directory, clock=self._clock)
        request = json.loads(self._request)
        config, params = request["configuration"], request["parameters"]
        scan = value["selection"]["scan"]
        control = _path(value["selection"]["control_directory"])
        if any(_overlap(control, path) for path in self._protected_paths):
            _reject()
        check_intelligence_scope(self._pins, expected_analyzers=params["expected_analyzers"],
            local_image_id=config["local_image_id"], excluded_roots=(control,))
        if (value["schema_version"] != 2 or value["selection"]["discovery"] is not None
                or scan["scanner_instance_id"] != request["instance_id"]
                or _canonical(scan["runtime"]) != _canonical(config["runtime"])
                or scan["workspace_root"] != config["workspace_root"]
                or _canonical(scan["execution_identity"]) != _canonical(asdict(self._identity))
                or parse_intelligence_selection(scan["prepared_intelligence"]) != self._pins):
            _reject()
        rows = [row for row in scan["projects"] if row["project_id"] == params["project_id"]]
        if len(rows) != 1:
            _reject()
        row, = rows
        image = {"repository_digest": config["repository_digest"],
                 "local_image_id": config["local_image_id"],
                 "declared_version": config["declared_version"],
                 "configuration_sha256": params["configuration_digest"]}
        if (row["disposition"] != "scan" or row["generation_id"] != params["generation_id"]
                or _canonical(row["image"]) != _canonical(image)
                or _canonical(row["expected_analyzers"]) != _canonical(params["expected_analyzers"])):
            _reject()
        return value, valid_until

    @property
    def valid_until(self):
        """Return the earliest selected administrative record expiry in UTC."""
        return self._valid_until

    def current(self):
        """Return current exact administrative authority, not an operational grant.

        :returns: False on any missing, changed, expired or mismatched evidence.
        """
        try:
            value, until = self._authority()
            return _canonical(value) == self._value and until == self._valid_until
        except Exception:
            return False

    def observe(self, claim, *, container_id=None, mounts_sha256=None):
        """Require a fresh independent observation for one exact executable stage.

        The prepare claim has no container. Launch and quiescent bind the
        actual full container ID and digest of the canonical observed mount
        projection. The external supervisor establishes actual conditions;
        copying query fields into an affirmative record is not sufficient.

        :param claim: Exact offline_prepare, offline_launch or offline_quiescent.
        :param container_id: Actual full created container ID, or None for prepare.
        :param mounts_sha256: Canonical actual mount projection digest or None.
        :returns: Fresh correlated record on affirmative current observation.
        :raises OfflineHandoffError: Missing, revoked, stale or mismatched proof.
        """
        try:
            if claim not in _CLAIMS or not self.current():
                _reject()
            if claim == "offline_prepare":
                if container_id is not None or mounts_sha256 is not None:
                    _reject()
            else:
                if (type(container_id) is not str
                        or re.fullmatch(r"[0-9a-f]{64}", container_id) is None
                        or not container_id.strip("0")):
                    _reject()
                _digest(mounts_sha256)
            query = self._query(claim, container_id, mounts_sha256)
            proof = self._observer(json.loads(_canonical(query)))
            guard_nonsecret_json(proof)
            if (type(proof) is not dict or set(proof) != {"schema_version", "query", "record_id",
                    "observed_at", "expires_at", "established"}
                    or type(proof["schema_version"]) is not int or proof["schema_version"] != 2
                    or proof["established"] is not True
                    or _canonical(proof["query"]) != _canonical(query)):
                _reject()
            _identifier(proof["record_id"])
            start, end = _interval(proof["observed_at"], proof["expires_at"], self._clock())
            if (end > self._valid_until or end > _time(json.loads(self._value)["expires_at"])
                    or end - start > timedelta(minutes=5)
                    or not self.current()):
                _reject()
            return proof
        except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError):
            raise OfflineHandoffError("current offline scanner observation unavailable") from None

    def _query(self, claim, container_id, mounts_sha256):
        """Derive the exact protected lookup key without producing evidence."""
        value = json.loads(self._value)
        return {"authority_sha256": self._pin, "scope": asdict(self._scope),
                 "supervisor_id": value["supervisor_id"], "claim": claim,
                 "generation": asdict(self._generation), "attempt_id": self._attempt,
                 "workspace": str(self._workspace), "request_sha256": _hash(self._document),
                 "execution_identity": asdict(self._identity),
                 "intelligence_selection_sha256": _hash(self._pins),
                 "container_id": container_id, "mounts_sha256": mounts_sha256}

    def corroborate(self, claim, proof, *, container_id=None, mounts_sha256=None):
        """Corroborate a retained stage record independently of the child.

        Preparation and launch are historical observations. Their exact
        externally issued records must be retained through publication;
        expiry after the observed stage does not invalidate past evidence.
        Quiescence must additionally be current. Current administrative
        authority remains mandatory for all publication verification.

        :param claim: Expected exact stage.
        :param proof: Child's raw copy of an independently issued record.
        :param container_id: Full actual created ID for non-prepare claims.
        :param mounts_sha256: Actual mount projection digest for non-prepare claims.
        :raises OfflineHandoffError: Missing or contradictory independent evidence.
        """
        try:
            if not self.current() or claim not in _CLAIMS:
                _reject()
            if claim == "offline_prepare":
                if container_id is not None or mounts_sha256 is not None:
                    _reject()
            else:
                if (type(container_id) is not str
                        or re.fullmatch(r"[0-9a-f]{64}", container_id) is None
                        or not container_id.strip("0")):
                    _reject()
                _digest(mounts_sha256)
            query = self._query(claim, container_id, mounts_sha256)
            actual = self._observer(json.loads(_canonical(query)))
            guard_nonsecret_json(actual)
            if (type(actual) is not dict or set(actual) != {"schema_version", "query", "record_id",
                    "observed_at", "expires_at", "established"}
                    or type(actual["schema_version"]) is not int or actual["schema_version"] != 2
                    or actual["established"] is not True
                    or _canonical(actual["query"]) != _canonical(query)
                    or _canonical(actual) != _canonical(proof)):
                _reject()
            _identifier(actual["record_id"])
            now = self._clock()
            start, end = _interval(actual["observed_at"], actual["expires_at"],
                                   now if claim == "offline_quiescent" else _time(actual["observed_at"]))
            authority = json.loads(self._value)
            if (start > now or start < _time(authority["issued_at"])
                    or end > self._valid_until or end - start > timedelta(minutes=5)
                    or not self.current()):
                _reject()
        except (ApplicationError, OSError, RuntimeError, TypeError, ValueError, KeyError):
            raise OfflineHandoffError("retained offline scanner observation rejected") from None
