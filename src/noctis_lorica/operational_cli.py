"""Translate validated operational outcomes into safe CLI output and exit status."""

import sys

from noctis_lorica.errors import ApplicationError
from noctis_lorica.outcome_aggregation import OperationalStatus

_DIAGNOSTICS = {
    "phase": "noctis: independent phase work incomplete; inspect result and durable state",
    "consume": "noctis: consumer work incomplete; inspect result and durable state",
    "replay": "noctis: replay incomplete; inspect result and durable state",
    "rescan": "noctis: rescan incomplete; inspect result and durable state",
    "run": "noctis: complete run incomplete; inspect result and durable state",
}


def emit_operational_result(status: OperationalStatus, output: str, *, boundary: str) -> int:
    """Emit the already validated presentation and translate operational status.

    Keep output independent of finding counts, and never report incomplete
    required work as successful. Information-only inspection uses its own
    diagnostic contract, not this operational boundary.

    :param status: Validated shared operational completion status.
    :param output: Fully rendered, guarded result.
    :param boundary: Fixed developer-controlled diagnostic category.
    :returns: Zero for completed required work; one for incomplete work.
    :raises ApplicationError: Invalid internal result or diagnostic category.
    """
    if type(status) is not OperationalStatus or type(output) is not str or boundary not in _DIAGNOSTICS:
        raise ApplicationError("invalid operational presentation")
    print(output)
    if status is OperationalStatus.FAILURE:
        print(_DIAGNOSTICS[boundary], file=sys.stderr)
        return 1
    return 0
