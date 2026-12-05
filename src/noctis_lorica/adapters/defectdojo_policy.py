"""Map the empirically qualified conservative DefectDojo import policy."""

import hashlib

from noctis_lorica.adapters.defectdojo_configuration import parse_defectdojo_settings
from noctis_lorica.adapters.defectdojo_sarif import SelectedSarif, _PARSERS, _positive_trivy
from noctis_lorica.adapters.defectdojo_stream import StreamKey
from noctis_lorica.adapters.megalinter_coverage import MAX_SARIF_BYTES, _sarif_results
from noctis_lorica.errors import ApplicationError
from noctis_lorica.scan_manifest import GenerationIdentity


class ImportPolicyError(ApplicationError):
    """Indicate unsupported settings or inconsistent selected import evidence."""


def map_import_policy(settings: object, selected: SelectedSarif, *,
                      stream: StreamKey, generation: GenerationIdentity,
                      observed_version: str, recurring: bool) -> dict[str, str | bool]:
    """Return fresh fixed policy fields for a qualified original observation.

    Trusted composition must obtain selected from the independent original
    artifact selector and establish the exact generation, publication,
    installed version, destination authority, and coordination. A constructed
    value and matching hash do not prove eligibility. This pure mapping
    neither authorizes a submission nor identifies a native destination.

    :param settings: Current decoded closed vendor settings.
    :param selected: Trusted independently selected original individual SARIF.
    :param stream: Exact intended consumer/project/scanner/analyzer stream.
    :param generation: Independently selected immutable scan generation.
    :param observed_version: Independently observed installed DD version.
    :param recurring: True for reimport; False for initial import.
    :returns: Fresh conservative policy fields, not a complete request.
    :raises ImportPolicyError: Unsupported settings or inconsistent selection.
    """
    try:
        policy = parse_defectdojo_settings(settings)
        if (policy["minimum_severity"] != "Info"
                or type(observed_version) is not str or observed_version != "3.5.400"
                or type(recurring) is not bool
                or type(selected) is not SelectedSarif
                or type(stream) is not StreamKey
                or type(generation) is not GenerationIdentity
                or type(selected.generation) is not GenerationIdentity
                or selected.generation != generation
                or generation.project_id != stream.project_id
                or generation.scanner_instance_id != stream.scanner_instance_id
                or selected.analyzer_id != stream.analyzer_id
                or stream.analyzer_id not in _PARSERS
                or selected.path != "sarif/" + stream.analyzer_id + ".sarif"
                or selected.parser_name != _PARSERS[stream.analyzer_id][1]
                or type(selected.data) is not bytes
                or not 1 <= len(selected.data) <= MAX_SARIF_BYTES
                or type(selected.sha256) is not str
                or hashlib.sha256(selected.data).hexdigest() != selected.sha256
                or type(selected.findings_count) is not int
                or selected.findings_count < 0):
            raise ImportPolicyError("unsupported import policy or evidence")
        results = _sarif_results(selected.data, stream.analyzer_id)
        if (results is None or len(results) != selected.findings_count
                or (results and (stream.analyzer_id != "REPOSITORY_TRIVY"
                                 or not _positive_trivy(selected.data, results)))):
            raise ImportPolicyError("unsupported import observation")
    except (ApplicationError, TypeError, ValueError, AttributeError, KeyError):
        raise ImportPolicyError("unsupported import policy or evidence") from None

    fields: dict[str, str | bool] = {
        "scan_type": "SARIF",
        "minimum_severity": "Info",
        "verified": False,
        "close_old_findings": False,
        "close_old_findings_product_scope": False,
        "push_to_jira": False,
        "auto_create_context": False,
    }
    if recurring:
        fields["do_not_reactivate"] = True
    return fields
