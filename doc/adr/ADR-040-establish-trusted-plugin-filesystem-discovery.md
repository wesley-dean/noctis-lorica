# ADR-040: Establish Trusted Plugin Filesystem Discovery

Date: 2026-12-03

## Status

Accepted

## Context

ADR-007 and ADR-030 require inert discovery in operator-protected installation
locations rather than in scanned source or scanner output. ADR-039 establishes
the manifest grammar and requires discovery to enforce actual containment
and executable availability. Task #97 implements that filesystem boundary;
the registry, configured instance selection, invocation, credential resolution,
and run-scoped identity checks remain separate tasks.

The caller will eventually obtain authorized search locations from the
configuration boundary. That boundary is not yet implemented. Discovery needs
an explicit interface that does not assume that all paths on the host are
trusted or that a filesystem object becomes trustworthy merely by being found.

## Decision Drivers

- Avoid ambient discovery and implicit execution authority.
- Constrain filesystem operations even when a manifest describes unsafe data.
- Make ordering, missing installations, and ambiguous layouts deterministic.
- Preserve the Linux and standard-library-first foundation without speculative
  configuration or process execution.

## Decision

### Search roots and layout

The filesystem discovery adapter receives an ordered sequence of absolute
`pathlib.Path` installation roots and a separate required sequence of known
source and artifact roots to exclude. Callers must supply all known untrusted
boundaries; an explicitly empty sequence means none are known in that context.
The eventual configuration/application boundary must enforce that obligation.
This interface does not establish operator authorization or discover every
untrusted location automatically.

Require existing canonical absolute search directories, without parent traversal
or symlink components. Reject the filesystem root, duplicate or nested search
roots, and overlap in either direction with lexical or resolved excluded
locations. Exclusions may identify not-yet-created directories. There are no
implicit defaults, environment-variable searches, or fallbacks. An empty search
list or a valid empty installation root yields an empty inventory.

Discover immediate installation subdirectories in lexical name order within
each configured root, preserving root order. The installation manifest is
`plugin.json` in that subdirectory. The directory name need not equal the
manifest ID. Ordinary files and subdirectories without a manifest are ignored;
a manifest directly in the search root, a candidate-level symlink, or another
special object directly in the search root is an error. Do not recurse looking
for manifests. The validated manifest's executable path remains relative to
its own installation directory.

### Filesystem policy

Use Linux directory descriptors and no-follow operations to open search and
installation directories component by component. Reject symlink components in
the entry-point path even when the link remains inside the installation.
Require regular manifest and entry-point files with exactly one hard link.
Reject group- or other-writable search roots, immediate installation
directories, executable-path directories, manifests, and executable files.
Check the entry point's execute mode and access under the current effective
identity without running or reading its code. This is an availability check,
not proof that the executable can be launched successfully.

Inspect a manifest's type before opening it, open without following a link and
with nonblocking semantics, then verify the opened regular-file identity.
Read at most the ADR-039 limit plus one byte, so an oversized document is
rejected without allocating its entire contents. Validate the raw bytes using
the existing manifest parser. Nonblocking open mitigates FIFO replacement;
it does not make regular-file reads time-bounded or establish general protection
against malicious filesystems.

The operator remains responsible for ownership, write authority of trusted
owners, ancestor replacement, ACLs, mount and bind aliases, deployment
isolation, and protecting installation paths from source and artifact writers.
Mode checks alone do not establish trust. Ancestors above a configured root
are walked without following symlinks, but are not subjected to the installation
mode policy. No guarantee is made against a malicious administrator, concurrent
in-place modification, or replacement after discovery. Returned paths are
observations rather than durable identities; task #107 must verify executable
identity across the run, and invocation must enforce its own boundary.

### Result and failure semantics

Return an immutable ordered tuple of discovered records, containing the
validated manifest and absolute manifest and executable paths. Keep duplicate
manifest IDs visible so the registry (#98) can reject ambiguity; discovery
must not silently select a winner. Do not resolve external executable
requirements against ambient PATH or install anything. Scoped process
environment and dependency availability remain separate concerns.

Missing or invalid roots, unsafe candidates, and unavailable entry points
fail discovery without returning a partial inventory. Malformed and
incompatible manifests retain the ADR-039 error categories. Filesystem
failures become an application-owned discovery error without reflecting
arbitrary paths or raw exception text. Comprehensive safe diagnostic
normalization remains assigned to #106.

## Considered Alternatives

- Recursive search and ambient default directories were rejected because
  they make installation provenance and trust harder to inspect and can
  accidentally treat source or artifact content as executable authority.
- Following symlinks after checking resolved containment would support some
  packaging layouts but adds alias and race complexity. Version one adopts
  the more restrictive no-follow policy; operators must install actual files.
- Permitting group-writable installation objects would support shared group
  administration but requires an independently established writer trust
  policy. The initial policy deliberately rejects those modes.
- Path resolution alone was rejected as insufficient for constraining later
  directory traversal. Directory-relative operations add protection without
  claiming an atomic snapshot of the installation.
- Continuing with a partial inventory after an invalid installation would
  obscure misconfiguration and make registry selection dependent on which
  entries happened to pass. The initial adapter fails explicitly instead.

## Consequences

The application can enumerate previously unknown implementations from
multiple explicitly controlled roots without executing plugin code. The
installation layout and restrictive file policy may require administrators to
adjust permissions or replace linked files. No platform beyond the existing
Linux runtime target is asserted. The configuration and composition boundary
must supply exclusions and enforce authorization before discovery becomes an
operational command.

The adapter is not an operating-system sandbox, an installer, a dependency
resolver, or a proof of executable identity. Filesystem races and mount or ACL
policy require further controls in the deployed environment and subsequent
approved tasks.

## Compatibility and Migration

This is the first discovery contract. The manifest schema and parser remain
unchanged. No CLI options, configuration precedence, default search paths,
reference plugins, or new runtime dependencies are introduced. Future
changes to the discovery trust policy require explicit review.

## Open Questions and Follow-Ups

Validate the actual deployment's installation ownership, ACLs, and mount
layout before operational use. Registry selection (#98), CLI inventory (#99),
process invocation (#103), diagnostic normalization (#106), executable
identity (#107), and Feature 3 configuration/credential work remain separate.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-037](ADR-037-establish-python-packaging-and-runtime-contract.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
