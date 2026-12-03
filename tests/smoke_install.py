"""Build and exercise an installed Noctis wheel using a local backend wheel.

This opt-in artifact check is independent of the canonical source-level unit
suite.  It uses two fresh virtual environments and a temporary copy of the
current packaging inputs.  It never downloads dependencies or installs the
application into the caller's environment.  The caller must supply a trusted
local wheel for the exact build backend declared in pyproject.toml.
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


def _run(command: list[str], cwd: Path, env: dict[str, str],
         expected: int = 0) -> subprocess.CompletedProcess[str]:
    """Execute a bounded child command with an explicit environment.

    :param command: Absolute executable and its arguments.
    :param cwd: Temporary working directory.
    :param env: Controlled environment without ambient credentials.
    :param expected: Required exit status.
    :returns: Completed process with both output streams captured.
    :raises RuntimeError: The child returned an unexpected status.
    :raises subprocess.TimeoutExpired: The child exceeded its time limit.
    """
    result = subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"{Path(command[0]).name} returned {result.returncode}; "
            f"expected {expected}\n{result.stdout}{result.stderr}"
        )
    return result


def _require(condition: bool, diagnostic: str) -> None:
    """Fail a smoke check even when interpreter assertions are disabled.

    :param condition: Observable condition that must hold.
    :param diagnostic: Explanation of the failed check.
    :raises RuntimeError: The condition is false.
    """
    if not condition:
        raise RuntimeError(diagnostic)


def _digest(path: Path) -> str:
    """Calculate the SHA-256 of a local artifact for verification evidence.

    :param path: Artifact to read.
    :returns: Lowercase hexadecimal SHA-256 digest.
    """
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _smoke(root: Path, backend: Path) -> None:
    """Build, install, and exercise the wheel in separate environments.

    This check stages only the current packaging inputs: pyproject.toml,
    README.md, LICENSE, and src/.  Extend that inventory if package inputs
    change.  The pinned backend is installed from the supplied local wheel
    without dependencies, and pip builds without automatic build isolation
    because the dedicated build environment is already explicitly prepared.

    :param root: Repository root containing the maintained packaging inputs.
    :param backend: Trusted local Setuptools wheel.
    :raises RuntimeError: A prerequisite or observable check fails.
    """
    with (root / "pyproject.toml").open("rb") as stream:
        metadata = tomllib.load(stream)
    requirements = metadata["build-system"]["requires"]
    _require(
        len(requirements) == 1 and requirements[0].startswith("setuptools==")
        and metadata["build-system"]["build-backend"] == "setuptools.build_meta",
        "expected one exact Setuptools build requirement; update smoke setup",
    )
    pin = requirements[0].split("==", 1)[1]
    expected_version = metadata["project"]["version"]
    _require(
        backend.is_file() and backend.name == f"setuptools-{pin}-py3-none-any.whl",
        f"supply the local setuptools-{pin}-py3-none-any.whl backend wheel",
    )
    print(f"Python: {sys.version.split()[0]}")
    print(f"Backend SHA-256: {_digest(backend)}  {backend.name}")

    with tempfile.TemporaryDirectory(prefix="noctis-install-") as directory:
        work = Path(directory)
        source = work / "source"
        source.mkdir()
        for filename in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copy2(root / filename, source / filename)
        shutil.copytree(
            root / "src", source / "src",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"),
        )
        env = {
            "HOME": str(work), "TMPDIR": str(work), "PATH": os.defpath,
            "LC_ALL": "C", "NO_COLOR": "1", "PIP_CONFIG_FILE": os.devnull,
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        }
        for name in ("builder", "installed"):
            _run([sys.executable, "-I", "-B", "-m", "venv", str(work / name)],
                 work, env)
        builder = str(work / "builder" / "bin" / "python")
        installed = str(work / "installed" / "bin" / "python")
        build_pip = [builder, "-I", "-B", "-m", "pip", "--no-cache-dir"]
        install_pip = [installed, "-I", "-B", "-m", "pip", "--no-cache-dir"]
        _run(build_pip + ["install", "--no-index", "--no-deps", str(backend)],
             work, env)
        version = _run([builder, "-I", "-B", "-c",
                        "from importlib.metadata import version; print(version('setuptools'))"],
                       work, env)
        _require(version.stdout.strip() == pin, "installed build backend differs from pin")
        print(f"Build backend: Setuptools {pin}")
        artifacts = work / "artifacts"
        artifacts.mkdir()
        _run(build_pip + ["wheel", "--no-index", "--no-deps", "--no-build-isolation",
                          "--wheel-dir", str(artifacts), str(source)], work, env)
        wheels = list(artifacts.glob("*.whl"))
        _require(len(wheels) == 1, "expected exactly one built wheel")
        wheel = wheels[0]
        print(f"Wheel SHA-256: {_digest(wheel)}  {wheel.name}")
        _run(install_pip + ["install", "--no-index", "--no-deps", str(wheel)], work, env)
        probe = (
            "import sys; from pathlib import Path; from importlib.metadata import version; "
            "from noctis_lorica import cli, errors; "
            "import noctis_lorica; "
            "modules = (noctis_lorica, cli, errors); "
            "sys.exit(1) if not all(Path(m.__file__).resolve().is_relative_to("
            "Path(sys.prefix).resolve()) for m in modules) else print(version('noctis-lorica'))"
        )
        result = _run([installed, "-I", "-B", "-c", probe], work, env)
        _require(result.stdout.strip() == expected_version, "installed version mismatch")
        command = str(work / "installed" / "bin" / "noctis")
        help_result = _run([command, "--help"], work, env)
        _require("usage: noctis" in help_result.stdout and "--version" in help_result.stdout
                 and not help_result.stderr, "installed help output mismatch")
        version_result = _run([command, "--version"], work, env)
        _require(version_result.stdout.strip() == expected_version and not version_result.stderr,
                 "installed console version mismatch")
        invalid = _run([command, "--unknown=synthetic-secret"], work, env, expected=2)
        _require(not invalid.stdout and "invalid arguments" in invalid.stderr
                 and "synthetic-secret" not in invalid.stderr,
                 "installed argument diagnostic mismatch")
        _run(install_pip + ["check"], work, env)
        print(f"Installed noctis {expected_version}: help, version, invalid arguments, pip check passed")


def main() -> int:
    """Parse the local backend prerequisite and run the artifact smoke check.

    :returns: Zero on success, one on a prerequisite or smoke-check failure.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend_wheel", type=Path, help="trusted local pinned Setuptools wheel")
    args = parser.parse_args()
    try:
        _smoke(Path(__file__).resolve().parents[1], args.backend_wheel.resolve())
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"noctis smoke: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
