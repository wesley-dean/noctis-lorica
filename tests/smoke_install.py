"""Build and exercise an installed Noctis wheel using a local backend wheel.

This opt-in artifact check is independent of the canonical source-level unit
suite.  It uses two fresh virtual environments and a temporary copy of the
current packaging inputs.  It never downloads dependencies or installs the
application into the caller's environment.  The caller must supply a trusted
local wheel for the exact build backend declared in pyproject.toml.
"""

import argparse
import hashlib
import json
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


def _provision_reference_plugins(root: Path, work: Path, installed: str) -> list:
    """Stage the four reference installations with explicit private modes.

    The caller owns a fresh private temporary working directory. Create
    each directory separately so intermediate modes never depend on the
    inherited umask. Explicit chmod also restores owner access if the
    caller's umask removes owner bits. Do not modify the process umask
    or relax production installation validation.

    :param root: Reviewed repository containing reference manifests.
    :param work: Fresh private working directory.
    :param installed: Absolute installed Python interpreter.
    :returns: Instance binding rows for subsequent identity verification.
    """
    plugins = work / "plugins"
    plugins.mkdir(mode=0o700)
    plugins.chmod(0o700)
    bin_directory = Path(installed).parent
    specifications = (
        ("github", "github-forge", "forge", "discover_repositories"),
        ("gitea", "gitea-forge", "forge", "discover_repositories"),
        ("megalinter", "megalinter-scanner", "scanner", "scan"),
        ("defectdojo", "defectdojo-consumer", "consumer", "consume_sarif"),
    )
    bindings = []
    for plugin, name, kind, capability in specifications:
        directory = plugins / plugin
        executable = directory / "bin" / ("noctis-" + name)
        for parent in (directory, executable.parent):
            parent.mkdir(mode=0o700)
            parent.chmod(0o700)
        shutil.copyfile(root / "doc" / (name + "-plugin.example.json"),
                        directory / "plugin.json")
        (directory / "plugin.json").chmod(0o600)
        shutil.copyfile(bin_directory / executable.name, executable)
        executable.chmod(0o700)
        bindings.append([plugin, plugin, kind, [capability]])
    return bindings


def _reference_installation(root: Path, work: Path, installed: str,
                            env: dict[str, str], expected_version: str) -> None:
    """Inspect all four installed reference identities outside the source tree.

    Copy actual console scripts and reviewed manifests into a temporary
    discovery root. Exercise the native entry point without authority or
    credentials; no provider operations are attempted.

    :param root: Reviewed repository containing reference manifests.
    :param work: Private temporary working directory.
    :param installed: Absolute installed Python interpreter.
    :param env: Explicit bounded child environment.
    :param expected_version: Installed distribution version.
    """
    plugins = work / "plugins"
    bin_directory = Path(installed).parent
    bindings = _provision_reference_plugins(root, work, installed)
    command = str(bin_directory / "noctis")
    inventory = _run([command, "plugins", "list", "--plugin-root", str(plugins),
                      "--exclude-root", str(work / "source"), "--format", "json"], work, env)
    rows = json.loads(inventory.stdout)["plugins"]
    _require({(row["id"], row["kind"], row["version"]) for row in rows}
             == {(plugin, kind, expected_version) for plugin, _, kind, _ in bindings}
             and len(rows) == len(bindings), "reference plugin inventory differs")
    native = str(plugins / "defectdojo" / "bin" / "noctis-defectdojo-consumer")
    help_result = _run([native, "--help"], work, env)
    normal_help = _run([command, "consume", "--help"], work, env)
    _require(help_result.stdout == normal_help.stdout and not help_result.stderr,
             "native consumer help differs from the authorized CLI")
    denied = _run([native], work, env, expected=2)
    _require(not denied.stdout and "invalid arguments" in denied.stderr,
             "native consumer accepted missing authority arguments")
    identity_probe = """
import json
import sys
from pathlib import Path
from noctis_lorica.plugin_discovery import discover_plugins
from noctis_lorica.plugin_identity import (
    PluginIdentityError, capture_run_identity, resume_run_identity,
)
from noctis_lorica.plugin_registry import (
    InMemoryPluginRegistry, InstanceBinding, MissingPluginError,
)
root = Path(sys.argv[1])
bindings = [InstanceBinding(a, b, c, tuple(d)) for a, b, c, d in json.loads(sys.argv[2])]

def registry(rows):
    return InMemoryPluginRegistry(discover_plugins([root], excluded_roots=[]), rows)

full = registry(bindings)
identity = capture_run_identity(full, deployment_id="smoke", run_id="smoke")
selected = full.select("defectdojo", kind="consumer",
                       required_capabilities=("consume_sarif",))
identity.verify(selected, deployment_id="smoke")
native = capture_run_identity(registry([bindings[-1]]),
                              deployment_id="smoke", run_id="smoke").instances[0]
if native != next(item for item in identity.instances if item.instance_id == "defectdojo"):
    raise RuntimeError("native consumer identity differs")
executable = selected.registration.executable_path
with executable.open("ab") as stream:
    stream.write(b"\\n# changed identity\\n")
try:
    resume_run_identity(full, deployment_id="smoke", run_id="smoke", recorded=identity.record())
except PluginIdentityError:
    pass
else:
    raise RuntimeError("changed executable accepted")
manifest = selected.registration.manifest_path
manifest.unlink()
try:
    registry(bindings)
except MissingPluginError:
    pass
else:
    raise RuntimeError("missing consumer accepted")
"""
    _run([installed, "-I", "-B", "-c", identity_probe, str(plugins),
          json.dumps(bindings)], work, env)
    print("Reference installation: four identities, native selection and denial checks passed")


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
        _reference_installation(root, work, installed, env, expected_version)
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
