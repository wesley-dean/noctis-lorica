# ADR-050: Establish Run-Scoped Plugin Content Identity

Date: 2026-12-03

## Status

Accepted

## Context

ADR-007 establishes explicit discovery and configured instance selection.
ADR-020, ADR-030 and ADR-036 require recorded plugin identity and version,
controlled upgrades and detection of unexpected drift during immutable
work. ADR-040 establishes protected installation traversal. ADR-041
retains validated metadata and paths without asserting filesystem
identity. ADR-048 deliberately deferred executable identity verification;
ADR-049 defines normalized diagnostics. Task #107 establishes the
run-scoped identity record and integrates verification into invocation.

## Decision Drivers

- Do not silently execute a replacement manifest or entry point during
  an existing run or resume.
- Bind identity to the configured instance as well as implementation
  version and actual file bytes.
- Preserve deterministic offline verification and a protected,
  noncredential provenance representation.
- Distinguish content consistency from authenticated provenance or
  race-free execution.

## Decision

### Resolve the run once

Immediately after trusted discovery and registration, the composition
boundary explicitly captures a RunPluginIdentity for the new deployment
and run. Both administrative identifiers use the bounded ADR-039
identifier grammar; this task does not allocate or persist run IDs.
Capture every configured instance in lexical instance-ID order, rejecting
duplicate IDs or unverifiable installations. Unconfigured installations
are not part of the run identity. Do not recapture automatically for an
existing run or after an error. Registry construction remains pure;
the explicit capture boundary resolves filesystem content before execution.

Each instance record includes instance and implementation IDs, kind,
opaque implementation version, contract version, binding's declared
required capabilities, absolute manifest path, relative entry point,
SHA-256 of the exact manifest bytes and exact executable bytes, and
their file modes. The manifest digest also covers the declared
capabilities, executable requirements and remaining manifest fields.
Use parsed manifest equality against the validated registration to
detect a stale registration; even semantically equivalent manifest
rewrites change the raw content digest. Capture is the initial byte
identity boundary: a same-version executable change before capture
cannot be detected by this record alone. Operators must control
installation changes from discovery through execution.

Use the existing protected directory traversal and no-follow, regular
single-link file checks of ADR-040. Recheck executable access and file
mode. Read through descriptors with bounded chunks, compare device,
inode, mode, link count, size, modification and change timestamps
before opening, during read and against the final named file. Reject
inconsistent reads, unsafe or absent objects, and incompatible or
different manifest content. The manifest keeps its existing 64 KiB
limit; entry points must be readable as well as executable and at
most 128 MiB. Stream executable bytes into the digest without retaining
their contents. These are initial per-file bounds, not a total run
memory or wall-clock guarantee.

Transient inode and time metadata detect certain read-time changes
but are not durable identity fields. Identical bytes and recorded modes
at the same validated path remain equivalent even if inode or timestamps
differ. Relocation or mode changes require a new resolved run rather
than implicit migration. Hashing detects differences from a protected
record; it does not authenticate the origin or signer of either file.

### Resume and invocation

Produce a canonical version-one UTF-8 JSON record containing the
deployment_id, run_id and ordered instance records. Use sorted object
keys, compact separators and ASCII escaping, without a trailing newline.
The composition boundary preserves these exact bytes in trusted run
metadata and retrieves the original record on resume. Compare the
freshly observed canonical bytes to the original; a mismatch, missing
record or changed scope fails closed. Do not normalize or rewrite the
original record to accommodate changed formatting or content. Actual
durable run metadata storage, lifecycle and migration remain separately
governed. The record contains administrative paths and identifiers:
protect it as provenance, not as a general-purpose diagnostic. It must
contain no credential values or secret-bearing settings.

Require the resolved or verified resumed identity as an explicit
keyword argument to invoke_plugin. No optional fallback or automatic
capture exists in the production runner. After request validation and
selection, require the selected instance to be present in the original
snapshot, match the authorized deployment, and re-observe its exact
installation identity before resolving credentials. For authenticated
attempts, recheck after the provider returns and before process creation.
Reject a missing or mismatched identity with PluginIdentityError and
the fixed normalized plugin_identity_changed diagnostic. Do not launch
the changed executable or silently substitute another instance.

The caller owns the association between the original run and the
identity record; these records are not unforgeable tokens. The runner
checks deployment and selected binding identity, not the full run
lifecycle or authorization policy. Identity reads are outside the
process I/O deadline of ADR-048. A new run explicitly resolved from a
reviewed installation can use changed content; an existing run must
retain its original identity and fail on drift.

### Trust boundaries

The check remains pathname-based execution after observation. It does
not atomically bind an open descriptor to exec, prevent changes between
verification and process launch, detect every concurrent replacement,
or guarantee that code remains unchanged while executing. Keep the
installation tree protected and quiescent for the run, including
ownership, ancestor directories, ACLs, mounts and update coordination.
The executable's dependencies, interpreter, dynamic libraries, images,
and auxiliary files are not fingerprinted by this task. Version and
digest recording of other external inputs remains subject to ADR-020
and ADR-036. No installer, updater, code signing verification, OS sandbox
or permission to execute untrusted plugins is introduced.

## Considered Alternatives

- Relying on manifest version strings alone would miss same-version
  executable and metadata changes.
- Recapturing on each invocation would erase the original identity
  and silently accept drift.
- Persisting inode and timestamp values would make otherwise identical
  content depend on filesystem allocation and restoration details.
- Hashing all external dependencies or executing a retained file
  descriptor would require additional dependency and process-launch
  contracts, particularly for scripts. Neither is implied by this
  bounded implementation.
- Accepting arbitrary reserialized records would introduce an additional
  parser and migration surface before persistence is implemented.

## Consequences

The runtime has an explicit initial identity, stable provenance bytes,
resume comparison and prelaunch drift check. Hashing adds bounded
per-file I/O; authenticated operations recheck after credential resolution.
Operators must prevent concurrent installation updates and separately
establish provenance and dependency trust. An unreadable, oversized,
changed or relocated entry point invalidates the existing run. These
constraints intentionally favor observable consistency over automatic
acceptance of new content.

## Compatibility and Migration

This refines ADR-041 and completes the run-identity deferral in ADR-048
without changing the public JSON executable wire contract. The internal
invoke_plugin interface now requires run_identity; callers and fixtures
must explicitly resolve or resume it. Canonical run metadata is version
one. Future changes to identity fields, limits or representation require
review. No new runtime dependency or imported standards change is made.

## Open Questions and Follow-Ups

Integrate canonical identity bytes into protected run persistence and
resume orchestration. Verify dependency and image identities under
their own contracts. Stronger execution-time containment and atomic
identity binding require separate design and verification.

## Related Decisions

- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-048](ADR-048-establish-bounded-plugin-subprocess-invocation.md)
- [ADR-049](ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md)
