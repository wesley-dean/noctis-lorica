# ADR-117: Establish Exclusive Atomic Generation Publication

Date: 2026-12-04

## Status

Accepted

## Context

Task #157 composes ADR-098 verbatim private staging and ADR-115
canonical complete inventory verification. ADR-020 prohibits
overwriting published evidence. ADR-066 supplies descriptor-owned
cooperative coordination, not fencing or distributed durability.

## Decision Drivers

- Publish a complete generation and sibling manifest in one namespace operation.
- Never overwrite any existing destination, even an empty directory.
- Independently verify canonical manifest bytes and the actual staged tree.
- Preserve uncertain outcomes and reconcile abandoned stages safely.

## Decision

Add report-run lock scope with project UUID and run UUID components,
using the existing versioned hash encoding. All participating staging
owners, publishers and maintenance/reconciliation operations honor this
same scope. A staging owner uses GenerationPublisher.lock while staging
and constructing the manifest, and releases it before publish acquires
the lock. Independently establish exact stage ownership, source
correspondence, authority, retention, protected ancestry and former
writer quiescence. A staging handle or lock alone does not prove those
facts. Never acquire report-run under registry, run-allocation or
destination locks; release it before checkpoint or ordering changes.

Derive only the exact stage and destination sibling paths under
reports/project UUID/run UUID. Reopen independently verified storage
and marker and use protected descriptor-relative no-follow operations.
Reject an existing destination of any type, unsafe or unavailable stage,
or unexpected stage siblings. Require the private stage to contain
only megalinter-reports before exclusive manifest placement. No repair
or automatic reuse of a partly finalized stage.

Verify exact canonical manifest bytes, independently supplied digest
and generation identity, and complete actual staged inventory under
ADR-115. Create manifest.json exclusively beside the report tree with
mode 0600, flush file and stage directory, and independently read
back the exact bounded bytes. Require exactly the two expected sibling
entries, then reverify the entire report inventory and current authority
and quiescence before rename. Previously staged report files and
directories were flushed by ADR-098. Reopen and compare parent and stage
identity and check destination absence before attempting the rename.

Use Linux renameat2 with RENAME_NOREPLACE through the standard-library
ctypes interface to libc. This is a single same-parent directory
namespace rename that refuses replacement, including a late collision
with an empty destination. Require the actual platform and filesystem
to support the operation. Missing libc symbol, unsupported operation
or filesystem error fails closed; do not fall back to os.rename,
os.replace, copying or a check-then-replace sequence. No published
directory is ever opened for writing or removed by this interface.
There is no new external executable or package dependency.

Flush the containing parent after rename, reopen expected storage,
verify destination device/inode and stage absence, read the exact
manifest again and independently verify the published complete tree.
Recheck current authority and quiescence and require normal lock
release before returning verified manifest evidence. No checkpoint
success, generation-order advancement, latest alias or delivery
authorization is established by this return alone. Local namespace
atomicity is not distributed crash durability or fencing.

A pre-rename failure leaves private staging for reconciliation.
After attempting the rename, any ordinary error, including a refused
rename, uncertain flush, verification or lock release, is conservatively
indeterminate. Never remove the target, attempt rollback, repeat rename
or infer publication from a directory's presence. Process interruption
can leave either namespace state. Reconcile exact identities with
independent manifest/digest and complete tree verification.

Provide an explicit reconciliation operation under the same lock.
Inspect only the specified private stage, generation and
.noctis-abandoned-<staging UUID> sibling; report presence without
claiming integrity, durability or ownership. An independently
authorized, quiescent abandoned stage can be quarantined by the same
no-replace atomic rename and parent flush, with identity readback.
Never follow links, sweep arbitrary stages, replace quarantine,
touch published evidence, recursively delete or infer owner death
from time. The operator determines retention and any subsequent
deletion outside this interface. Quarantine removes the abandoned
stage from the active namespace without destroying evidence. Require
a distinct generation and stage identity for a new scan attempt;
no automatic replay or retry.

## Considered Alternatives

- Publish into the final directory incrementally: rejected because
  readers could observe a partially copied generation.
- Standard rename after checking absence: rejected because POSIX
  rename may replace an empty directory after a competing creation.
- Mutable record publication: rejected because immutable evidence
  must never be replaced.
- Delete or automatically reuse abandoned staging: rejected because
  interrupted operation and ownership may be uncertain.

## Consequences

The local publication boundary can return a verified complete
generation without overwriting another. Unsupported no-replace
filesystems fail closed and require operational qualification.
Multiple full-tree verification passes incur I/O cost. Quarantined
staging consumes capacity until independently authorized retention
handling. Local tests exercise actual Linux rename and injected
failures; distributed storage, independent runner behavior and
crash recovery remain POC D responsibilities.

## Compatibility and Migration

No existing manifest, registry, checkpoint or report hierarchy
schema changes. Add report-run lock vocabulary and a quarantine
sibling naming convention. Older code cannot participate safely
without honoring the new lock. Actual storage provisioning and
permission policy remain operator responsibilities. No consumer
selection or historical CLI changes are introduced.

## Related Decisions

- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-098](ADR-098-establish-descriptor-relative-verbatim-report-staging.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
