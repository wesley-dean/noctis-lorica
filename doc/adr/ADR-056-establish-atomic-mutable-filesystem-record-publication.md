# ADR-056: Establish Atomic Mutable Filesystem Record Publication

Date: 2026-12-03

## Status

Accepted

## Context

ADR-018 requires same-filesystem publication on operator-managed
storage. ADR-055 establishes independent storage identity and a local
preflight observation. ADR-020 protects immutable evidence, ADR-021
prohibits silent registry replacement, and ADR-025 requires coordination
across all writers. Task #114 introduces a bounded mutable record
primitive, not a registry, initializer, or distributed lock.

## Decision Drivers

- Preserve the previous record until replacement is attempted.
- Reject unsafe paths and changed storage rather than writing elsewhere.
- Flush staged contents and request durable directory publication.
- Distinguish definite pre-publication failure from indeterminate outcomes.
- Avoid treating a single-file replacement as a cross-runner transaction.

## Decision

### Scope and inputs

Accept a trusted prior local StorageIdentity from ADR-055, a literal
root-relative record path, nonempty validated nonsecret bytes of at most
16 MiB, and explicit publication options. The caller holds the applicable
writer coordination and validates record semantics, identity, authority,
and lifecycle. This primitive does not validate the bytes as JSON or
authenticate their contents. The observation is not a security capability.

Limit the path to registry or runs, with 2-32 slash-separated components,
at most 4096 characters, and ASCII components of 1-255 characters
starting with an alphanumeric and otherwise containing alphanumerics,
dots, underscores, or hyphens. Reject absolute paths, empty components,
traversal, hidden/reserved names, operator configuration and reports.
All parent directories must exist. Reject absent targets by default;
allow_missing explicitly permits a new record at the selected filename.
This is not create-only publication or compare-and-swap: a coordinated
caller may replace an existing record when allow_missing is true.
No directory, replacement registry or storage root is initialized.

The new record takes the staged file's ownership and exact requested
mode of 0600 (default), 0640 or 0660. Existing file ownership, permissions
and ACLs are not preserved as an application contract. The operator
must configure trusted group ownership and ACL behavior, including
appropriate setgid directories for shared access. Never use this
primitive to overwrite an immutable run snapshot or report generation,
or to create an operator project file that must never be clobbered.

### Local publication

Reopen the ADR-055 root component by component without following
symlinks. Require matching local device and inode and recheck the
independently expected marker. Walk existing destination parents using
directory-relative no-follow opens; reject world-writable directories
and different observed devices. Require any existing destination to
be a single-link regular file on the root device without other-user
permissions or special mode bits. Reject linked and special objects.

Create a uniquely named .noctis-record-* staging file exclusively in
the destination directory with private initial permissions. Write
and flush the bytes, apply the selected mode, then fsync the file.
Recheck staged metadata and size, reopen the root and parent, and
compare the parent identity and original destination stamp before
attempting replacement. Use directory-relative atomic replacement in
the same parent. Fsync the parent directory and recheck root, marker,
parent and published file identity before reporting success.

The checks detect some changes but do not eliminate time-of-check races,
identify same-device bind mounts, guarantee ownership or ACL isolation,
or provide cryptographic integrity. Protected stable root and ancestors,
trusted stable directory layout and effective external writer coordination
remain essential. Do not run the primitive against an attacker-controlled
filesystem. The caller must not infer authority from a successful preflight
or path check.

### Failure and recovery

Raise a fixed RecordPublicationError for rejection before replacement
is attempted. The invocation has not replaced the destination, though
cleanup can fail. Once replacement is attempted, classify any ordinary
filesystem or validation failure as IndeterminatePublicationError,
including an error returned by the replace operation itself, directory
fsync failure or post-replacement identity failure. A remote filesystem
may have performed a mutation despite an error. Do not assume rollback,
automatically retry, or delete a published record. Reconcile the actual
destination and staging under the applicable coordination policy.

Cleanup attempts to remove only the invocation's exclusively created
staging filename; do not remove a collision, recursively delete data,
or sweep other invocations' orphan files. A crash, filesystem error
or failed cleanup may leave staging. Orphan reconciliation requires
confirmation that no invocation owns it. Never interpret staging as
an authoritative record.

A successful local return means the replacement and directory flush
were observed and identity rechecks passed. It does not prove capacity,
cross-runner visibility, distributed locking, crash durability under
a particular mount/server configuration, or preservation of a complete
multi-record transaction. No storage provisioning or network access
is introduced.

## Considered Alternatives

- In-place writes expose partial records and may destroy the original
  before a complete replacement is ready.
- Staging in a separate workspace risks cross-device rename failure.
- Unconditional missing-target creation can disguise lost registry state.
- Automatic retry after a rename error risks repeating a completed
  mutation and obscuring the actual durable outcome.
- Automatic stale-file deletion cannot distinguish abandoned staging
  from work still owned by another process.
- Embedding distributed locking in this helper would preempt the
  registry and coordination decisions in later tasks.

## Consequences

Coordinated callers have a reusable local record publication primitive.
The bounded input and permission contract is intentionally restrictive.
Failure classification permits later orchestration to stop and reconcile
rather than silently recreate state. Explicit initialization, immutable
generation publication, registry transactions, coordination and recovery
remain separate work. Actual shared filesystem behavior requires POC D.

## Compatibility and Migration

This introduces the first mutable record primitive without changing
deployment JSON, storage marker, or record schemas. Incompatible path,
size, permission or durability requirements require review; no existing
state is migrated.

## Related Decisions

- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
