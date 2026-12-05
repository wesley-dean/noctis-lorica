# ADR-111: Establish Stable Recurring DefectDojo Engagement Provisioning

Date: 2026-12-04

## Status

Accepted

## Context

Task #172 completes the Product/Engagement provisioning technical
story. ADR-027 requires stable native context identity across recurring
runs. ADR-109 and ADR-110 establish a shared destination-project lock
and durable Product creation or adoption intent. ADR-107 records the
operator-run DefectDojo 3.5.400 context creation observations.

## Decision Drivers

- Preserve one stable context per project and consumer instance.
- Verify the bound Product before any context association.
- Prevent duplicate creation and name-based adoption across streams.
- Preserve ambiguity across remote and local failure boundaries.

## Decision

Compose the existing trusted ProductProvisioner with an independent
EngagementPlan and current local context authorizer. The plan contains
the exact current provision ProjectWork, independently selected native
Product Type ID and configured Type name, configured recurring
Engagement name, and explicit initial target dates. Names use the
ADR-086 bound; dates must be canonical ISO calendar dates with end
not preceding start. The trusted composition establishes the actual
current configured name, approved date interval, destination scope,
provider visibility, syntax and collation. Do not derive dates from
ambient time or silently extend an existing Engagement.

Acquire the same destination-project lock before any registry
transaction and hold through verification, intent, remote operation,
registry update, outcome and release. Do not take a nested Product
lock or hold the global registry lock across HTTP. Require a valid
confirmed or adopted Product intent matching the current native
Product binding and independently selected Type ID. An unresolved,
missing or mismatched Product does not authorize context creation.

Use a separate permanent engagement-provision-<scope hash>.json
record directly under runs/ using the same deployment, storage,
consumer and project scope as ADR-109. The version-one closed record
contains scope, fixed parent Product ID, state, intent and native ID.
Explicit first-use initialization requires current eligibility,
resolved Product intent, no existing or retired context or partial
current stream association, and independent evidence that no earlier
context intent is missing. Never reset absent or unresolved history.
Retain these records independently of individual run retention.

For every admitted operation, independently verify Product Type and
native Product details. For a confirmed context, retrieve only its
exact native Engagement ID; verify ID, Product parent, valid name,
In Progress status and Boolean deduplication_on_engagement true.
Allow an observed rename, but never alter dates, status, name or
deduplication settings to force reuse. Missing, conflicting or
unexpected policy evidence remains indeterminate.

For a new context, exhaust the scoped engagements/ list query using
the native Product ID and configured name. Any returned row,
including a single exact match, blocks unbound creation; no implicit
adoption or inferred ownership is permitted. Incomplete pagination
or errors also block. A filtered absence alone cannot prove global
visibility or provider collation; require independent current
authority and naming compatibility.

Recheck exact current registry record, Product binding and independent
authority. Publish durable running intent with unique attempt UUID,
request ID, source binding and exact POST fields. Recheck again
before submission. Use one separately authorized POST engagements/
with native product, name, target_start, target_end, status In Progress,
engagement_type CI/CD and deduplication_on_engagement true, matching
the observed POC C creation request. Require HTTP 201 and exact
returned native ID, name, parent, status and deduplication flag;
corroborate these with a separately authorized detail GET. The
evidence does not establish behavior of other lifecycle or
deduplication policies, or independent date/type readback; those
request fields are retained as submitted, not asserted as verified
remote fields.

Reenter the short registry transaction and verify current authority,
unchanged record, exact Product association and absence of any
current/historical reservation of the new native context ID. Append
only the context ConsumerBinding through the protected writer.
Publish confirmed with native ID only after verified registry
publication and normal release. Preserve the original intent.

As under ADR-109, a local guard denial after durable intent is recorded
as no_effect and blocks further automatic attempts. After possible
submission, any ordinary error, rejected response, inconsistent
identity, revoked permission or failed registry publication becomes
indeterminate. Interrupted execution may leave running intent.
Any uncertain outcome publication or lock release requires inspection
and reconciliation. Do not retry, reset, recreate or compensate by
deleting remote objects. No name-based adoption or remote update is
introduced.

## Considered Alternatives

- Recreate an Engagement per run: rejected by ADR-027's stable
  recurring identity requirement.
- Use the analyzer-stream lock alone: rejected because the context
  is shared across streams.
- Hold global registry coordination during HTTP: rejected by ADR-074.
- Adopt by configured name: rejected because a name is not ownership.
- Automatically extend target dates or reopen a closed context:
  rejected because such mutations are outside the tested contract.

## Consequences

Existing contexts are reused through native identity, including
observed renames. Strict parent and policy checks can block work
requiring operator reconciliation. Explicit initial dates and
current authority remain composition responsibilities. Synthetic
local tests exercise the scoped client, real registry and intent
storage; provider pagination, lifecycle and cross-runner coordination
remain unqualified.

## Compatibility and Migration

No existing registry, plugin, Product-intent or configuration schema
changes. The additional permanent context intent is required before
first creation and must survive run retention, backups and recovery.
No new CLI, automatic phase scheduling, implicit adoption, date
extension or reconciliation command is introduced.

## Open Questions and Follow-Ups

- Qualify remote lifecycle and date behavior, visibility, collation,
  exact production permissions and shared storage.
- Implement explicit shared-intent reconciliation separately.
- Compose stable Test associations and delivery with verified Product
  and Engagement identities and current authorization.

## Related Decisions

- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-086](ADR-086-establish-defectdojo-consumer-instance-configuration.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-108](ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-110](ADR-110-establish-explicit-native-defectdojo-product-adoption.md)
