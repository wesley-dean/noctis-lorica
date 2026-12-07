# Noctis Lorica

Noctis Lorica is an extensible framework for automated repository discovery,
security observation, evidence preservation, and vulnerability reporting.
It is intended to coordinate portfolio-wide security scans without requiring
each repository to maintain its own scanner workflow or each operator to
manually provision every reporting project.

## Development status

Noctis is in project foundation development.  The initial Python distribution
is defined by [pyproject.toml](pyproject.toml) under
[ADR-037](doc/adr/ADR-037-establish-python-packaging-and-runtime-contract.md).
The distribution is `noctis-lorica`, the import namespace is
`noctis_lorica`, and the console entry point is `noctis`.  Help and version
reporting, independently authorized phases, complete-run and explicit phase resume commands are implemented.
Runtime-matrix verification, CI integration, and
deployment validation remain separate development tasks.  There is no
operational release.

## Installation from a local checkout

See the [operator installation and configuration guide](doc/operator-installation.md)
for trusted plugin installation, independent storage identity, explicit registry
initialization, configuration layers, scoped credentials and local preflight.

The initial Linux runtime contract is CPython 3.11 or newer, with CPython
3.11–3.14 targeted for validation under
[ADR-037](doc/adr/ADR-037-establish-python-packaging-and-runtime-contract.md).
Use a security-maintained interpreter with the standard `venv` module and
pip bootstrapping available (on Debian, install the appropriate Python venv
package if necessary).  This is a validation target, not a claim that every
runtime has passed.  The foundation package has no third-party runtime
dependencies and does not require Jenkins, Docker, or a custom application
image.

From a trusted source checkout, use a reviewed Python `build` frontend
installed in a separate development environment:

```bash
python -m build
python -m venv "$HOME/.venvs/noctis-lorica"
"$HOME/.venvs/noctis-lorica/bin/python" -m pip install \
  --no-index --no-deps dist/noctis_lorica-0.0.0.dev0-py3-none-any.whl
"$HOME/.venvs/noctis-lorica/bin/noctis" --help
"$HOME/.venvs/noctis-lorica/bin/noctis" --version
```

The build frontend prepares the exact backend specified in
[pyproject.toml](pyproject.toml); provisioning build dependencies may require
a trusted package index or local wheelhouse.  Install only the wheel for the
intended checkout and version (the filename above is the current development
version).  Do not install the unrelated public `noctis` distribution or
publish development artifacts.  No package-index publication channel is
established.

To uninstall from the dedicated environment:

```bash
"$HOME/.venvs/noctis-lorica/bin/python" -m pip uninstall noctis-lorica
```

The dedicated environment can then be removed if no longer needed.  Do not
remove a shared Python environment to uninstall this package.

## Available CLI options

After installing the package into an isolated environment, use:

```bash
noctis --help
noctis --version
```

Help (also available as `-h`) and version reporting write to standard output
and exit successfully.  The initial installed distribution reports version
`0.0.0.dev0`; version reporting reads installed package metadata rather than
a hardcoded CLI value.  Neither option requires configuration, credentials,
storage, Jenkins, or integration initialization.

Invoking `noctis` without arguments requires an explicit command
to standard error and exits with status 1.  Unknown options, abbreviated
options, and unimplemented commands are rejected by
the parser with a diagnostic on standard error and exit status 2.  There are
no operational command stubs that report success.

### Independent discovery and scan

Use `noctis discover --help` and `noctis scan --help` for independently
selected run, protected authority and issuer evidence inputs. See the
[phase CLI guide](doc/phase-cli.md) for new and pending discovery,
original-inventory scanning, required supervision and safe results.
Neither command implicitly executes another phase.

### Independent named consumer

Use `noctis consume --help` for the explicit original run, named consumer,
protected plan and authority selections. See the [consumer CLI guide](doc/consumer-cli.md)
for independent issuer records, operator controls, safe results, and exit statuses.
This command never invokes discovery, checkout or scanning. Live provider and
external storage qualification remain separate.

### Derived-run preparation

The [derived-run application boundary](doc/derived-run.md) prepares immutable
explicit replay or rescan provenance. Use `noctis replay --help` for
[explicit prepared replay](doc/replay.md) and `noctis rescan --help` for
[explicit prepared rescan](doc/rescan-cli.md).

### Complete application run

The [complete application run use case](doc/run-orchestration.md)
composes the three existing independently authorized phase runtimes
in dependency order. It requires independent downstream selections
and external supervision. Use `noctis run --help` or
`noctis resume --help`; see the [complete-run CLI guide](doc/run-cli.md)
for independent controller records and explicit original phase selection.

### Read-only run summaries

Use `noctis summary --help` for explicit original run and independently
protected expected-work selection. See the [summary CLI guide](doc/summary-cli.md)
for whole-run historical verification, display filters, and safe recovery
guidance. Completed inspection and historical processing success are distinct.

### Exit status and diagnostics

[ADR-038](doc/adr/ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md) establishes the initial contract:

| Status | Meaning |
| --- | --- |
| 0 | Requested information or required operation completed |
| 1 | Execution failed, incomplete work, or unavailable functionality |
| 2 | Invalid command-line arguments |
| 3 | Missing or invalid required configuration |

Errors use standard error and fixed operator-facing diagnostics rather than
raw argument values, exception messages, or tracebacks from ordinary handled
failures. Missing installed metadata prompts reinstallation; unexpected
failures prompt contacting the maintainer. Configuration and application
failure categories apply to the implemented independent phase operations. Status zero does not establish security posture; incomplete
required work is a failure regardless of finding severity. Discovery, scan,
consume, complete run, and explicit phase resume use this operational
exit convention. Jenkins must retain useful structured stdout and safe
stderr, then report FAILURE for any nonzero required execution result;
do not substitute UNSTABLE. Missing required storage configuration or
identity returns nonzero before work; no structured result is invented
when the evidence cannot be observed. Successful read-only historical
summary inspection has a separate exit contract and can describe a failed
run. See [operational exit status verification](doc/operational-exit-status.md).

## Initial scope

The minimum viable product (MVP) is a locally operated, independently usable
Python CLI with three separately executable processing phases:

1. **Discovery:** enumerate authorized GitHub.com and Gitea repositories across
   configured accounts and namespaces; reconcile a persistent UUID-based
   project registry and generate editable default project configuration.
2. **Scanning:** analyze eligible exact source revisions using MegaLinter's
   security flavor and centrally managed scanner configuration; preserve the
   entire original `megalinter-reports` directory and publish separate
   provenance and integrity manifests.
3. **Consumption:** deliver validated individual analyzer SARIF reports to
   stable DefectDojo Product, Engagement, and Test associations; retain
   checkpoints and reconcile uncertain destination outcomes.

These phases exchange durable run-specific inputs and results.  Independent
valid work should continue when localized failures occur; incomplete required
work must still produce a failed operational result.  Jenkins remains the initial external orchestration integration.
[ADR-169](doc/adr/ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md) narrows the first deployment to one protected,
operator-assisted runner, independently authorized phases, and a minimal
Jenkins pipeline.  Unattended scheduling, autonomous credential delivery,
distributed runners, automatic retention, multi-tenant qualification and
automated release infrastructure are deferred.  Retain evidence and actual
security controls; demonstrate application viability and Jenkins integration
separately.  Noctis must operate independently of Jenkins.

The application will use operator-managed persistent filesystem storage,
layered JSON configuration, externally managed credential references, and
operator-installed, runtime-discovered executable plugins.  Ordinary testing
must be deterministic and independent of live integrations.

Noctis coordinates security observations.  It does not itself analyze source,
guarantee security, replace DefectDojo's human triage, or automatically remediate
findings.  Findings alone are not operational failures.  SonarQube, GitLab,
additional reference integrations, compression, alternate storage transports,
custom Noctis containers, dashboards, and a web UI are deferred.  Configurable
endpoints do not establish compatibility with untested forge implementations.
See [ADR-034](doc/adr/ADR-034-define-initial-integration-scope-and-extension-policy.md)
for the reference integration boundary and [ADR-169](doc/adr/ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
for the bounded initial delivery and acceptance gates.

## Intended source organization

[ADR-002](doc/adr/ADR-002-adopt-python-as-the-primary-implementation-language.md)
selects Python for the core.
[ADR-003](doc/adr/ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
establishes clean architecture with a small plugin-based microkernel.
The intended responsibilities are:

- Domain and application: invariants, use cases, and application-owned ports.
- Infrastructure: concrete persistence, credential resolution, and process
  execution.
- Composition root and CLI: wire implementations, parse arguments, and expose
  application operations without embedding product-specific integration logic.
- Plugins: independently executable forge, scanner, and consumer
  implementations using versioned, language-independent contracts.
- Tests: offline fixtures, fakes, and synthetic plugins; controlled live
  compatibility checks remain separately authorized.

These are architectural responsibilities rather than a complete directory
tree or public API.  ADR-037 establishes the `src/noctis_lorica/` layout,
Setuptools build backend, CPython 3.11 minimum, and standard-library-first
dependency policy.  The initial Linux validation matrix is CPython
3.11–3.14; actual support remains subject to verification.
Do not create empty modules solely to mirror this description.

## Plugin manifest contract

[ADR-039](doc/adr/ADR-039-establish-version-one-plugin-manifest-contract.md) and the
[version-one manifest contract](doc/plugin-manifest.md) define the initial
inert metadata schema, example, and standard-library validator. Manifest
validation is available in the source package; plugin invocation is not implemented.
A valid manifest does not establish trusted installation or executable
compatibility.

## Trusted plugin discovery

[ADR-040](doc/adr/ADR-040-establish-trusted-plugin-filesystem-discovery.md) and the
[discovery contract](doc/plugin-discovery.md) define the initial Linux
filesystem adapter for explicitly authorized roots. The adapter validates
inert manifests and executable paths without invoking installed software.
Configuration resolution remains a separate task.

## Plugin registry

[ADR-041](doc/adr/ADR-041-establish-plugin-registry-and-instance-selection.md) and the
[registry contract](doc/plugin-registry.md) define immutable installed
registrations, explicit configured-instance bindings, and a read-only
selection port. Registry inventory includes unconfigured implementations;
selection requires declared compatibility and grants no execution authority.
Configuration resolution and invocation remain separate.

## CLI plugin inventory

[ADR-042](doc/adr/ADR-042-establish-read-only-plugin-inventory-cli.md) and the
[inventory command documentation](doc/plugin-inventory.md) describe the
read-only `noctis plugins list` command, which inspects explicit trusted
roots in text or versioned JSON format without executing plugins. Supply
at least one `--plugin-root` and all known `--exclude-root` paths.
Operational processing phases and deployment configuration remain separate.

## Common executable plugin protocol

[ADR-043](doc/adr/ADR-043-establish-common-executable-plugin-protocol.md) and the
[protocol specification](doc/plugin-protocol.md) define the version-one
JSON request and response envelopes, correlation, outcomes, and limits.
Pure common-envelope validation is available; capability-specific contracts,
credential scoping, and subprocess invocation remain separate tasks.

## Forge capability contracts

[ADR-044](doc/adr/ADR-044-establish-forge-discovery-and-checkout-contracts.md) and the
[forge protocol specification](doc/forge-protocol.md) define discovery,
revision resolution, and exact-revision checkout payloads. Pure validation
and synthetic examples are available; actual forge integrations, credential
scoping, and checkout execution are governed by their respective implementation decisions.

## Scanner and consumer capability contracts

[ADR-045](doc/adr/ADR-045-establish-scanner-and-consumer-capability-contracts.md) and the
[observation protocol specification](doc/observation-protocol.md) define
scanner coverage, artifact references, SARIF consumer bindings and outcomes.
Pure validators and synthetic examples are available; actual integration,
trusted preservation and subprocess execution remain separate tasks.

## Deployment configuration schema

[ADR-046](doc/adr/ADR-046-establish-version-one-deployment-configuration-schema.md) and the
[deployment configuration contract](doc/deployment-configuration.md)
define the initial versioned schema and synthetic examples. Pure decoded
validation and explicit read-only file loading are available. [ADR-051](doc/adr/ADR-051-establish-bounded-deployment-configuration-loading.md) governs the
file boundary and relative core path resolution. Effective configuration
and concrete credential resolution remain separate tasks.

## Project settings and bootstrap mappings

[ADR-052](doc/adr/ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md) and the
[project configuration contract](doc/project-configuration.md) define
version-one UUID-keyed overrides and installation-scoped native-ID preferred
name mappings. Pure validation is available; registry initialization, name
allocation, effective resolution and file generation remain separate tasks.
Central scanner configuration remains deployment-controlled.

## Layered configuration resolution

[ADR-053](doc/adr/ADR-053-establish-layered-configuration-resolution.md) and the
[resolution contract](doc/configuration-resolution.md) define explicit
numeric precedence, inherited defaults and monotonic deny restrictions.
Pure resolution, read-only redacted configuration inspection, and protected
canonical snapshot serialization are available. See
[ADR-054](doc/adr/ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md) and the
[inspection contract](doc/configuration-inspection.md). The standalone CLI
requires empty integration settings until trusted production schemas are
composed; run persistence remains separate.

## Persistent storage preflight

[ADR-055](doc/adr/ADR-055-establish-persistent-root-identity-and-local-preflight.md) and the
[storage contract](doc/storage.md) establish an independently expected
storage identity and local filesystem probes. Missing or incorrect roots
fail without fallback or registry initialization. [ADR-056](doc/adr/ADR-056-establish-atomic-mutable-filesystem-record-publication.md) adds bounded mutable record publication with
explicit indeterminate failure semantics. Shared-storage readiness,
coordination and phase-aware composition remain separate.

## Phase-aware local preflight

[ADR-059](doc/adr/ADR-059-establish-phase-aware-local-preflight.md) and the
[local preflight contract](doc/local-preflight.md) compose configuration,
local storage and phase-specific installation/dependency checks without
credential lookup. [ADR-088](doc/adr/ADR-088-establish-phase-local-registry-and-connectivity-preflight.md) adds expected registry integrity, trusted central scanner YAML path checks and explicitly opted-in phase-local read-only connectivity. [ADR-089](doc/adr/ADR-089-establish-preflight-cli-and-independent-operator-authority.md) exposes the operator CLI with text/JSON diagnostics and independent authorization for optional connectivity. See the [preflight command](doc/local-preflight.md#operator-cli).

## Scoped credential boundary

[ADR-057](doc/adr/ADR-057-establish-explicit-environment-credential-bindings.md) adds the explicit environment-backed
provider for per-attempt grants, with a reserved variable namespace and
no ambient fallback or value cache. See the
[credential contract](doc/scoped-credentials.md) for composition.

[ADR-047](doc/adr/ADR-047-establish-scoped-credential-provider-and-child-environment.md) and the
[credential interface](doc/scoped-credentials.md) define the injected
provider, exact operation grants and explicit child environment builder.
Concrete provider integration and process execution remain separate tasks.

## Bounded plugin process invocation

[ADR-048](doc/adr/ADR-048-establish-bounded-plugin-subprocess-invocation.md) and the
[process adapter guide](doc/plugin-invocation.md) document direct Linux
execution, bounded concurrent transport, scoped environments and cleanup.
Synthetic process tests are available; operational orchestration and
run-scoped executable identity remain separate.

## Offline plugin conformance

The [conformance fixture guide](doc/plugin-conformance.md) describes how
plugin developers can exercise trusted synthetic executable installations
through the actual discovery, registry and bounded process adapter, without
real credentials or live integrations.

## Plugin failure diagnostics

[ADR-049](doc/adr/ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md) and the
[diagnostic guide](doc/plugin-diagnostics.md) establish normalized failure
categories, safe optional context and explicit attempt outcomes without
automatic fallback or retry.

## Run-scoped plugin identity

[ADR-050](doc/adr/ADR-050-establish-run-scoped-plugin-content-identity.md) and the
[identity guide](doc/plugin-identity.md) define explicit run resolution,
protected content fingerprints, resume comparison and prelaunch identity
verification. Installation provenance and update isolation remain operator
responsibilities.

## Project registry domain records

[ADR-060](doc/adr/ADR-060-establish-version-one-project-registry-domain-records.md) and the
[registry domain contract](doc/project-registry.md) define immutable
version-one identity records, scoped bindings and historical reservations.
Pure decoded-record and complete-snapshot validation are available.
[ADR-061](doc/adr/ADR-061-establish-read-only-json-project-registry.md) adds bounded read-only persistent registry validation and lookup.
Initialization, coordinated mutation and operational authorization remain separate.

[ADR-062](doc/adr/ADR-062-establish-explicit-preferred-name-resolution.md) adds pure preferred-name resolution
with explicit conflicts and separate bootstrap drift and UUID-specific
reconciliation requests.  No name allocation or mutation is performed.

[ADR-063](doc/adr/ADR-063-establish-deterministic-project-name-candidates.md) adds deterministic automatic name candidates
and first-free numeric suffix selection.  Explicit requests are never
silently suffixed; coordinated assignment remains separate.

[ADR-064](doc/adr/ADR-064-establish-read-only-project-inspection-commands.md) adds read-only
projects list and projects show commands with explicit expected storage
and registry identities.  Inspect current and historical associations
without running a write probe or contacting integrations.  See
[registry inspection](doc/project-registry.md#registry-inspection-commands).

[ADR-065](doc/adr/ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md) adds configured-root
project path lookup and redacted effective project settings inspection.
See [project paths and effective settings](doc/project-registry.md#project-paths-and-effective-settings).

[ADR-066](doc/adr/ADR-066-establish-descriptor-owned-filesystem-coordination.md) adds an exclusive
filesystem coordination primitive. Local multiprocess contention and owner
death are tested; the actual shared-storage deployment remains unverified.
See [shared coordination](doc/storage.md#shared-coordination).

[ADR-067](doc/adr/ADR-067-establish-coordinated-single-record-registry-mutation.md) adds coordinated single-record
registry mutation with immutable identity and reservation protection.
See [registry mutation](doc/project-registry.md#coordinated-registry-record-mutation).
Explicit initialization and operational registration remain separate.

[ADR-068](doc/adr/ADR-068-establish-audited-project-lifecycle-transitions.md) adds explicitly authorized
lifecycle transitions with atomic state and history publication.
Version-one records remain readable; actual transitions introduce
version-two records.  See [audited lifecycle transitions](doc/project-registry.md#audited-lifecycle-transitions).

[ADR-069](doc/adr/ADR-069-establish-historical-reservation-queries.md) adds
[historical reservation queries](doc/project-registry.md#historical-reservation-queries)
across current and retired identities and names, including tombstones.
Report evidence expiry does not reclaim those reservations.

[ADR-070](doc/adr/ADR-070-establish-local-project-lifecycle-administration.md) adds local administrative
archive, restore and logical-delete commands, with target-bound deletion
confirmation and guarded audit history.  See
[local lifecycle administration](doc/project-registry.md#local-lifecycle-administration).

Typed forge configuration and exact account-scope selection reuse the existing
version-one deployment validator. See the [forge configuration contract](doc/deployment-configuration.md#typed-forge-configuration-and-explicit-scope).

The [repository source policy](doc/deployment-configuration.md#repository-source-policy)
checks exact account and namespace scope, whole-path globs and eligibility
flags. Operational authorization and live observation remain separate.

[Authorized source metadata reconciliation](doc/project-registry.md#authorized-source-metadata-reconciliation)
refreshes current source names without changing project identity or destination
associations. URLs and branches remain transient.

The [current project work eligibility guard](doc/project-registry.md#current-project-work-eligibility)
checks current lifecycle and policy before consequential work; operational
phase integration remains separate.

[Explicit audited source binding migration](doc/project-registry.md#explicit-audited-source-binding-migration)
retains old bindings and audit history under coordinated publication.

The [GitHub read-only REST client](doc/github-client.md) provides a bounded
reference adapter transport with explicit account identity and verified TLS.
Normalized discovery and live integration remain separate.

The [GitHub discovery and revision adapter](doc/github-forge.md) provides
an operator-installable reference executable with normalized observations.
Operational dispatch and exact checkout are implemented separately; live validation remains outstanding.

The [Gitea read-only REST client](doc/gitea-client.md) shares adapter-local
HTTPS safeguards with GitHub and implements Gitea-specific bounded pagination.
Normalized Gitea discovery and live validation remain separate.

The [Gitea discovery and revision adapter](doc/gitea-forge.md) emits the
same normalized wire shape as GitHub, with Gitea-specific empty metadata
and revision handling. Operational dispatch and live validation remain separate.

[Multi-forge discovery dispatch](doc/discovery-dispatch.md) composes the
runtime plugin registry and scoped credential boundary without vendor-specific
selection. Durable inventory and operational acceptance remain separate.

Discovery dispatch applies [repository restrictions and retention checks](doc/discovery-dispatch.md)
before returning candidate inventory, recording aggregate exclusion reasons
without rejected repository metadata.

[Discovery consolidation](doc/discovery-dispatch.md#consolidating-admitted-observations)
groups consistent admitted observations by stable source identity without
selecting credentials or persisting inventory.

[Checkout access selection](doc/discovery-dispatch.md#selecting-authorized-checkout-access)
uses current account preference and independently authorized admitted
references without resolving credentials.

[Discovery coverage](doc/discovery-dispatch.md#account-and-namespace-coverage)
accounts for expected scopes and negotiated repository-list page evidence.

[Exact source checkout](doc/checkout.md) retrieves and verifies the
recorded immutable commit in a private temporary workspace.

The [DefectDojo consumer configuration](doc/defectdojo-configuration.md)
validates reference integration settings without accessing credentials or
contacting the service. Actual HTTP and installed API validation remain separate.

The [scoped DefectDojo HTTP client](doc/defectdojo-client.md) adds bounded
GET and JSON POST transport with explicit scope and conservative outcomes.
Installed-version compatibility remains unverified.

## Documentation and governing authority

- [Agent instructions](AGENTS.md) and [contribution policy](CONTRIBUTING.md).
- [Architecture decision inventory](doc/adr/README.md) and
  [decision summaries](doc/decisions.md).  Accepted ADRs govern implementation.
- [ADR template](doc/adr/templates/template.md); `.adr-dir` identifies the
  ADR directory.
- [Historical architecture handoff](doc/noctis-securitas-architecture-handoff.md).
  This preserves the earlier Noctis Securitas planning history; accepted ADRs
  supersede historical proposals where they differ.
- [Adopted coding standards](doc/standards/) and
  [recorded release provenance](.codingstandardrc).

The repository adopts released standards from
[wesley-dean/coding_standards](https://github.com/wesley-dean/coding_standards).
The current recorded release is `coding_standards@v3.2.2`.  The recorded
archive SHA-256 matches the digest published for the
[v3.2.2 release asset](https://github.com/wesley-dean/coding_standards/releases/tag/v3.2.2).
This comparison establishes consistency of the recorded and published digest,
rather than an independent recomputation from downloaded archive bytes.
Do not edit the imported snapshot locally.  Applicable standards govern unless
refined by accepted local decisions; language-specific requirements apply to
maintained content in that language.

## Development workflow

The repository explicitly enables
[three-phase development governance](doc/standards/general/three-phase-development-governance.md)
under [ADR-001](doc/adr/ADR-001-adopt-shared-coding-standards.md).
Features are milestones.  The human Product Owner approves stories for
technical planning; the human Technical Architect approves technical tasks
for implementation.  Each issue's own `approved` label is authoritative.
An approved story does not approve its tasks.

- Select approved, actionable technical tasks according to priority, age,
  dependencies, and the
  [development workflow standard](doc/standards/general/development-workflow-governance.md).
- Record `in-progress` when starting work.  Use one reviewable PR per task,
  based on the merged integration branch; propose further decomposition when
  necessary.
- Assign stories and tasks to their feature milestone; exclude PRs.
- Use non-closing issue references until the applicable Definition of Done
  is satisfied.  Story acceptance requires independently verified acceptance
  criteria.
- Open PRs as drafts, mark them Ready after author-side verification and the
  final planned commit, and enable squash auto-merge only when required gates
  remain enforced.  Human review remains mandatory.

Use [Conventional Commits](doc/standards/general/conventional-commit-release-governance.md)
for PR titles and the final squash commit.  The inherited
[versioning workflow](.github/workflows/semver.yml) uses
`bitshifted/git-auto-semver` and publishes GitHub releases.  Patch-level changes
include documentation, fixes, and maintenance; backward-compatible features
request a minor increment, and breaking changes require explicit
classification.  A GitHub release alone does not establish that a Python
distribution has been built, installed, or validated.

## Offline unit testing

From the repository root, using CPython 3.11 or newer, run:

```bash
python -I -B tests/run_tests.py
```

This is the canonical required source-level unit-test command.  It uses the
standard library and the checked-out source, without installing the package
or build dependencies.  The runner discovers `test_*.py` modules in
`tests/unit/` and returns zero only when tests are discovered and pass.
Pass `--timings` to the same command for monotonic individual test durations
and per-class sums. These include each case's setup, body, teardown, and
cleanups, but not class/module fixtures outside individual cases. The normal
suite elapsed time remains authoritative for total execution time. Timing
output does not select, retry, skip, or change the pass/fail behavior of tests.
CI enables this diagnostic option.
Isolated interpreter mode prevents ambient PYTHONPATH and user-site packages
from determining the source under test; bytecode writing is disabled.

Ordinary tests use controlled fakes and temporary directories.  Process-level
CLI tests use synthetic distribution metadata and a restricted child
environment; they do not establish installed-wheel compatibility.  No
credentials, Docker, live forge, scanner, or DefectDojo are required.  The
suite does not itself enforce operating-system network isolation.  Live
integration tests, when introduced, must reside outside `tests/unit/` and
require separate, explicit opt-in and authorized environments.

The [offline unit-test workflow](.github/workflows/unit-tests.yml) invokes the
same runner on Ubuntu 24.04 across CPython 3.11, 3.12, 3.13, and 3.14,
with three deterministic module-aligned partitions per version. The
unsharded command above still runs every test locally. CI invokes
`python -I -B tests/run_tests.py --timings --shard N` for N = 1, 2, 3.
Job names follow `test-unit-python-VERSION-shard-N`. Each job reports the
resolved interpreter, complete partition identity/counts, individual timings,
and its own test failure status. All three shards must be executed to cover
the complete suite on that interpreter. See [test performance](doc/test-performance.md)
for the measured baseline, partition policy and verification.  The workflow runs on pull requests targeting `main`, pushes to
`main`, and manual dispatch.  It checks out the event revision (normally the
synthetic merge revision for pull requests), not a separately selected head
revision.  The existing aggregate check gate remains governed separately; cancellation
is not evidence that a required shard passed.

The workflow uses read-only repository access, does not persist checkout
credentials, and does not inject application credentials or install package
or build dependencies.  Runner setup and interpreter provisioning may use
the network; the unit suite requires no network services.  This is not an
OS-level network sandbox or installed-wheel compatibility matrix.

### Clean-install artifact smoke test

The separate, opt-in [artifact smoke test](tests/smoke_install.py) requires a
trusted local wheel for the exact Setuptools version in `pyproject.toml`.
Obtain that wheel before disconnecting the network.  For the current pin:

```bash
wheelhouse="$(mktemp -d)"
python -m pip download --only-binary=:all: --no-deps \
  --dest "$wheelhouse" 'setuptools==84.2.1'
sha256sum "$wheelhouse"/*.whl
```

Compare the downloaded backend digest with the reviewed release metadata
before executing the wheel.  The version in the example must match the
current build requirement.  After preparation, run from the checkout:

```bash
python -I -B tests/smoke_install.py \
  "$wheelhouse/setuptools-84.2.1-py3-none-any.whl"
```

The test stages the current packaging inputs in a temporary directory,
installs the exact supplied backend into a fresh build environment, builds
a wheel with pip, and installs it without index access or dependencies into
a separate fresh environment.  It exercises the actual installed console
command and metadata outside the source tree, checks dependency consistency,
and reports the backend and artifact digests.  No build frontend beyond pip
is needed for this smoke test.  Temporary artifacts and both environments
are removed automatically.  The supplied wheelhouse remains caller-owned.

The smoke test checks the current wheel installation contract, not a source
distribution build or release publication.  It uses explicit local inputs,
no package-index access and a credential-free child environment, but is not
an operating-system network sandbox.  Run it in a network-denied environment
when verifying network isolation.  Do not run it against untrusted source or
build dependencies.

## Current CI and release readiness

The following describes workflow definitions in the repository at the initial
foundation baseline.  It does not establish that a workflow is enabled in
GitHub, that a check has run, or that its results passed.

| Workflow | Current configured purpose |
| --- | --- |
| [MegaLinter](.github/workflows/megalinter.yml) | Security-flavor analysis on PRs and manual dispatch; automatic fixes disabled |
| [CodeQL](.github/workflows/codeql.yml) | GitHub Actions analysis; Python analysis is not configured yet |
| [Offline unit tests](.github/workflows/unit-tests.yml) | Canonical source-level suite across CPython 3.11–3.14 on Linux |
| [CI check gate](.github/workflows/ci-gate.yml) | Optional-presence aggregation of observed standardized PR-head checks |
| [Scorecard](.github/workflows/scorecard.yml) | Supply-chain analysis on main pushes, schedule, and manual dispatch |
| [Versioning](.github/workflows/semver.yml) | Semantic version calculation and GitHub release creation |
| [Stale issues and PRs](.github/workflows/stale_issues.yml) | Scheduled stale handling; automatic issue staling and closure disabled |

The [MegaLinter configuration](.mega-linter.yml) currently disables
DevSkim, Dustilock, OSV-Scanner, Grype, Semgrep, Checkov, Proselint, JSCPD,
Bash executable checks, and Lychee.  It excludes report directories, Git
metadata, site output, and tests; ignores Git-ignored files; limits validation
to changed files; and sets `DISABLE_ERRORS: true`.  SARIF reporting is
configured.  These development accommodations are not full security coverage
or a blocking quality gate.  Under
[ADR-036](doc/adr/ADR-036-establish-external-tool-and-dependency-version-management.md),
revisit them before operational release, validate actual scanner and tool
versions, and establish appropriate release checks.

As inspected on December 3, 2026, the active main rulesets required signed
commits, a pull request, at least one approving review, code-owner approval,
and approval of the most recent reviewable push; stale reviews are dismissed.
Deletion and non-fast-forward updates are restricted.  The required status
check list in the inspected ruleset is empty.  Repository merge settings
permit squash merges and auto-merge and disable merge commits and rebase
merges.  Verify live settings before each handoff; this document is a baseline
record rather than a substitute for branch protection.

The canonical offline test command, unit-test CI, and aggregate
[check-gate workflow](.github/workflows/ci-gate.yml) are implemented.
The gate emits the `test-gate` job on pull requests targeting `main`.
It polls the PR head SHA with read-only Checks API access, excludes its own
job, and uses the combined expression in the
[check-gate standard](doc/standards/general/github-actions-check-gate-standard.md):

```regex
^(test|e2e|end-to-end|integration|lint|security|build|compat)(-.+)?$
```

The initial matrix check names and their PR-head attachment were observed in
[PR #240](https://github.com/wesley-dean/noctis-lorica/pull/240).
The gate accepts observed conclusions `success`, `skipped`, and `cancelled`
and explicitly permits zero matches.  Its 15-minute job timeout bounds
polling.  The gate can succeed before additional checks appear and does not
prove all expected checks were present or executed.  The action does not
deduplicate matching names returned by the API; rerun behavior depends on
which check runs GitHub returns.  Reevaluate the observed ref and names when
adding other check families, fork support, or merge-queue workflows.

Existing `Analyze (actions)`, `CodeQL`, and `MegaLinter` check names are
outside the gate's name taxonomy.  Preserve separately required checks and
human review; the aggregate is not evidence of mandatory security coverage
or a complete test inventory.  No live ruleset changes are made by adding
the workflow.  After observing the actual `test-gate` result on a PR and
confirming its branch-protection context, the repository owner may separately
configure it as a required check on `main`.  Require individual test checks
separately if their presence and completion are mandatory.  The aggregate
alone does not enforce that policy.

Follow [ADR-035](doc/adr/ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
for offline verification and controlled live proofs of concept.  Release
readiness requires evidence of installation, compatibility, security
boundaries, observation integrity, recovery, and end-to-end behavior;
architectural acceptance, passing mocks, and successful CI alone do not
establish these properties.

## License and contributions

This project uses the Creative Commons CC0 1.0 Universal public domain
dedication; see [LICENSE](LICENSE).  Contributions are welcome under the
[contribution policy](CONTRIBUTING.md) and
[code of conduct](CODE_OF_CONDUCT.md).

## Authors

- Wes Dean

## Scan generation manifest

[ADR-090](doc/adr/ADR-090-establish-version-one-scan-generation-manifest.md) defines the separate version-one
[scan manifest contract](doc/scan-manifest.md), including exact provenance,
coverage, explicit unknown intelligence and the declared complete original
report tree. Actual inventory verification and publication remain separate.

## Durable run headers

[ADR-091](doc/adr/ADR-091-establish-immutable-durable-run-headers.md) defines the
[immutable run header](doc/run-header.md) and coordinated local reservation
of original resolved inputs. Checkpoint recovery and shared-storage
qualification remain separate.

## Durable operation checkpoints

[ADR-092](doc/adr/ADR-092-establish-durable-operation-checkpoint-transitions.md) defines
[operation checkpoints](doc/checkpoints.md), attempt history and coordinated
compare-and-swap persistence. Remote completion and recovery remain separate.

## Durable remote operation intent

[ADR-093](doc/adr/ADR-093-establish-durable-remote-operation-intent.md) defines the
[remote operation wrapper](doc/remote-operation.md), which preserves intent
and ambiguity across consumer mutations. Actual remote semantics, ordering
and reconciliation remain separately governed.

## Destination stream ordering

[ADR-094](doc/adr/ADR-094-establish-durable-generation-and-destination-stream-ordering.md) defines
[durable generation ordering](doc/stream-order.md) and cross-run stream
admission before mutation. Historical override and remote reconciliation
remain separate.

## MegaLinter reference configuration

[ADR-095](doc/adr/ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md) defines the
[reference scanner configuration](doc/megalinter-configuration.md),
central YAML observation and bounded isolation policy. Actual runtime
identity and enforcement remain separate.

## Scanner runtime identity

[ADR-096](doc/adr/ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md) defines
[pre-execution image and central YAML identity](doc/megalinter-identity.md).
Actual scanner execution and empirical qualification remain separate.

## Reference MegaLinter executable

[ADR-097](doc/adr/ADR-097-establish-raw-megalinter-executable-boundary.md) defines the
[raw scanner adapter](doc/megalinter-scanner.md), with pinned local image
execution and explicit process/cleanup evidence. [ADR-106](doc/adr/ADR-106-establish-empirical-megalinter-coverage-classification.md)
adds bounded analyzer coverage using the original empirical controls;
other native semantics remain unqualified.

## Verbatim report staging

[ADR-098](doc/adr/ADR-098-establish-descriptor-relative-verbatim-report-staging.md) defines
[complete original-tree staging](doc/report-staging.md). Inventory
verification and atomic publication remain separate.

## Bounded local scan workers

[ADR-099](doc/adr/ADR-099-establish-bounded-local-scan-worker-admission.md) defines
[bounded worker admission and private workspaces](doc/scan-workers.md).
Integrated durable dispatch and cross-runner scheduling remain separate.

## Processing continuation policy

[ADR-100](doc/adr/ADR-100-establish-pure-processing-continuation-policy.md) defines the
[pure processing outcome and continuation policy](doc/continuation.md).
Actual dependency scheduling, durable aggregation and notification remain separate.

## Required-work operational aggregation

[ADR-101](doc/adr/ADR-101-establish-required-work-operational-aggregation.md) defines
[pure required-work aggregation](doc/outcome-aggregation.md).
Durable summaries, executable exit translation and integration remain separate.

## Jenkins deployment configuration

[ADR-102](doc/adr/ADR-102-establish-jenkins-deployment-configuration-boundary.md) defines the
[external orchestration configuration](doc/jenkins-configuration.md).
The versioned example is disabled; no live Jenkins jobs or operational
phase commands are provided by this contract.

[ADR-103](doc/adr/ADR-103-establish-scoped-jenkins-credential-binding.md) adds a
[scoped Jenkins credential binding helper](jenkins/scoped-credentials.groovy).
Actual phase wiring and live Jenkins validation remain separate.

## Explicit registry initialization

[ADR-104](doc/adr/ADR-104-establish-explicit-first-use-registry-initialization.md) establishes independently authorized first-use
registry creation under the registry lock. See the
[initialization contract](doc/project-registry.md#explicit-first-use-initialization).
Existing or ambiguous state is rejected; interrupted creation requires
reconciliation. No initialization CLI or shared-storage qualification is
introduced.

## Registry and backup validation

[ADR-105](doc/adr/ADR-105-establish-read-only-registry-and-backup-validation.md) adds the read-only
`noctis projects validate` command. Backup validation requires independent
expected identities and exact UUID membership. Live structural-only
validation is explicitly limited to observed records. See the
[validation contract](doc/project-registry.md#registry-and-backup-validation).

## Historical generation inspection

[ADR-118](doc/adr/ADR-118-establish-read-only-historical-generation-inspection.md) adds [read-only historical inspection](doc/generation-inspection.md). List exact project/run candidates, show guarded declared provenance, and verify complete original evidence using an independently retained canonical manifest digest. No operational processing or write preflight is performed.

## Exact-revision scan use case

[ADR-120](doc/adr/ADR-120-establish-exact-revision-scan-composition.md) establishes [single-attempt scan composition](doc/exact-scan.md) with current guarded checkout and scan authority, original pinned runtime and isolated worker-owned workspace. Durable portfolio publication and orchestration remain separate.

## Managed scan checkpoint evidence

[ADR-121](doc/adr/ADR-121-establish-version-two-scan-checkpoint-evidence.md) establishes [version-two scan checkpoints](doc/scan-checkpoint.md) with a prepared manifest digest, durable per-attempt analyzer evidence and conservative uncertain publication recovery. Existing version-one records remain readable.

## Single-generation managed scan

[ADR-122](doc/adr/ADR-122-establish-single-generation-managed-scan-composition.md) establishes [single-generation scan composition](doc/managed-scan.md) with durable intent and prepared manifest digest before execution and publication respectively, independent terminal verification, and conservative failure disposition.

## Managed scan portfolio

[ADR-123](doc/adr/ADR-123-establish-bounded-managed-scan-portfolio-integration.md) establishes [bounded portfolio integration](doc/scan-portfolio.md) with independent continuation, exact managed checkpoint references and explicit missing required work.
