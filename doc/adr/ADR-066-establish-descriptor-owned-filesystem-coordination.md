# ADR-066: Establish Descriptor-Owned Filesystem Coordination

Date: 2026-12-03

## Status

Accepted

## Context

ADR-018 delegates storage provisioning to the operator. ADR-021 and ADR-025
require coordination across scheduled and manual operations, and ADR-055
and ADR-056 establish root identity and atomic record publication without
cross-runner locking. Task #209 provides an application-owned coordination
port and a Linux filesystem adapter. Neither a scheduler lock nor an
individual atomic file replacement can protect registry-wide invariants.

## Decision Drivers

- Coordinate independent processes without dependence on Jenkins.
- Keep ownership and release associated with an actual held lock.
- Never infer owner death from elapsed time or a PID recorded on disk.
- Reject unsafe or unavailable storage and bound observed contention.
- Establish local evidence without claiming unverified shared-storage safety.

## Decision

### Port and scopes

Provide the Coordinator port with an exclusive acquire context accepting
a validated LockKey and explicit contention budget. The caller enters
the context before reading or changing protected state and retains
ownership through the operation, including required publication and
reconciliation. Use the following initial scope vocabulary:

| Scope | Components |
| --- | --- |
| registry | None; deployment-wide |
| run-allocation | None; deployment-wide |
| destination-stream | Consumer instance, project UUID, scanner instance, analyzer ID |

Use the existing identifier, UUID and opaque native analyzer text
constraints. Serialize a version-one JSON array containing the version,
scope and ordered components with ASCII escaping and compact separators.
Hash its exact ASCII bytes with SHA-256; append .lock to its lowercase
hexadecimal digest. This is a stable filename, not an ownership token,
authentication mechanism or secrecy guarantee. The independently
identified persistent root scopes the lock namespace.

The scopes are independent. This primitive does not impose a global
order across multiple keys, authorize an operation, enforce stream
freshness, or determine which keys a workflow needs. Subsequent callers
must define and consistently follow their required locking and ordering
policy, including registry-wide association allocation, retention and
destination reconciliation. Do not assume a stream lock also holds the
registry lock. Distinct deployments sharing an external destination
need an independently established coordination and authorization policy.

### Filesystem adapter

Require the operator to provision a protected locks directory directly
under the expected persistent root. Use the independently validated
StorageIdentity, reopen the root without following links, verify its local
device/inode and marker, and open locks relative to that root. Reject
world-writable directories and a different observed filesystem.

Open the selected lock file read/write, with O_CREAT, O_NOFOLLOW,
O_NONBLOCK and close-on-exec. Request mode 0660 at creation, subject to
the process umask. An existing file is not truncated or replaced.
Require an empty, regular, single-link file on the expected filesystem,
without other-user permissions or special mode bits. Protect the directory
and files against untrusted writers. Operators must arrange compatible
trusted group ownership, umask and ACLs for participating runners.

Use Linux flock with exclusive nonblocking acquisition on the independently
opened descriptor. The lock is advisory: every participant must cooperate
and refer to the same underlying lock file. A successful open alone does
not confer ownership. Never remove, rename, truncate or replace lock
files or the lock directory, including to clean up after a dead owner.
The persistent empty file is a rendezvous object, not stale owner state.
Missing lock directory, bad root identity or unsafe files fail without
fallback. Individual lock files are created on first use.

After acquisition, reopen and compare expected root, directory and lock
file identity before yielding. Recheck at context exit; unlock and close
the descriptor even when the protected body raises. If a recheck or
release fails, report failure and reconcile consequential work, not
automatic retry or presumed rollback. The checks detect some changes
but cannot fence an owner whose underlying filesystem lock has been lost.
Replacing a lock file while an old descriptor is held can admit another
owner; trusted stable layout is therefore mandatory, not optional.
Do not continue application execution in a forked child or pass a held
descriptor to another process; close-on-exec does not prevent inheritance
by a child that does not exec. The acquiring process owns context exit.
Do not leave protected work running independently after releasing the lock.

### Contention and recovery

Require a finite numeric acquisition budget from zero to 86400 seconds.
Zero allows one nonblocking attempt. Retry observed contention at
intervals of at most 50 milliseconds against a monotonic deadline;
report CoordinationTimeout when the budget is exhausted. Other
acquisition errors fail. This bounds contention polling, not filesystem
syscalls on unhealthy shared storage, operation duration or release time.

On the tested local Linux filesystem, termination of an independent owner
releases its kernel lock when the final owning descriptor closes.
Reacquisition does not require file removal, PID inspection, time-based
expiry or a manual break-lock command. It does not prove that the
interrupted operation committed or rolled back. Reconcile durable
records, staging and indeterminate remote effects under the applicable
coordination before repeating mutations.

Loss of shared storage, lock service failure, server restart or suspected
lock loss is an operational incident. Stop affected work; establish that
all former owners are quiescent, reconcile state, and revalidate the
coordination contract before restarting. Do not break a lock by age or
delete lock files to force progress. Maintenance affecting the lock
directory requires coordinated global quiescence.

### Verification boundary

This adapter is a candidate for the operator's actual shared filesystem,
not evidence of effective cross-host coordination. Linux local
multiprocess tests verify observed contention, release and owner-process
death without unlinking. POC D must demonstrate the actual mount,
server, client, lock propagation, independent runner and recovery
behavior. Local-only locking, lock loss, stale mount views and network
partitions must not be treated as successful distributed exclusion.
Neither metadata comparison nor flock provides a fencing token.
Do not enable consequential shared-storage operation on unverified
locking semantics. If the deployed filesystem cannot satisfy the
contract, fail closed and select a reviewed alternative.

## Considered Alternatives

- Jenkins-only locking does not coordinate independent CLI invocations.
- Exclusive mkdir or create-only owner files require a safe recovery
  protocol after process death; elapsed-time breaking is unsafe.
- PID files cannot establish ownership across hosts or PID reuse.
- Removing empty lock files after release risks splitting waiters and
  new owners across distinct inodes.
- A dedicated coordination service could provide stronger distributed
  semantics but introduces infrastructure not yet justified by local
  requirements. Revisit if POC D fails.

## Consequences

Application callers have a small exclusive coordination abstraction
independent of scheduler and storage mutation. Persistent lock files
may accumulate; do not apply ordinary artifact retention to them.
Contention can limit throughput, and incorrect lock scope or ordering
can still cause races or deadlocks. The operator owns the protected
layout and verified mount behavior. This primitive alone establishes
neither a registry transaction nor destination ordering or recovery
of indeterminate operations.

## Compatibility and Migration

No existing record, configuration schema or CLI changes. The lock
filename encoding is a versioned compatibility contract: changing it
requires all old participants to stop before the new namespace is used.
Preserve the lock directory during normal operation; never restore or
replace its files while any participant may hold an old descriptor.

## Verification and Follow-Ups

Six focused tests passed under CPython 3.13.5 using independent spawned
local processes and the repository test runner on a reconstructed
subset. The tests include timeout, mutual exclusion, normal release,
killed-owner reacquisition, unsafe file replacement and key validation.
Full suite and runtime matrix verification are separate CI evidence.

Task #123 can integrate registry mutation with this port after merge.
Task #210 must integrate orchestration-level overlap prevention and
shared coordination. POC D and subsequent integration tasks must
establish cross-runner, retention, freshness and recovery behavior.

## Related Decisions

- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
