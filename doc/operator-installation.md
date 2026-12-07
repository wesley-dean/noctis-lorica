# Operator guide: installation and configuration

Noctis Lorica is a development-stage security observation framework.
This guide covers available installation, inspection, initialization and
preflight interfaces. It does not establish an operational release,
production compatibility or permission to execute security scans.

## Install and verify the core

Use a reviewed source revision and a security-maintained Linux CPython
3.11 or newer with venv and pip support. The targeted runtime matrix is
CPython 3.11–3.14; consult the actual checks for the selected revision
rather than inferring support from the target. The core has no third-party
runtime dependencies. A separately provisioned build environment requires
the exact backend in [pyproject.toml](../pyproject.toml).

Follow the [installation instructions](../README.md#installation-from-a-local-checkout)
to build the wheel, install that exact artifact into a dedicated virtual
environment and confirm the installed command:

~~~sh
noctis --help
noctis --version
~~~

Use the dedicated environment's console executable throughout this guide.
The version comes from installed distribution metadata. Do not install
the unrelated public noctis distribution or publish development artifacts.
The [offline wheel smoke check](../tests/smoke_install.py) creates separate
temporary build and installation environments; supply the reviewed local
wheel matching the pinned Setuptools requirement:

~~~sh
python -I -B tests/smoke_install.py /absolute/path/to/pinned-backend.whl
~~~

The path is illustrative; substitute the actual backend wheel filename.
No network download is performed by this check. Retain the artifact
digest, source revision and actual check evidence. See
[ADR-037](adr/ADR-037-establish-python-packaging-and-runtime-contract.md).
Remove only a dedicated application environment when uninstalling;
persistent configuration and evidence are not part of that environment.

## Establish trusted installation and storage boundaries

Select one deployment ID and independent non-nil storage and registry
UUIDs. Retain the expected identities outside the candidate filesystem.
Provide separate protected persistent, workspace and plugin roots; never
use a checkout, scanner output or untrusted repository as a plugin root.

The reference wheel exposes the GitHub, Gitea and MegaLinter process
entry points and the native DefectDojo consumer entry point. Copy the
actual console scripts from the dedicated installation and the reviewed
matching manifests from the same source revision into a separate protected
plugin root; do not use symlinks.

| Installation manifest in doc/ | Console executable |
| --- | --- |
| github-forge-plugin.example.json | noctis-github-forge |
| gitea-forge-plugin.example.json | noctis-gitea-forge |
| megalinter-scanner-plugin.example.json | noctis-megalinter-scanner |
| defectdojo-consumer-plugin.example.json | noctis-defectdojo-consumer |

For each installation, copy the manifest as plugin.json and the
corresponding executable into its bin/ directory. The native reference
consumer delegates to the existing independently authorized consume CLI,
not the generic JSON subprocess protocol. Its installed identity is
required even for original-run provenance before consumption. See
[ADR-170](adr/ADR-170-install-reference-native-consumer-identity.md).
Protect the entire installed wheel environment, not only console scripts;
their hashes do not authenticate all imported code.

Install only reviewed compatible executable plugins under explicitly
authorized search roots. Each immediate installation directory contains
plugin.json and the manifest-selected executable. The
[manifest example](plugin-manifest-v1.example.json) and
[manifest schema](plugin-manifest-v1.schema.json) are maintained
synthetic references; a manifest alone is not an executable distribution.

Use the [installation layout and trust policy](plugin-discovery.md).
Protect root and installation ancestry, manifests and executable content
from untrusted writers. Do not use linked manifests or executable paths.
Do not modify an installation during a run. Supply all known untrusted
source, report, workspace and persistent roots as exclusions. For example:

~~~sh
noctis plugins list --plugin-root /opt/noctis/plugins \
    --exclude-root /var/lib/noctis/data \
    --exclude-root /var/tmp/noctis/workspaces --format json
~~~

Adapt these illustrative paths and add every other applicable exclusion.
Inspection validates inert manifests and observes executable entry points;
it does not run plugins, download packages or establish compatibility.
Use the [offline conformance fixtures](plugin-conformance.md) for
synthetic contract checks. Reference plugin distribution and release
verification remain separate tasks.

## Provision and initialize persistent storage

Follow the [persistent storage contract](storage.md) for the exact
operator-provisioned root marker, filesystem layout and permissions.
Provision a protected locks directory under that root. Noctis does
not mount storage, create a replacement root, or infer expected identity
from a marker. Use operator-managed backups and trusted ownership, group
membership and ACLs appropriate for all participating runners.

For genuine first use, keep config, reports and runs absent or empty
until initialization completes; keep initial settings outside the root.
Quiesce every other participant. Retain the selected registry UUID
independently before invoking initialization. The current interface is
a library operation, not a console command:

~~~python
from noctis_lorica.registry_initialization import initialize_registry
from noctis_lorica.storage_preflight import preflight_storage

observed = preflight_storage(
    persistent_root,
    deployment_id=expected_deployment_id,
    storage_id=expected_storage_uuid,
)
initialize_registry(
    observed,
    expected_registry_uuid,
    authorize_empty=trusted_first_use_guard,
)
~~~

The variables and guard are supplied by independently trusted operator
composition; no default authority or runnable production initializer
is provided. The guard must establish genuine first use and quiescence
for the exact identities. A successful local probe is not that authority.
Never use an unconditional allow callback on established storage.
Follow [ADR-104 and the initialization contract](project-registry.md#explicit-first-use-initialization).
Repeated requests, existing evidence and partial state are rejected.
After interrupted creation, stop and reconcile rather than retry, delete
or regenerate identity. Restoration is separate.

Validate the new empty registry from an independently retained expectation:

~~~sh
noctis projects validate --storage-root "$STORAGE_ROOT" \
    --deployment-id "$DEPLOYMENT_ID" --storage-id "$STORAGE_ID" \
    --registry-id "$REGISTRY_ID" --expect-empty --format json
~~~

The shell variables represent independently selected operator values.
Do not use --expect-empty for an established nonempty registry. Use
independent expected UUID membership (including tombstones), or explicitly
limited --observed-only for live structural inspection. Backup validation
requires independent membership and a separately selected backup root.
See [registry validation](project-registry.md#registry-and-backup-validation).
See the [operator-controlled registry restoration drill](registry-restoration.md).
Actual cross-runner coordination, crash durability and operational backup
and cutover qualification remain outstanding.

## Configure deployment and project settings

Start with the maintained
[disabled minimal deployment example](deployment-v1.minimal.json).
The [multi-instance example](deployment-v1.multi.json) illustrates
separate installations, accounts, scanners and consumers with fictional
endpoints and credential references. It is not an executable configuration.
Both follow the [version-one deployment contract](deployment-configuration.md).
The example retention interval is illustrative, not an operational retention
default or permission to delete reports.

Set explicit storage and workspace roots, plugin search/exclusion paths,
execution limits and deny-by-default scope policy. Keep settings protected
and initially disabled. Select exact forge installation and account
identities and literal namespaces; include patterns select repositories
within those namespaces and exclusions take precedence. Empty inclusion
or consumer allowlists allow none. Inclusion flags, enabled settings and
instance selection do not independently grant authority.

The configured instance ID is distinct from the installed implementation
ID and the forge installation ID. Use independent endpoint and account
authorization, not repository names, to select credentials or destinations.
For reference settings consult the
[GitHub](github-client.md), [Gitea](gitea-client.md),
[MegaLinter](megalinter-configuration.md) and
[DefectDojo](defectdojo-configuration.md) contracts.
Nonempty integration settings require trusted implementation-specific
validation; generic JSON shape validation is insufficient.

Project overrides and bootstrap preferred-name mappings use their
[separate schemas and examples](project-configuration.md). A bootstrap
mapping requests a name; the registry remains authoritative. Project
settings can restrict participation and override permitted numeric
settings, not grant source access or reassign destination identity.
Keep central MegaLinter YAML operator-controlled, outside untrusted
source, report and workspace roots.

Inspect effective settings with the existing read-only command, from
the source checkout for this example:

~~~sh
noctis config show --config doc/deployment-v1.minimal.json
noctis config show --config doc/deployment-v1.minimal.json --workers 3
~~~

The standalone inspection command accepts empty integration settings only;
it rejects nonempty settings without trusted schema collaborators. Do not
strip required settings to make an operational configuration pass.
The [resolution contract](configuration-resolution.md) governs explicit
runtime overrides over environment, JSON and defaults, with project and
instance inheritance. Lists replace rather than append; absence differs
from false and empty, and null is invalid in core settings. Denials cannot
be permissively overridden. The inspection output is redacted and is
not a replay snapshot. Review actual effective policy before enabling work.

## Supply scoped credentials

Configure credential references, never credential values, in deployment
JSON. Use externally managed, dedicated read-only forge credentials and
appropriately restricted DefectDojo credentials. Bind only the exact
authorized operation's reference, with a fresh authorization and resolution
for every attempt. Scanners must receive neither forge nor consumer tokens.

The [credential contract](scoped-credentials.md) describes explicit
reference-to-variable mappings using the NOCTIS_SECRET_ namespace.
Do not put actual values in command arguments, JSON, repository URLs,
reports, logs or protected metadata snapshots. Do not rely on ambient
environment inheritance or Jenkins masking for isolation. Missing or
revoked credentials must fail closed without fallback.

The [preflight authority example](preflight-authority-v1.example.json)
illustrates independent protected implementation and probe metadata.
It names variables, not values. Review actual endpoint, scope, account
identity and credential selection independently. Jenkins scheduling and
binding interfaces are described in [Jenkins configuration](jenkins-configuration.md);
actual Jenkins execution is not qualified.

## Run phase-local preflight

Select discovery, scan or consume independently. For a selected configured
deployment with a valid enabled phase, use the following local check:

~~~sh
noctis preflight discovery --config "$CONFIG_PATH" \
    --storage-id "$STORAGE_ID" --registry-id "$REGISTRY_ID" \
    --authority "$AUTHORITY_PATH" --format json
~~~

The authority path is optional for offline empty integration settings;
it is required to compose trusted reference validation for nonempty
settings. Add --executable-path for each required independently trusted
canonical tool directory. The disabled minimal example intentionally
cannot pass a processing-phase readiness check. Do not enable a production
deployment solely to obtain a successful diagnostic.

Preflight checks the expected storage using disposable write probes,
selected capabilities and tools, registry integrity, and where applicable
the central scanner YAML path. Scan also needs a protected workspace.
Ordinary local checks do not contact endpoints or resolve credentials.
A nonzero status requires remediation; status zero means only the
selected checks passed. For exit codes and report fields see
[phase-aware preflight](local-preflight.md).

Only request --connectivity with explicit independent live authorization,
matching protected authority records, approved egress and an external
whole-command deadline. Probe success does not establish write permissions,
actual scanner isolation or ingestion compatibility. No live checks are
required to exercise this guide with synthetic fixtures.

## Offline walkthrough and current limits

From a reviewed source checkout run:

~~~sh
python -I -B tests/run_tests.py
~~~

The suite includes an operator walkthrough using a temporary provisioned
root, explicit synthetic first-use guard, independent registry identities,
the maintained minimal deployment example, inert synthetic plugin manifest,
and a fixture-only preflight configuration and authority. It checks the
documented CLI surfaces without contacting services or reading real
credentials. The separate installed-wheel smoke check requires its
local backend artifact. Record actual results for the selected revision;
the existence of a test is not evidence that it passed.

The intended MVP integrates GitHub.com and Gitea discovery, MegaLinter
security observations and DefectDojo consumption. Implemented components
do not establish an executable end-to-end operational pipeline. Live
compatibility, scanner isolation, shared storage, restoration and nightly
recovery remain subject to their separate acceptance and empirical
verification tasks. Independent discovery, scan and consume console commands are implemented;
see the [phase CLI guide](phase-cli.md) and [consumer CLI guide](consumer-cli.md).

SonarQube, GitLab, additional forge compatibility, alternate transports,
automatic installation, compression, dashboards, remediation and web UI
remain deferred under
[ADR-034](adr/ADR-034-define-initial-integration-scope-and-extension-policy.md).
