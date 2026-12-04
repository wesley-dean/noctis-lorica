# ADR-082: Consolidate Admitted Discovery by Stable Source Identity

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires one source per stable installation/native ID, even
when several accounts discover it. ADR-012 separates application identity
from mutable paths, endpoints and access accounts. ADR-072 defines
declared source restrictions and ADR-081 admits only independently
authorized observations. Task #146 consolidates those observations before
credential selection and registry reconciliation.

Accounts can observe different metadata or revisions of the same source
during a run. Declaration order, a preferred account, or the appearance
of a newer path cannot establish which observation is authoritative.
A partial dispatch does not establish complete inventory.

## Decision Drivers

- Group by exact stable installation and opaque native identity.
- Preserve independently admitted access references without expanding scope.
- Withhold inconsistent observations rather than select arbitrary metadata.
- Preserve valid independent work and explicit incomplete outcomes.
- Avoid credentials, remote calls and registry mutation in consolidation.

## Decision

Provide a pure consolidate_discovery operation over one trusted admitted
DiscoveryDispatch and current validated ForgeConfiguration. The caller
owns input provenance, independently established observation and retention
authority, and ensures the dispatch belongs to one run. Reject mixed
deployments, invalid attempt envelopes, duplicate request identifiers,
duplicate configured instance/account/namespace attempts, and repository
rows attached to failed or excluded attempts. Do not infer authority
from a constructed data class or a scope reference.

Revalidate each normalized row and apply current ADR-072 policy to its
exact original context. Invalid or newly disallowed rows contribute fixed
aggregate reason/count evidence, without their identities or metadata.
Such rejection makes consolidation incomplete. Previously admitted
retention authority must still be independently refreshed before later
retention and consequential operations. No raw credential or grant is
returned; no other configured account is added by inference.

Group by the immutable SourceBinding pair (forge_instance_id, native_id).
Every admitted observation in a group must have exactly equal normalized
metadata, including canonical name, namespace, clone URL, branch, source
state, revision, archive, fork and nonpublic flags. No field-wise union,
case folding, inferred freshness, or preference for resolved evidence over
unresolved evidence. A duplicate identity within one attempt is also
ambiguous. Withhold the entire conflicting group, returning an explicit
protected source conflict and fixed reason. Do not retain conflicting
alternatives in the consolidated result. Independent groups remain usable.
Path matching does not establish identity; different native IDs remain
different even if a path is reused. Registry reconciliation separately
handles historical reservations, name collisions and current source
authority.

Return immutable consistent sources with their original admitted discovery
contexts ordered lexically by configured instance, account, namespace
and request ID. Order sources and conflicts lexically by installation
and opaque native ID. This is deterministic grouping order, not account
preference or checkout selection. Provide a fresh normalized row projection
for later use. Preserve the dispatch completion flag; any conflict or
rejection makes overall consolidation incomplete. Original dispatch
coverage and exclusions remain separate, and incomplete work never becomes
complete through grouping. Source identities, scope references and counts
remain protected administrative evidence. No durable publication occurs.

## Considered Alternatives

- Group by path, name, or bare native ID: rejected because rename,
  recreation and distinct installations would produce wrong associations.
- Last writer wins or prefer an account: rejected because account order
  and observation order are not proof of metadata freshness or authority.
- Merge resolved and unresolved revision evidence: rejected because the
  observations may represent a changed repository state.
- Reject every source on a single identity conflict: rejected because
  independent consistent work can proceed under ADR-026.
- Add all configured accounts as possible access references: rejected
  because visibility, configuration and credential availability are
  not independent authority for the exact source.

## Consequences

Consistent overlapping observations produce one candidate while retaining
their exact admitted access references. Conflicts caused by legitimate
remote changes still require fresh independently authorized observation;
there is no automatic retry or selection. The conservative exact equality
rule may withhold a source that a later attempt could resolve. Pure
grouping tests demonstrate identity, conflict and policy boundaries, not
actual remote freshness, live permission or one completed scan.

## Compatibility and Migration

No registry, deployment or wire schema change. The existing admitted
dispatch API remains intact. Consolidated inventory is an in-memory
application model only; durable formats and credential preference remain
separate.

## Open Questions and Follow-Ups

- #147 selects an authorized checkout reference using current policy.
- #148 reconciles consistent source observations with registry identity.
- #150 and #151 account for incomplete coverage and durable outcomes.
- Verify representative live overlapping accounts and rename behavior.

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-081](ADR-081-enforce-discovery-restrictions-before-inventory-admission.md)
