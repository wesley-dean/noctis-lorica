# ADR-081: Enforce Discovery Restrictions Before Inventory Admission

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires explicit namespace and repository scope. ADR-026 separates
expected exclusions from incomplete required work. ADR-031 treats repository
metadata and retention authority as sensitive. ADR-072 defines a pure source
policy predicate, and ADR-080 provides exact account/namespace dispatch.
Task #145 applies these boundaries before admitting observations for registry
eligibility. A visible source is not necessarily permitted for retention.

## Decision Drivers

- Avoid remote reads for provably excluded namespaces.
- Prevent disallowed repository metadata from reaching downstream inventory.
- Preserve partial failure evidence without retaining rejected identities.
- Require independently current observation and retention authorization.

## Decision

Extend the dispatcher rather than adding an optional downstream filter.
Continue enumerating only explicitly configured namespaces and requiring
the exact independent request grant. Before selection, credential resolution
or invocation, skip a scope if its account include list is empty or an
exclusion is exactly star or the literal namespace followed by slash-star.
These conditions prove that every candidate is disallowed under ADR-072.
Do not attempt general glob satisfiability or infer authorization for
any unlisted namespace. Other patterns are applied to normalized rows.
The existing adapter contract is namespace-scoped, not a repository-filter
pushdown contract. A trusted operator must independently authorize the
metadata read for the whole requested namespace; if that authority is
absent, deny the attempt. No arbitrary repository read is authorized by
the fact that a namespace is listed.

For each correlated normalized row, revalidate the observation and construct
its scoped source identity and metadata. Apply ADR-072 against the same
current validated effective configuration snapshot. Record expected policy
denials without retaining rejected rows. Only an admitted policy result
may reach the independent authorize_observation collaborator, which must
verify provenance, freshness, current source authority and permission to
retain the exact observation. Require exactly True. Supply a copy to avoid
callback mutation of admitted data. No grant, credential value, URL or
source metadata from rejected rows appears in the result.

Retain fixed aggregate exclusion reason/count records in each protected
attempt, sorted by reason; wholly skipped namespaces carry a fixed attempt
reason instead of invented row counts. No rejected repository identifiers,
paths, branches, revisions or raw exception messages are retained. Counts
and attempt scopes remain sensitive administrative metadata and are not
automatically authorized for external publication. The result is in-memory
only; no durable inventory, checkout or registry changes occur.

Expected policy exclusions do not change successful enumeration to failure.
Invalid observations, scope mismatches and denied/unavailable independent
retention authority make required work incomplete, even if other rows
remain admissible. Partial enumeration remains partial even if every
returned row was excluded. A failed attempt never implies empty coverage.
Shared integrity failures retain ADR-080 stop semantics. Unexpected
composition exceptions are not silently classified as expected exclusions.
No implicit fallback or relaxation of policy occurs. Current authorization
must be checked again before subsequent consequential work.

## Considered Alternatives

- Return unfiltered observations and rely on callers: rejected because
  omission of a downstream check could admit unauthorized metadata.
- Persist a full per-repository denial log: rejected because rejected
  identifiers and metadata can themselves violate retention restrictions.
- Derive arbitrary namespace glob satisfiability: deferred because a
  false proof of full exclusion could conceal required work.
- Treat retention denial as a legitimate policy skip: rejected because
  unexpected inability to retain required evidence is incomplete work.
- Push arbitrary repository patterns into vendor requests: deferred
  because the existing normalized wire contract does not guarantee
  vendor-side filter equivalence or support.

## Consequences

The dispatch interface now requires independent retention authorization.
Excluded metadata is absent from returned candidate inventory; fixed
counts preserve evidence without revealing rejected source identities.
Adapters may still need to enumerate authorized namespace metadata and
resolve revisions before filtering; the invocation authorizer must allow
that read scope, and a stricter deployment must deny the request if the
adapter cannot constrain it sufficiently. No policy match proves remote
authorization or permits checkout/export. Offline tests exercise synthetic
subprocesses, prequery skips, exclusion precedence and denied retention;
live permission and actual data isolation remain separate.

## Compatibility and Migration

No deployment, registry or wire protocol change. Existing dispatcher
callers must supply authorize_observation explicitly. Existing per-attempt
results add an exclusion tuple with an empty default. No durable record
format or new dependency is introduced.

## Open Questions and Follow-Ups

- #146 consolidates only admitted observations and their access references.
- #150 accounts for complete, partial, failed and skipped namespace coverage.
- #151 governs durable inventory and run outcomes.
- Verify real authorization, retention and deployment isolation in POC E.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-080](ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
