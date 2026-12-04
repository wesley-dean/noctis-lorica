# ADR-098: Establish Descriptor-Relative Verbatim Report Staging

Date: 2026-12-04

## Status

Accepted

## Context

Task #156 implements the original-tree copy before manifest inventory
verification (#159) and immutable publication (#157). ADR-019 requires
all original paths and regular-file bytes, not merely selected SARIF.
ADR-029 treats report contents as untrusted and requires a separate
trusted preservation boundary. ADR-055 and ADR-056 establish storage
identity and descriptor-relative local operations.

## Decision Drivers

- Preserve all original evidence without filtering or transformation.
- Reject links, special objects and detected concurrent source changes.
- Stage on the destination filesystem without exposing a generation.
- Preserve incomplete staging for explicit ownership reconciliation.
- Avoid claiming source quiescence, byte integrity or shared durability
  solely from local filesystem metadata.

## Decision

Accept the independently observed StorageIdentity, validated original
GenerationIdentity, canonical absolute source megalinter-reports path
outside the persistent root, a fresh explicit canonical staging UUID,
and a trusted nonmutating quiescence verifier. The caller owns the
exclusive source workspace, stable protected ancestry, coordination and
current authority. Quiescence must establish that the scanner and any
former writer cannot continue, including daemon-owned processes under
ADR-097; a callback or process exit is not itself proof. Recheck the
guard before return. Reject overlapping persistent and source paths.

Require an existing protected reports/project UUID/run UUID parent
on the observed persistent filesystem. Do not initialize storage or
parent directories. Reopen and check the expected root and marker using
the existing descriptor-relative parent helper. Exclusively create
.noctis-stage-<staging UUID> in that parent, with an original-name
megalinter-reports child. A staging ID must differ from the generation,
project and run IDs. An existing stage is a collision, never a reusable
destination. The selected staging ID permits independent reconciliation
after errors. No published generation path is created or modified.

Open the source path component by component without following links.
Walk directory entries using descriptor-relative no-follow operations.
Preserve every original relative path, including hidden files, aggregate
and individual SARIF, logs, SBOMs, auxiliary bytes and empty directories.
Use the ADR-090 lexical path constraints; reject unrepresentable names
rather than normalize them. Require each object to remain on the original
source device; directories and single-link regular files are allowed.
Reject symlinks, hard-linked files, FIFO, sockets, devices and other
special objects. No execution, parsing, ETL, partition, renaming or
selection occurs. Same-device bind mounts cannot be detected by device
checks; the caller must provide an isolated source without such mounts.

Copy each regular file in bounded one MiB chunks up to its originally
observed size; reject short or extended reads and changed metadata.
Create destination files exclusively with mode 0600 and directories
0700; preserve bytes and hierarchy, not executable bits, ownership,
ACLs or timestamps. Source is never opened for writing. Reads may
update access time. Flush each file and directory and the stage parent.
Record original device, inode, mode, link count, size, modification
and change timestamps, excluding access time. Compare source entry
and directory metadata during copy and repeat the entire source
metadata traversal by reopening its original path after copy.
Reject discrepancies; this detects observed changes, not an adversary
capable of restoring or concealing changes. The metadata comparison
does not replace independently established source quiescence or later
actual staged byte inventory verification.

Limit traversal to 100,000 entries, depth 64 and the existing 4096
character lexical path constraint. Reject over-limit trees, never
truncate. No separate aggregate byte quota is introduced in this task;
capacity, file size policy and execution deadlines require trusted
operator controls. The copy is synchronous, and blocked filesystem
operations are not bounded by the chunk size. Recheck destination
parent and stage directory identity and expected storage marker before
returning the explicit staging handle. The successful handle is not
authority to consume or publish. #159 independently builds and verifies
the actual complete manifest inventory, and #157 owns coordinated
immutable publication.

On any failure leave any invocation-created stage quarantined. No
recursive cleanup, sweep, retry, rollback or automatic reuse occurs.
An operator reconciles the selected staging ID only after confirming
ownership and quiescence. Staging never constitutes published evidence.
No claim of atomic generation publication, multi-host visibility or
crash durability is made; POC D remains required.

## Considered Alternatives

- Copy only individual SARIF: rejected because ADR-019 requires all evidence.
- Use a recursive copy that follows links or preserves source metadata:
  rejected because scanner output is untrusted.
- Move or rename the source tree: rejected because original workspace
  evidence must remain available.
- Delete incomplete staging automatically: rejected because interrupted
  writes and uncertain ownership require explicit reconciliation.
- Publish directly at the generation path: rejected because independent
  inventory verification and atomic publication remain separate.

## Consequences

The local adapter stages complete original hierarchy and bytes while
rejecting observed unsafe or changing input. Metadata memory is bounded
by entry count, and file reads are chunked. Private modes may require
reviewed later group-access policy. Incomplete stages require operator
attention and consume capacity. Synthetic tests exercise local copying,
unsafe objects and injected failures, not hostile concurrent filesystem
behavior or distributed durability.

## Compatibility and Migration

No manifest or checkpoint schema change. The existing reserved report
hierarchy gains a private staging naming convention. No new runtime
dependencies or persistent-state migration.

## Open Questions and Follow-Ups

- #159 builds and verifies actual manifest inventory and checksums.
- #157 establishes coordinated atomic generation publication and
  abandoned staging reconciliation.
- POC B and POC D must qualify actual scanner output, quiescence and
  shared-storage behavior.

## Related Decisions

- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
