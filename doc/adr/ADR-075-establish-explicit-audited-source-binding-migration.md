# ADR-075: Establish Explicit Audited Source Binding Migration

Date: 2026-12-04

## Status

Accepted

## Context

ADR-012 and ADR-016 preserve application-owned UUIDs and retired identities
even when an operator explicitly reconciles an external binding. ADR-031
requires current authorization, ADR-067 protects ordinary updates, ADR-068
publishes lifecycle history atomically, and ADR-072 through ADR-074 separate
current source policy, metadata reconciliation and operational eligibility.
Task #132 requires a dedicated migration workflow rather than treating a
different native identity as a rename.

## Decision Drivers

- Preserve UUID, allocated name, consumer associations and all reservations.
- Require exact prior and new native identity, independent administrative
  authority and current verified target authorization.
- Publish the new binding, old reservation and audit event in one record.
- Preserve compatibility with legacy records and prohibit implicit reuse.

## Decision

Add a dedicated migration command with exact deployment and project UUID,
expected previous and target installation/native binding, actor and reason.
Require distinct bindings, a current active owner and an unreserved target
across the complete coordinated registry, including retired bindings of the
same owner and tombstones. No matching by name, automatic migration or
implicit reclaim. The old source may be unavailable: requiring old remote
access would preclude recovery from an independently verified migration.

The application use case validates a normalized target observation using
ADR-044, matches its exact discovery context and target binding, and checks
current ADR-072 policy within the registry lock. Require an independent
trusted authorizer to establish administrative authority, exact target
provenance/freshness, permission to retain metadata and existing destination
associations. The authorizer must return exactly True. No remote operations
or nested registry locking occur inside the coordinated scope. Neither
configuration nor remote state is frozen by the registry lock.

Add a dedicated persistence operation to ADR-067's mutation port. Validate
the expected current record and command, reject inactive owners and all
reserved targets, and invoke the current independent authorizer before
publication. Publish the new source and observed metadata, append the old
binding to historical_sources, and append an audit event with previous
and current bindings, actor, reason and UTC timestamp. Retain every other
field. No credentials, URL, branch, remote mutation or automatic retry.

Use record schema version three for migrated records. Versions one and
two remain readable without inventing historical events. Version three
contains lifecycle_history (which may be empty for a legacy active record)
and nonempty source_migration_history. Events must form a contiguous chain
ending at the current binding; previous bindings must equal the suffix
of historical_sources. Prior legacy reservations are preserved without
fabricating provenance. Existing uniqueness checks prohibit repeating
any reserved binding. Later lifecycle transitions preserve version three
and migration history. Ordinary updates cannot change migration history.
Inspection exposes the guarded audit history; no migration CLI is added.

Use existing single-record publication and readback. Definite prepublication
failure preserves the old record; failures after replacement may be
indeterminate, not evidence of rollback. A repeated command with a stale
previous binding is denied; reconcile uncertain outcomes before retry.
Prior planned work bound to the old source fails ADR-074's identity check.

## Considered Alternatives

- Infer migration from matching names: rejected because recreated sources
  and unrelated installations can share names or native IDs.
- Allow ordinary updates to change source bindings: rejected because it
  bypasses explicit authority and audit preservation.
- Write history in a separate file: rejected because independent publication
  could leave the binding and audit history inconsistent.
- Fabricate historical migration events for legacy reservations: rejected
  because their actor, time and rationale are unknown.
- Require live access to the old source: rejected because recovery may
  require a verified migration from an unavailable installation.

## Consequences

Explicit migration preserves registry identity and history without
implicitly authorizing checkout or replay. Operators must independently
verify target provenance and the appropriateness of retaining destination
associations. Local synthetic evidence cannot establish shared-storage
durability, actual forge identity continuity or live destination behavior.
No in-flight fencing or cross-deployment migration is introduced.

## Compatibility and Migration

Read legacy versions one and two unchanged. Upgrade only the affected
record during a successful explicit migration. Older readers that do not
understand version three fail closed; deploy compatible readers before
writing migrated records. No bulk rewrite or history truncation.

## Open Questions and Follow-Ups

- Provide trusted operational administrative composition and live verification.
- Integrate current eligibility and recovery checks with consequential work.
- Validate shared storage and actual migration under authorized controlled POCs.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-068](ADR-068-establish-audited-project-lifecycle-transitions.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
