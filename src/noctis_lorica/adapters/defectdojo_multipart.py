"""Build bounded exact DefectDojo SARIF multipart submissions under ADR-137."""

import re
import secrets

from noctis_lorica.adapters.defectdojo_policy import map_import_policy
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif
from noctis_lorica.adapters.defectdojo_stream import StreamKey, megalinter_test_title
from noctis_lorica.adapters.megalinter_coverage import MAX_SARIF_BYTES
from noctis_lorica.checkpoint import Checkpoint, parse_checkpoint
from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.scan_manifest import GenerationIdentity

MAX_MULTIPART_OVERHEAD = 16 * 1024


class MultipartEvidenceError(ApplicationError):
    """Indicate invalid or inconsistent local submission evidence."""


def _native_id(value: object) -> int:
    """Require canonical decimal native identity within the existing ID bound."""
    if (type(value) is not str or re.fullmatch(r"[1-9][0-9]{0,18}", value) is None
            or int(value) > 2**63 - 1):
        raise MultipartEvidenceError("invalid native identity")
    return int(value)


def _encode(fields: dict, data: bytes) -> tuple[bytes, str]:
    """Encode fixed scalar parts and original bytes with bounded framing.

    :param fields: Internally derived scalar request fields.
    :param data: Exact validated original SARIF bytes.
    :returns: Body and content type; neither is suitable for diagnostics.
    :raises MultipartEvidenceError: Unsupported fields, size or boundary.
    """
    if type(data) is not bytes or not 1 <= len(data) <= MAX_SARIF_BYTES:
        raise MultipartEvidenceError("invalid artifact size")
    values = []
    for name, value in sorted(fields.items()):
        if re.fullmatch(r"[a-z_]+", name) is None or type(value) not in (str, int, bool):
            raise MultipartEvidenceError("invalid multipart field")
        text = ("true" if value else "false") if type(value) is bool else str(value)
        if not 1 <= len(text) <= 128 or re.fullmatch(r"[A-Za-z0-9_-]+", text) is None:
            raise MultipartEvidenceError("invalid multipart value")
        values.append((name.encode("ascii"), text.encode("ascii")))
    for _ in range(8):
        candidate = secrets.token_hex(24)
        if type(candidate) is not str or re.fullmatch(r"[0-9a-f]{48}", candidate) is None:
            raise MultipartEvidenceError("invalid multipart boundary")
        boundary = ("noctis-" + candidate).encode("ascii")
        if boundary not in data and all(boundary not in value for _, value in values):
            break
    else:
        raise MultipartEvidenceError("multipart boundary unavailable")
    marker = b"--" + boundary + b"\r\n"
    parts = []
    for name, value in values:
        parts.extend((marker, b'Content-Disposition: form-data; name="' + name + b'"\r\n\r\n',
                      value, b"\r\n"))
    parts.extend((marker, b'Content-Disposition: form-data; name="file"; filename="report.sarif"\r\n',
                  b"Content-Type: application/octet-stream\r\n\r\n", data, b"\r\n",
                  b"--" + boundary + b"--\r\n"))
    if sum(map(len, parts)) - len(data) > MAX_MULTIPART_OVERHEAD:
        raise MultipartEvidenceError("multipart framing exceeds limit")
    return b"".join(parts), "multipart/form-data; boundary=" + boundary.decode("ascii")


def submission_fields(settings: object, selected: SelectedSarif, *,
                      stream: StreamKey, generation: GenerationIdentity,
                      running: Checkpoint, observed_version: str,
                      recurring: bool) -> tuple[str, dict]:
    """Derive exact endpoint and scalar fields before credential resolution.

    This validates local original bytes and running intent shape, not
    independent authorization or durable publication. The transport
    composition must establish both before obtaining the credential.

    :param settings: Independently selected current vendor settings.
    :param selected: Exact original selected individual artifact.
    :param stream: Exact destination stream.
    :param generation: Original generation identity.
    :param running: Durable running checkpoint observation.
    :param observed_version: Independently selected provider version.
    :param recurring: Explicit recurring versus first delivery selection.
    :returns: Exact configured endpoint and scalar multipart fields.
    :raises MultipartEvidenceError: Invalid local evidence.
    """
    try:
        fields = map_import_policy(settings, selected, stream=stream, generation=generation,
                                   observed_version=observed_version, recurring=recurring)
        if (type(running) is not Checkpoint
                or parse_checkpoint(running.record) != running
                or running.state != "running"):
            raise MultipartEvidenceError("running intent required")
        key, event = running.key, running.current
        if ((key.phase, key.operation) != ("consume", "consume_sarif")
                or key.deployment_id != generation.deployment_id
                or (key.instance_id, key.project_id, key.scanner_instance_id, key.analyzer_id)
                != (stream.consumer_instance_id, stream.project_id, stream.scanner_instance_id,
                    stream.analyzer_id)
                or event["generation"] != {"run_id": generation.run_id,
                                            "generation_id": generation.generation_id,
                                            "manifest_sha256": selected.manifest_sha256,
                                            "artifact_path": selected.path,
                                            "artifact_sha256": selected.sha256}
                or event["attempt_id"] in (key.run_id, generation.run_id, generation.project_id,
                                           generation.generation_id)):
            raise MultipartEvidenceError("submission intent mismatch")
        bindings = event["bindings"]
        _native_id(bindings["project"])
        context = _native_id(bindings["context"])
        if recurring:
            fields["test"] = _native_id(bindings["stream"])
            path = settings["reimport_path"]
        else:
            if bindings["stream"] is not None:
                raise MultipartEvidenceError("initial stream already bound")
            fields.update(engagement=context, test_title=megalinter_test_title(stream))
            path = settings["import_path"]
        fields.update(build_id=event["attempt_id"],
                      deduplication_execution_mode="async_wait" if recurring else "sync")
        return path, fields
    except (ApplicationError, OSError, TypeError, ValueError, KeyError, AttributeError):
        raise MultipartEvidenceError("multipart evidence rejected") from None


def prepare_sarif_submission(settings: object, selected: SelectedSarif, *,
                             stream: StreamKey, generation: GenerationIdentity,
                             running: Checkpoint, observed_version: str, recurring: bool,
                             credential: str) -> tuple[str, bytes, str]:
    """Construct one exact internally derived submission, not authorization.

    The caller independently verifies the durable running intent, native
    associations, scope, original publication, source and title inventory,
    current authorization, ordering and project/stream coordination.
    A canonical checkpoint or matching digest cannot establish these facts.

    :param settings: Original trusted parsed client settings.
    :param selected: Independently selected immutable individual evidence.
    :param stream: Exact independently authorized destination stream.
    :param generation: Exact independently selected original generation.
    :param running: Current durable running checkpoint for the submission.
    :param observed_version: Independently observed installed version.
    :param recurring: Explicit choice of initial or recurring operation.
    :param credential: Current scoped credential for disclosure checks only.
    :returns: Configured relative endpoint, body and multipart content type.
    :raises MultipartEvidenceError: Unsupported or inconsistent local input.
    """
    try:
        path, fields = submission_fields(settings, selected, stream=stream, generation=generation,
                                         running=running, observed_version=observed_version,
                                         recurring=recurring)
        if parse_checkpoint(running.record, known_credentials=(credential,)) != running:
            raise MultipartEvidenceError("running intent disclosure guard rejected data")
        guard_nonsecret_json(fields, known_credentials=(credential,))
        if credential.encode("ascii") in selected.data:
            raise MultipartEvidenceError("artifact contains scoped credential")
        body, content_type = _encode(fields, selected.data)
        return path, body, content_type
    except (ApplicationError, OSError, TypeError, ValueError, KeyError, AttributeError):
        raise MultipartEvidenceError("multipart evidence rejected") from None
