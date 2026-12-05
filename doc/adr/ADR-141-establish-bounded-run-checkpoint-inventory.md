# ADR-141: Establish Bounded Run Checkpoint Inventory

Date: 2026-12-05

## Status

Accepted

## Context

Task #389 establishes a separately reviewable prerequisite to run resume
(#186) and structured summaries (#196). ADR-092 provides exact-key
checkpoint loading, but hashed filenames cannot be reversed into an
expected work set. ADR-121 and ADR-129 retain versioned histories beside
the original immutable run header and ADR-128 inventory siblings.
Recovery and summaries must distinguish observed durable records from
independently expected required work; an incomplete namespace cannot
be interpreted as successful processing or absence of remote effects.

## Decision

Provide CheckpointStore.inventory with an explicitly selected run UUID,
independently retained original header SHA-256, explicit tuple of
minimum expected checkpoint keys, and independent whole-run observation
authority, shared integrity and writer quiescence/retention protection.
An empty tuple requests observation only. Require each expected key
to match the original header scope and to be observed. Return all
validated records, including unattempted, incomplete, indeterminate
and terminal histories, in lexical hashed filename order. Filename
order is not chronological or destination ordering.

Acquire the existing ADR-066 run-allocation lock for local observation;
reuse original header validation, protected descriptor-relative reads,
canonical version-one/two/three parsing and original phase/instance/
account scope validation. Recheck exact header bytes and digest,
scope, filename derivation and unique key for every checkpoint.
No schema change or implicit migration. Match the original header
digest independently rather than trusting a value stored in a checkpoint.
Require literal true independent bounded local guards before and after
checkpoint observation; do not acquire other locks or contact remote
systems under run-allocation. The caller must maintain protection
throughout and reestablish current authority for each later operation.

Bound total directory entries at 10,000, each checkpoint at 16 MiB,
aggregate checkpoint bytes at 128 MiB, and expected key count at the
directory-entry limit. Reuse existing header and discovery inventory
file limits. Reject overflow, missing expected records, unknown or
malformed filenames, unresolved mutable or inventory staging, unsafe
file types, links, devices or permissions, malformed histories and
mismatched identities. Do not ignore unknown entries; the current
run layout permits header.json, checkpoint hashes and canonical
inventory-attempt siblings only. Inventory sibling names and protected
metadata are checked, not their contents or association. Independently
observe those through ADR-128/129 before use.

Snapshot directory and entry metadata excluding access time, verify
individual reads against the observed stamps, reopen the protected run
path and compare complete namespace and directory stamps before normal
lock release. No probe, publication, repair, cleanup, automatic retry,
credential resolution, plugin invocation or external call. The existing
coordinator may create its empty rendezvous lock file. Do not treat
a returned history as current operation authorization or verified
artifact contents. These local checks are not fencing, cryptographic
authentication, a complete independent work plan or proof of shared
storage durability. Missing unlisted records cannot be detected by
enumeration alone; use independently established obligations and
expected digests in subsequent application composition.

## Considered Alternatives

- Infer work from observed files alone: rejected because missing
  records could erase required obligations.
- Reconstruct keys from file names or accept arbitrary paths: rejected
  because hashes do not encode reversible identities and arbitrary
  paths weaken the protected run boundary.
- Silently ignore malformed entries or leftover stages: rejected
  because uncertain publication may otherwise disappear from recovery.
- Introduce a second mutable index: deferred because it creates
  additional publication, consistency and recovery obligations.
- Load each known key separately: still useful for exact operations,
  but cannot establish a bounded consistent observed namespace.

## Consequences

Resume and summary composition share one read-only observation
boundary and retain exact history and digests. Bounded scanning and
revalidation impose local I/O and lock contention proportional to
the retained namespace. A large or unresolved namespace fails rather
than returns partial results. The bound is a safety limit, not a
portfolio sizing guarantee; changes to layout or limits require
review. Quiescence and protection remain independently established
caller obligations. Read-only refers to application records, not
filesystem access times or the coordinator rendezvous file. No live
integration or distributed filesystem qualification is introduced.

## Compatibility and Migration

Existing exact-key loading, transition rules and schemas remain
unchanged. The new interface introduces no persisted index,
migration, CLI, retry or reconciliation behavior.

## Related Decisions

- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-092](ADR-092-establish-durable-operation-checkpoint-transitions.md)
- [ADR-121](ADR-121-establish-version-two-scan-checkpoint-evidence.md)
- [ADR-128](ADR-128-establish-immutable-run-specific-discovery-inventory.md)
- [ADR-129](ADR-129-establish-version-three-discovery-checkpoint-evidence.md)
- [ADR-130](ADR-130-establish-managed-discovery-and-independent-scan-planning.md)
