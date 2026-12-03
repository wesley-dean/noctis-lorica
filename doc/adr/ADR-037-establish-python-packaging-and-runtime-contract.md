# ADR-037: Establish Python Packaging and Runtime Contract

Date: 2026-12-03

## Status

Accepted

## Intent and Documentation Posture

This decision refines ADR-002, ADR-003, ADR-006, and ADR-036 for the initial
package.  Acceptance occurs through review and merge of this ADR.  Package
implementation and supported-runtime verification are separate tasks.

## Context

Noctis needs an installable Python CLI which operates without Jenkins, a
custom application container, or application-specific third-party dependencies
at the foundation stage.  The existing repository versioning workflow derives
GitHub release tags from Conventional Commit history, but does not yet build
or distribute a Python package.  The deployment environment may include
Debian 12 runners, which provide Python 3.11.  Newer runtimes may be available
on other runners.  No actual Noctis package currently exists.

## Decision Drivers

- Preserve compatibility with a maintained, readily available runtime.
- Make installation, package discovery, executable identity, and version
  metadata inspectable without requiring a live forge or external service.
- Minimize build and runtime dependencies and preserve reviewed release
  classification and supply-chain governance.
- Keep architectural boundaries explicit without speculative scaffolding.

## Decision

### Runtime and support

Require CPython 3.11 or newer (`requires-python = ">=3.11"`).  Initially
target CPython 3.11, 3.12, 3.13, and 3.14 on Linux for validation; the target
matrix is not a claim of tested support.  Python 3.15 and newer are not
excluded by metadata, but are outside the initial validated support matrix.
Do not use features unavailable in Python 3.11.  Use a security-maintained
patch level from the runtime vendor and reevaluate the minimum before
upstream Python 3.11 security support ends in October 2027, or sooner if
deployment security or dependencies require it.  Do not claim support for
other interpreters or operating systems until verified.

### Distribution and installation

Use distribution name `noctis-lorica`, import package `noctis_lorica`, and
console entry point `noctis`.  These are local project identities; no
package-index namespace reservation is asserted.  Use a dedicated virtual
environment or isolated application installation so unrelated distributions
and commands do not overwrite the executable.  Do not install the unrelated
PyPI distribution named `noctis`.  Verify command resolution and installed
distribution metadata in the clean-install test.  Before public publication,
verify name ownership and availability and reconsider any conflicting identity
under review.  No public publication channel is selected.

Use PEP 517/518 build metadata and PEP 621 project metadata in
`pyproject.toml`, with `setuptools.build_meta` as the build backend.
Use an exact reviewed Setuptools build requirement; 82.0.1 is the initial
candidate demonstrated in the packaging probe.  Verify the selected release
and applicable supply-chain evidence before implementation, and track updates
through Renovate and normal review.  Build a source distribution and a
pure-Python wheel, and validate installation of the wheel in a fresh
environment from outside the source tree.  Use standard frontends such as
pip or build, not direct invocation of setup.py.  Build-time dependencies
are distinct from runtime dependencies.

### Version source

Use the static PEP 440 `[project].version` value in `pyproject.toml` as
the single authoritative package version.  The initial implementation may
use the development-only version `0.0.0.dev0`; do not publish that version
or treat distinct development builds as immutable releases.  Retrieve the
installed version with `importlib.metadata.version("noctis-lorica")`;
do not duplicate a handwritten runtime version string or derive it from
the working directory.  Build metadata and CLI version output must agree.

The existing Conventional Commit and GitHub tag workflow continues to govern
repository release classification.  It does not automatically synchronize
static Python package metadata.  Before distributing a release artifact,
establish a reviewed release process that sets the package version to the
approved release version, verifies that the source revision and tag match
that version, and records artifact digests.  Fail release validation on
mismatch; never silently label a package with a different release version.
Do not change the release workflow as part of this decision or the minimal
package task.  GitHub releases produced meanwhile are repository releases,
not evidence of Python package distribution readiness.

### Source organization

Use a src layout: `src/noctis_lorica/` contains importable application
code; `tests/` contains repository tests and fixtures outside the import
package.  Configure discovery to package only the intended namespace.
The console entry point will target a callable in
`noctis_lorica.cli`.  The CLI is an application boundary; it delegates
to use cases and does not embed integrations.  Introduce domain, application,
infrastructure, and composition-root modules as required by actual tasks.
Do not create speculative empty packages, hardcoded plugins, or
product-specific dependencies in the core.

### Dependency and verification policy

Start with no third-party runtime dependencies.  Prefer the standard library,
including argparse for the CLI and unittest for ordinary offline unit tests
unless an evidenced requirement justifies a reviewed change.  The standard
library is not a substitute for validation of integration or security
behavior.  Keep development/build dependencies separate; pin and review
external tooling, record resolved versions and integrity information,
and keep ordinary installed-wheel execution free from build-tool and
network dependencies.  No automatic dependency installation or external
service access occurs at application startup.

## Considered Alternatives

- Python 3.10 or earlier: rejected because upstream Python 3.10 reached
  end of life in October 2026, and maintaining older versions adds testing
  obligations.
- Python 3.12 or newer as a hard minimum: provides a longer upstream support
  window, but would exclude the standard Debian 12 interpreter without
  demonstrated application need.  Revisit this tradeoff before 3.11 EOL.
- Hatchling, Flit, or other backends: viable, but not needed for the
  foundation.  Setuptools supports declarative metadata, source layouts,
  and console entry points and is available for the local feasibility probe.
- Git-tag-derived dynamic versions (for example, setuptools-scm): align
  naturally with Git history, but add a build-time dependency and require
  explicit policies for shallow clones, untagged commits, source archives,
  and tag visibility.  Static package metadata is a simpler initial build
  contract, with a required release-version reconciliation step before
  publication.
- Flat package layout: rejected because repository-root imports can conceal
  installation and package discovery defects.
- Mandatory custom image or direct script deployment: rejected under ADR-006
  because isolated standard packaging meets the initial application need.

## Verification Evidence and Limitations

Evidence recorded on December 3, 2026:

- [Python 3.11 release schedule](https://peps.python.org/pep-0664/)
  establishes the upstream security maintenance window; the
  [Debian 12 Python package](https://packages.debian.org/bookworm/python/python3.11)
  establishes distribution availability, not runner configuration.
- [Setuptools declarative configuration](https://setuptools.pypa.io/en/latest/userguide/pyproject_config.html)
  and the [Python Packaging User Guide](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)
  document the selected metadata and layout.  The
  [82.0.1 release metadata](https://pypi.org/project/setuptools/82.0.1/)
  declares Python 3.9 or newer; that declaration is not empirical proof
  of compatibility with every targeted interpreter.
- An ephemeral, unrelated probe distribution named
  `noctis-lorica-probe` was built with CPython 3.13.5, pip 25.1.1,
  and installed Setuptools 82.0.1 using `pip wheel --no-index --no-deps
  --no-build-isolation`.  Its pure-Python wheel installed successfully
  with `pip install --no-index --no-deps` in a fresh virtual environment.
  The console entry point executed outside the source directory,
  installed metadata returned `0.0.0.dev0`, and `pip check` passed.
  The probe files were removed; no application code was committed.
  This verifies feasibility on one runtime only, with a preinstalled
  build backend, not a fully isolated build or actual Noctis installation.
- Local checks found no `noctis` executable on PATH or
  `noctis_lorica` import in the development environment.
  [PyPI noctis](https://pypi.org/project/noctis/) is an unrelated
  chemical reaction analysis project.  The public
  `noctis-lorica` project and API endpoints were inaccessible during
  lookup; no authoritative absence, name reservation, global command
  uniqueness, or trademark clearance can be claimed.  Isolated installation
  and a future publication-time check remain necessary.

## Consequences

### Positive and expected outcome

The core has a conventional, inspectable packaging contract, a single package
version source, a bounded compatibility target, and minimal dependencies.
Contributors can validate installed artifacts without Jenkins, credentials,
or a custom container.

### Costs and risks

Maintaining Python 3.11 restricts language features and adds matrix coverage.
Static version metadata needs explicit coordination with repository release
tags.  Pinning build tools increases maintenance obligations and does not
prove absence of supply-chain risk.  Name availability and real application
compatibility remain empirical questions.

## Compatibility and Migration

No previously distributed application or supported public API exists.
Future changes to the minimum Python version, distribution identifiers, or
public CLI contract require compatibility review.  Existing architectural
plugin contracts remain language-independent.  This decision refines the
open packaging questions in ADR-002, ADR-003, ADR-006, and ADR-036; it does
not supersede their foundational decisions.

## Open Questions and Follow-Ups

Implement the minimal package in task #90; implement help/version in #92,
the offline test entry point in #94, clean-install verification in #91,
and CI runtime coverage in #95.  Establish actual source-distribution and
wheel build evidence and a validated support matrix before claiming support.
Publication, release automation, and artifact signing or attestation are
separate governed work.  Recheck distribution name availability before
publication; do not publish as part of Feature 1.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md)
- [ADR-001](ADR-001-adopt-shared-coding-standards.md)
- [ADR-002](ADR-002-adopt-python-as-the-primary-implementation-language.md)
- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-006](ADR-006-distribute-the-application-as-an-installable-python-package.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
