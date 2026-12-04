# ADR-070: Establish Local Project Lifecycle Administration

Date: 2026-12-03

## Status

Accepted

## Context

ADR-013 and ADR-016 establish persistent project identity and logical
deletion without reclaiming identity reservations.  ADR-068 establishes
audited lifecycle transitions but deliberately leaves the administrative
authorization and CLI composition boundary to task #135.  ADR-064
establishes read-only project inspection; ADR-055, ADR-061 and ADR-066
govern the independently identified storage root, registry validation
and coordinated mutation.

A command-line actor name or Boolean approval flag cannot establish
administrative authority.  The standalone local deployment does not yet
have a separate identity provider, remote administrative API or
deployment-specific delegated administration policy.  An operator needs
an explicit, fail-closed local administrative contract without
introducing remote credentials or guessing which project was intended.

## Decision Drivers

- Establish an explicit local authorization decision for every transition.
- Keep target resolution and authorization inside registry coordination.
- Require target-bound confirmation before logical deletion.
- Preserve record protection, all reservations and existing audit history.
- Keep local process identity distinct from authenticated human identity.
- Do not extend administrative operations to remote integrations.

## Decision

### Local administrative principal

Use the numeric POSIX real and effective UID of the invoking process.
Both must agree and equal the observed owner UID of the independently
identified persistent root and its protected registry identity marker.
Require the marker to match the expected registry UUID and the storage
identity, and reject group- or other-writable registry identity markers.
Use the existing descriptor-relative root and directory checks and
bounded marker read.  Check this policy before acquiring the mutation
lock and recheck it inside the coordinated transition authorization
callback against the selected record and exact command.

Derive the audit actor as posix-uid followed by a colon and the numeric
UID.  Do not accept an actor argument, an environment-derived username
or an assertion that authorization has already occurred.  UID zero has
no special bypass.  A caller who does not satisfy the ownership policy
is denied even if it has some filesystem write permissions.

This policy trusts the operating system, the independently supplied
deployment/storage/registry identity, protected layout, and trusted
administrators and groups as required by the existing storage ADRs.
It does not prevent a privileged process from altering the filesystem
directly, distinguish individuals sharing a service account, or provide
tamper-evident human authentication.  Provision the administrative UID,
root and marker ownership deliberately.  UID mapping, group ownership,
ACLs and actual shared-storage behavior remain deployment prerequisites.

### Command and target selection

Expose projects archive, projects restore and projects delete through
the existing registry CLI.  Require an explicit target, storage root,
deployment ID, storage UUID, registry UUID and nonsecret reason.
There are no ambient storage or credential defaults.

Resolve the exact current project UUID, ASCII-case-equivalent current
allocated name or exact current source path using the existing selector
union and complete validated inventory under the registry mutation lock.
Reject ambiguous and missing selections; historical reservations are not
aliases.  For logical deletion, require --confirm-delete with the exact
selected project's canonical UUID, including for an already deleted
project.  Missing or mismatched confirmation denies the request.
Do not prompt or infer confirmation from the target, reason or execution
environment.  Archive and restore do not require deletion confirmation.

Use the existing ADR-068 transition table and atomic state/history
publication.  Repeated authorized no-op requests preserve the existing
record; deleted projects cannot be restored.  Do not delete files,
reports, source repositories, consumer objects or identity reservations.
Use a bounded lock timeout (ten seconds by default) and an explicit
protected record mode of 0600, 0640 or 0660 (0600 by default).
Reject a mode that differs from the selected existing record's mode,
rather than silently changing its permission bits.  The existing
publisher's staged replacement ownership and ACL limitations still
apply; operator provisioning must ensure those are appropriate.

### Presentation and failure

Return a fixed success acknowledgement only after successful transaction
exit.  Use the existing CLI application error boundary and nonzero
failure statuses for rejected authorization, confirmation, selection,
invalid transitions, contention and publication failure.  Never echo
untrusted reasons in error diagnostics.  Require reasons to satisfy
bounded nonsecret text validation and the structural disclosure guard.
Do not place secrets in command arguments; operating system process
inspection and shell history can expose them independently of Noctis.

Expose lifecycle_history through the existing guarded list and show
inspection projections as an ordered array of events.  Legacy records
with no history display an empty array rather than fabricated history.
This is an additive inspection projection, not a change to the existing
persistent record schemas.  Inspection remains read-only.

## Considered Alternatives

- Trust a caller-supplied actor label or confirmation Boolean for
  authorization.  Neither establishes a local principal or target.
- Infer authority solely from file write access.  Group write access
  and the ordinary runtime writer do not necessarily establish the
  designated local administrative principal.
- Introduce an identity service or arbitrary user allowlist now.  This
  would introduce new deployment configuration and authentication policy
  beyond the standalone local CLI task.
- Resolve the target before obtaining coordination.  The selected name
  or source path could refer to changed state by the time of mutation.
- Confirm deletion with a generic yes flag.  It would not bind the
  confirmation to the selected immutable identity.
- Perform physical or remote deletion.  This conflicts with the
  tombstone and reservation invariants.

## Consequences

The standalone CLI composes the existing audited mutation operation with
a narrow local OS ownership policy.  Operators must intentionally
provision matching principal ownership and use protected storage.
A shared account's numeric UID is not authenticated individual identity.
More granular delegation requires a future reviewed decision rather than
loosening this policy implicitly.

The commands may create or use the existing coordination lock file,
but do not initialize storage or contact remote services.  Rejection
before publication preserves project bytes; indeterminate publication
still requires reconciliation under ADR-056 and ADR-067.

## Compatibility and Migration

No deployment, plugin, registry identity or persistent project schema
change is introduced.  Version-one records retain their existing
compatibility under ADR-068.  Deployments using different root and
registry marker owners cannot use this CLI administrative policy until
the operator establishes matching trusted ownership; do not automatically
change owners or permissions.  Existing record modes must be supported
and explicitly matched when nondefault.  Existing list and show
consumers must tolerate the additive lifecycle_history array.

## Verification and Follow-Ups

- Verify authorized archive, restore and confirmed logical deletion,
  durable audit display, tombstone retention and no-op repetition.
- Verify ambiguous selection, declined deletion, UID or marker rejection,
  mode mismatch, lock contention and credential-shaped reason rejection.
- Verify public CLI routing and safe failure diagnostics in full-suite CI.
- Task #130 establishes operational eligibility checks separately.
- Controlled shared-storage and authorization deployment evidence
  remains necessary under ADR-018 and ADR-025.

## Related Decisions

- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-056](ADR-056-establish-atomic-mutable-filesystem-record-publication.md)
- [ADR-058](ADR-058-establish-bounded-credential-disclosure-guards.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-064](ADR-064-establish-read-only-project-inspection-commands.md)
- [ADR-065](ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-068](ADR-068-establish-audited-project-lifecycle-transitions.md)
