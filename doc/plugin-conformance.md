# Offline plugin conformance fixtures

The source-checkout test helper in [tests/plugin_conformance.py](../tests/plugin_conformance.py)
implements the offline fixture approach established by
[ADR-035](adr/ADR-035-establish-deterministic-testing-through-synthetic-plugins.md).
It is not an installed runtime API or a certification of integration behavior.

## Run the existing suite

```bash
python -I -B tests/run_tests.py
```

The tests exercise actual manifest discovery, instance registration and bounded
process invocation. No live services, real credentials or external packages
are required. The
[test-only vertical slice](../tests/unit/test_plugin_vertical_slice.py)
installs three separate [synthetic executables](../tests/fixtures/plugins/)
using distinct temporary search roots. It repeats discovery, revision
resolution, checkout, scanning and consumption with two sets of previously
unknown implementation IDs. The fixture passes actual fictional source and
report bytes across process boundaries, preserves auxiliary output in a
test-owned copied tree, removes the checkout and original scanner output,
and consumes the selected report using its SHA-256 digest. It also rejects
an incompatible contract before invocation. The executables use Python's
standard library and do not import the application. No cross-language,
actual Git checkout, immutable storage, SARIF parser compatibility,
production orchestration or remote-effect claim follows from this test.

## Test a trusted synthetic executable

Use a reviewed source checkout and a trusted, self-contained fixture executable
with an explicit interpreter or native executable format. The helper copies
the literal manifest and executable bytes into a fresh private temporary
installation, so malformed manifests can reach the actual discovery validator.
Specify the entrypoint path independently; it must match the manifest for a
compatible installation. Nested relative entrypoints are supported.

For example, put the following in an external test script, substituting the
absolute checkout and fixture paths and using a fixture that implements the
published synthetic scanner request and response pair:

```python
import json
import sys
from pathlib import Path

checkout = Path("/absolute/path/to/noctis-lorica")
sys.path.insert(0, str(checkout / "tests"))
sys.path.insert(0, str(checkout / "src"))

from noctis_lorica.credentials import OperationContext
from plugin_conformance import installed_plugin

pair = json.loads(
    (checkout / "doc/observation-protocol-v1.example.json").read_bytes()
)["scan"]
request = pair["request"]
parameters = request["parameters"]
context = OperationContext(
    deployment_id="conformance",
    instance_id=request["instance_id"],
    kind="scanner",
    operation=request["operation"],
    request_id=request["request_id"],
    project_id=parameters["project_id"],
    generation_id=parameters["generation_id"],
)

with installed_plugin(
    Path("/absolute/path/to/plugin.json").read_bytes(),
    Path("/absolute/path/to/plugin").read_bytes(),
    entrypoint="plugin",
) as fixture:
    inventory = fixture.registry().inventory()
    assert len(inventory) == 1
    response = fixture.invoke(
        context, request, plugin_id=inventory[0].manifest.plugin_id,
    )
    assert response == pair["response"]
```

Run that script using `python -I -B /absolute/path/to/author_test.py`.
For a test exercising actual file access, allocate synthetic source, output
and artifact paths inside the fixture's temporary tree (outside its plugin
search root), and build matching request and expected response documents.
Forge and consumer contexts require their operation-specific scopes; see
[scoped credentials](scoped-credentials.md). The helper supplies only a fixed
synthetic credential for authenticated fixtures, never a real provider or
inherited parent environment. Scanners receive no credential. The control
directory includes private HOME and TMPDIR directories.

## Negative cases and limits

Use ordinary unittest assertions for expected response contents or
production exception types. Inspecting a registry does not execute the
plugin. Invalid manifest versions, malformed manifests, incompatible
capabilities, malformed responses and output overflow should raise their
existing typed errors. Valid partial and failure responses retain their
outcomes; assert those explicitly. The helper defaults to a five-second
process timeout and accepts tighter stdout and stderr bounds as well as an
explicit timeout. Leaving the context removes the fixture tree, including
on expected failure.

This helper validates contracts through the production path, not independent
truth of a plugin's observations, actual authorization, tool compatibility
or every required executable. A temporary directory and bounded process
group are not a sandbox or network isolation. Run only reviewed synthetic
fixtures, never untrusted downloaded executables, real credentials or
private evidence. The fixture must not access live services or write outside
its allocated directories. Use separately controlled isolation for stronger
guarantees. Process limits and cleanup caveats remain as described in the
[invocation guide](plugin-invocation.md).
