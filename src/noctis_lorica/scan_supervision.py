"""Read protected local supervisor observations without issuing authority.

This is the existing ADR-154 query-keyed read-only observation transport.
The caller owns independent producer authentication, protected ancestry,
and claim-specific validation. A filesystem observation is not fencing.
"""

import os
import stat
from pathlib import Path

from noctis_lorica.deployment_loader import _decode, _read_file
from noctis_lorica.errors import ApplicationError
from noctis_lorica.run_header import _canonical, _hash
from noctis_lorica.storage_preflight import _root_path


class ScanSupervisionError(ApplicationError):
    """Indicate unavailable or unsafe protected supervisor observations."""


class ProtectedScanSupervisor:
    """Read independently published, short-lived exact supervision observations.

    The caller separately authenticates the external supervisor and selects
    its protected directory. Noctis must not have producer authority there.
    This port observes assertions, not actual fencing or container state.
    """

    def __init__(self, directory: Path):
        """Select one canonical externally protected observation directory."""
        self.directory = _root_path(directory)
        self._identity = self._check()

    def _check(self):
        """Reject unsafe or changed directory selection."""
        info = self.directory.lstat()
        if (self.directory.resolve(strict=True) != self.directory
                or not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022
                or info.st_uid not in (0, os.geteuid())):
            raise ScanSupervisionError("invalid supervisor observation directory")
        return info.st_dev, info.st_ino

    def __call__(self, query):
        """Read only the exact query-keyed externally issued record.

        :param query: Canonical exact scope, claim and attempt selection.
        :returns: Current candidate observation for independent runtime validation.
        """
        if self._check() != self._identity:
            raise ScanSupervisionError("supervisor observation directory changed")
        path = self.directory / (_hash(_canonical(query)) + ".json")
        resolved, raw = _read_file(path, protected=True)
        if resolved != path:
            raise ScanSupervisionError("linked supervisor observation")
        if self._check() != self._identity:
            raise ScanSupervisionError("supervisor observation directory changed")
        return _decode(raw)
