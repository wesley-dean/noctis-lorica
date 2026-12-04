# ADR-073: Establish Authorized Source Metadata Reconciliation

Date: 2026-12-04

## Status

Accepted

## Context

ADR-012 preserves project identity through authorized renames and transfers
within one forge installation. ADR-013 and ADR-016 protect lifecycle and
historical reservations. ADR-060 stores only namespace, name and upstream
archive status as durable source metadata; access URLs and accounts are
separate. ADR-067 provides coordinated single-record updates and ADR-072
defines the current source-policy predicate. Task #124 composes these
contracts without introducing registration or binding migration.

The same path may be recreated under a new native ID, or an unrelated
installation may return the same native ID. A repository transfer can
change authorization. An old observation, a successful read or a matching
path is insufficient evidence to update a durable project record.

## Decision Drivers

- Preserve immutable UUID, source binding, name allocation and consumer
  associations through authorized source metadata changes.
- Reuse existing protocol validation, current policy and coordinated
  publication rather than inventing a second registry mutation path.
- Keep access metadata transient and fail closed on denied or stale scope.
- Avoid remote calls while holding registry coordination.

## Decision

Provide a pure-observation reconciliation use case over the existing
RegistryWriter port. The trusted caller supplies the exact discovery
OperationContext, a normalized repository observation with independently
verified provenance, and a current-configuration collaborator. Reuse
ADR-044 repository observation validation to check canonical namespace,
name, URL, branch, source state and observed flags; this is not a substitute
for the correlated request/response boundary or endpoint verification.

Within one registry transaction, obtain current effective configuration
and evaluate ADR-072 for the observed source and explicit account.
Do not accept a previous policy decision or automatically select another
account. Identify the current owner only by installation/native ID.
If there is no current owner and no historical reservation, return no
match without registering anything. A historical reservation is a conflict,
not an alias or opportunity to recreate a project. Refuse inactive owners
and deployment mismatches; routine reconciliation never restores an
archived or deleted record.

For an existing active owner, require a separately injected trusted
authorizer to return exactly True for the complete owner, context and
immutable candidate. It must establish current permission to retain
metadata, observation freshness and provenance, and endpoint/account
authority. It must not perform network I/O or nested registry mutations
under the lock. Configuration and remote state can still change between
check and publication; the lock coordinates registry writers, not the
operator's settings or remote forge.

Publish only the replacement of SourceMetadata using the existing
expected-record update. Preserve every other field including lifecycle
history and current and historical consumer bindings. Identical metadata
is an authorized no-op. Return the resulting record and transient
observed URL and default branch; do not persist either. The observed
canonical path derives from namespace and name. No checkout authorization,
availability inference, explicit rebinding, remote destination rename,
or automatic onboarding is performed. Treat success only after normal
transaction exit; reconcile uncertain publication as required by ADR-067.

## Considered Alternatives

- Match by path or bare native ID: rejected because recreation and other
  installations can produce false identity continuity.
- Extend the registry schema to cache access URLs and branches: rejected
  because ADR-060 intentionally separates source identity from access data.
  Later durable discovery observations have their own governed task.
- Reuse a cached authorization decision: rejected because transfers and
  configuration changes can revoke scope.
- Update inactive records or implicitly create unmatched projects:
  rejected because lifecycle and registration are separately governed.

## Consequences

A rename or authorized transfer updates one record without changing its
UUID, allocated name, destination associations or reservations. Denied
transfers leave the record unchanged. Unknown sources are not automatically
registered. Current configuration checks and authorization callbacks must
be composed by trusted callers; the use case does not establish actual
remote identity continuity or distributed freshness. Local synthetic tests
exercise the real registry writer on isolated storage but cannot establish
shared-storage behavior or live forge/DefectDojo compatibility.

## Compatibility and Migration

No registry or plugin protocol schema changes. Existing version-one and
version-two records remain readable. Durable URL and branch storage is
not added; task #151 governs later durable observation evidence.

## Open Questions and Follow-Ups

- #130 establishes current lifecycle and authorization eligibility guards.
- #132 establishes explicit source binding migration and history.
- #148 integrates discovery and registry reconciliation; #151 persists
  durable discovery observations.
- POC D and authorized live integration remain necessary.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-060](ADR-060-establish-version-one-project-registry-domain-records.md)
- [ADR-067](ADR-067-establish-coordinated-single-record-registry-mutation.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
