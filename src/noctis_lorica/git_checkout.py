"""Implement a shared, exact-object Git checkout boundary under ADR-085.

The trusted caller owns the exclusive private attempt directory and Git
installation. The plugin runner bounds the whole retrieval attempt and
owns child process cleanup. This module is not a sandbox.
"""

import base64
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from noctis_lorica.disclosure_guard import guard_nonsecret_json
from noctis_lorica.errors import ApplicationError
from noctis_lorica.forge_protocol import _clone_url, _revision


class GitCheckoutError(ApplicationError):
    """Report a fixed failure without revealing Git output or credentials."""


def private_directory(path: Path) -> None:
    """Require a canonical, caller-owned directory without group/other access.

    :param path: Absolute trusted directory; its ancestors must be protected.
    :raises GitCheckoutError: Missing, linked or nonprivate directory.
    """
    try:
        info = path.lstat()
        valid = (path.is_absolute() and path != Path("/") and path.resolve(strict=True) == path
                 and stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                 and not info.st_mode & 0o077)
    except (OSError, RuntimeError, AttributeError):
        valid = False
    if not valid:
        raise GitCheckoutError("invalid private checkout directory")


class GitWorkspace:
    """Use one allocated source directory and sibling private Git metadata.

    The caller reserves the enclosing attempt directory exclusively. Never
    invoke a repository-provided executable or inherit Git configuration.
    Source contents are untrusted; reject symbolic links and special files
    before exposing the tree. Submodules are not populated.
    """

    def __init__(self, workspace: Path, *, path: str, timeout_seconds: int) -> None:
        """Select Git using the explicit trusted tool path and verify workspace shape.

        :param workspace: Allocated source directory in a private attempt directory.
        :param path: Operator-controlled absolute tool search path.
        :param timeout_seconds: Positive per-command timeout; runner bounds retrieval.
        :raises GitCheckoutError: Invalid workspace or unavailable executable.
        """
        if (not isinstance(workspace, Path) or workspace.name != "source"
                or type(path) is not str or not path
                or any(not part.startswith("/") for part in path.split(os.pathsep))
                or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 86400):
            raise GitCheckoutError("invalid checkout settings")
        private_directory(workspace.parent)
        private_directory(workspace)
        executable = shutil.which("git", path=path)
        if executable is None or not os.path.isabs(executable):
            raise GitCheckoutError("git unavailable")
        self.workspace = workspace
        self.metadata = workspace.parent / "git"
        self.home = workspace.parent / "home"
        self.executable = executable
        self.path = path
        self.timeout = timeout_seconds

    def _environment(self, *, header: tuple[str, str] | None = None) -> dict[str, str]:
        """Construct a minimal isolated Git environment, never inherited.

        :param header: Optional exact HTTPS URL and temporary HTTP header.
        :returns: Child environment; do not log or persist.
        """
        settings = [
            ("protocol.allow", "never"), ("protocol.https.allow", "always"),
            ("http.sslVerify", "true"), ("http.followRedirects", "false"),
            ("http.proxy", ""), ("credential.helper", ""),
            ("core.hooksPath", "/dev/null"), ("core.fsmonitor", "false"),
            ("core.attributesFile", "/dev/null"), ("core.autocrlf", "false"),
            ("fetch.fsckObjects", "true"), ("transfer.fsckObjects", "true"),
            ("fetch.recurseSubmodules", "false"), ("submodule.recurse", "false"),
            ("maintenance.auto", "false"), ("gc.auto", "0"),
        ]
        if header is not None:
            settings.append(("http." + header[0] + ".extraHeader", header[1]))
        env = {
            "PATH": self.path, "HOME": str(self.home), "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null", "GIT_ATTR_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_CONFIG_COUNT": str(len(settings)),
        }
        for number, (key, value) in enumerate(settings):
            env[f"GIT_CONFIG_KEY_{number}"] = key
            env[f"GIT_CONFIG_VALUE_{number}"] = value
        return env

    def _run(self, arguments: list[str], *, expected: int = 0,
             header: tuple[str, str] | None = None, output_limit: int = 0) -> bytes:
        """Run trusted Git directly; discard diagnostics and bound returned output.

        Capture stdout in an anonymous temporary file to avoid unbounded
        memory allocation. The caller owns disk/resource isolation.
        All retrieval children remain in the plugin runner's process group.

        :param arguments: Fixed command arguments with validated metadata.
        :param expected: Exact expected exit status.
        :param header: Temporary fetch-only authorization header.
        :param output_limit: Maximum returned stdout bytes, zero requires empty.
        :returns: Bounded command output.
        :raises GitCheckoutError: Execution, timeout, output or status failure.
        """
        try:
            with tempfile.TemporaryFile(dir=self.workspace.parent) as output:
                result = subprocess.run(
                    [self.executable, *arguments], cwd=self.workspace.parent,
                    env=self._environment(header=header), stdin=subprocess.DEVNULL,
                    stdout=output, stderr=subprocess.DEVNULL, shell=False,
                    timeout=self.timeout, check=False, close_fds=True,
                )
                output.seek(0)
                data = output.read(output_limit + 1)
            if result.returncode != expected or len(data) > output_limit:
                raise GitCheckoutError("git operation failed")
            return data
        except (OSError, ValueError, subprocess.SubprocessError):
            raise GitCheckoutError("git operation failed") from None

    def _arguments(self) -> list[str]:
        """Return explicit Git metadata and worktree selectors."""
        return ["--git-dir=" + str(self.metadata), "--work-tree=" + str(self.workspace)]

    def _fetch(self, url: str, oid: str, *, header: str) -> None:
        """Fetch only the requested full object ID over the authorized HTTPS URL.

        :param url: Validated exact approved clone URL.
        :param oid: Full nonzero requested commit ID.
        :param header: Temporary authorization header, never a command argument.
        """
        self._run(self._arguments() + [
            "fetch", "--quiet", "--depth=1", "--no-tags", "--no-recurse-submodules",
            "--no-auto-maintenance", "--", url, oid,
        ], header=(url, header))

    def retrieve(self, url: str, revision: dict, *, login: str, credential: str) -> None:
        """Populate the private workspace from the exact authorized remote commit.

        No branch fallback, submodule retrieval, hooks, persistent credential
        configuration or remote mutation. The caller must verify remote
        identity before/after and owns cleanup even on failure.

        :param url: Exact independently approved clone URL.
        :param revision: Normalized immutable commit reference.
        :param login: Verified configured remote login.
        :param credential: Already injected scoped credential, never persisted.
        :raises GitCheckoutError: Unsafe workspace, unavailable object or verification failure.
        """
        _clone_url(url)
        _revision(revision)
        guard_nonsecret_json({"url": url, "revision": revision}, known_credentials=(credential,))
        if (type(login) is not str or not login or ":" in login
                or type(credential) is not str or not credential):
            raise GitCheckoutError("invalid checkout authentication")
        try:
            if any(self.workspace.iterdir()) or os.path.lexists(self.metadata) or os.path.lexists(self.home):
                raise GitCheckoutError("checkout workspace not fresh")
            self.home.mkdir(mode=0o700)
            self.metadata.mkdir(mode=0o700)
        except OSError:
            raise GitCheckoutError("checkout initialization failed") from None
        oid = revision["oid"]
        self._run(["init", "--quiet", "--bare", "--template=",
                   "--object-format=" + revision["algorithm"], str(self.metadata)])
        encoded = base64.b64encode((login + ":" + credential).encode("utf-8")).decode("ascii")
        self._fetch(url, oid, header="Authorization: Basic " + encoded)
        if self._run(self._arguments() + ["cat-file", "-t", oid], output_limit=16) != b"commit\n":
            raise GitCheckoutError("requested object is not a commit")
        self._run(self._arguments() + ["checkout", "--quiet", "--detach",
                                       "--no-recurse-submodules", oid])
        self.verify(revision)

    def verify(self, revision: dict) -> None:
        """Independently verify the actual detached HEAD, object format and clean tree.

        No credential or remote access is required. The trusted plugin owns
        the sibling metadata; repository-controlled files cannot configure Git.
        Reject links and special objects without following them.

        :param revision: Exact originally requested revision.
        :raises GitCheckoutError: Unavailable, mismatched or unsafe checkout.
        """
        _revision(revision)
        private_directory(self.workspace)
        private_directory(self.metadata)
        private_directory(self.home)
        args = self._arguments()
        if (self._run(args + ["rev-parse", "--verify", "HEAD"], output_limit=128)
                != (revision["oid"] + "\n").encode("ascii")
                or self._run(args + ["rev-parse", "--show-object-format"], output_limit=32)
                != (revision["algorithm"] + "\n").encode("ascii")
                or self._run(args + ["cat-file", "-t", "HEAD"], output_limit=16) != b"commit\n"):
            raise GitCheckoutError("checkout revision mismatch")
        self._run(args + ["symbolic-ref", "--quiet", "HEAD"], expected=1)
        self._run(args + ["status", "--porcelain", "--untracked-files=all", "--ignored",
                          "--ignore-submodules=none"])
        def walk_error(error: OSError) -> None:
            """Fail closed on an unreadable source directory."""
            raise GitCheckoutError("unsafe checkout tree") from None

        for directory, children, entries in os.walk(self.workspace, followlinks=False, onerror=walk_error):
            for name in children + entries:
                try:
                    info = (Path(directory) / name).lstat()
                except OSError:
                    raise GitCheckoutError("unsafe checkout tree") from None
                if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                    raise GitCheckoutError("unsafe checkout tree")

    def discard_metadata(self) -> None:
        """Remove trusted sibling metadata before exposing source to the scanner."""
        try:
            shutil.rmtree(self.metadata)
            shutil.rmtree(self.home)
        except OSError:
            raise GitCheckoutError("checkout metadata cleanup failed") from None
