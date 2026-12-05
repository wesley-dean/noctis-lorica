# ADR-136: Establish Conservative DefectDojo Import Policy Mapping

Date: 2026-12-05

## Status

Accepted

## Context

Task #180 implements the conservative policy established by ADR-107
and ADR-135. ADR-086 accepts a broader lexical severity vocabulary
without asserting provider filtering compatibility. ADR-116 selects
original independently corroborated individual SARIF; neither settings
nor a selection value alone authorizes remote submission.

## Decision

Provide a pure adapter-local mapper that receives closed DefectDojo
settings, the exact independently chosen generation, stream and
installed version, a trusted SelectedSarif from ADR-116, and an
explicit Boolean indicating a recurring rather than initial import.
Reparse settings; reject all unqualified severity values at this
boundary, including otherwise lexically valid Low through Critical.
Keep the existing configuration schema and Info default unchanged.

Require the exact supported installed version 3.5.400 and matching
project, scanner and analyzer scope, original individual report path,
candidate parser identity, byte digest, bounded bytes and attributable
result count. Reject missing, unsupported, inconsistent or failed
selection. Recheck the bounded report shape using the same existing
candidate predicates, including the restriction to positive Trivy.
The trusted caller must independently establish the actual selection,
immutable publication, source identity, authority and current
coordination. Direct construction of a SelectedSarif or matching its
digest is not proof of publication or eligibility. A complete individual
stream within a partial scan remains independently eligible; never
fabricate an empty result for an incomplete stream.

Return fresh scalar policy fields only: scan_type SARIF,
minimum_severity Info, verified=false, close_old_findings=false,
close_old_findings_product_scope=false, push_to_jira=false and
auto_create_context=false. Include do_not_reactivate=true for reimport
only. These fields are identical for complete positive and empty
observations. Do not take caller field overrides. The eventual
submission boundary must derive the exact native destination fields,
durable attempt correlation and completion mode separately and must
not merge arbitrary fields over these constants.

No remote requests, credentials, native Test creation, disposition
mutation, aggregate report selection, completion or remediation
assessment are implemented here. A mapping does not authorize a
submission. Preserve all native identity, ordering, recovery and
completion rules under ADR-093, ADR-094, ADR-107, ADR-113 and ADR-134.

## Considered Alternatives

- Honor every syntactically valid severity immediately: rejected
  because the controlled evidence qualifies Info only.
- Infer closure or change verified/reactivation from zero results:
  rejected because a valid empty observation is not remediation.
- Accept arbitrary overrides or a report path: rejected because that
  breaks closed policy and independent selection boundaries.
- Fold transport or native binding into the mapper: rejected because
  those responsibilities need separate guarded implementation.

## Consequences

The approved initial and recurring import tasks can reuse one
deterministic mapper. Non-Info settings may parse but fail policy
mapping until separately qualified. No automated analyst actions are
introduced. Independent stream eligibility remains the responsibility
of the selector and trusted composition.

## Compatibility and Migration

No configuration schema, registry, checkpoint or plugin protocol
changes. No live provider execution is claimed by this implementation.
The empirical boundary is the tested 3.5.400 version and eligible
report shapes; other policies and versions require reviewed evidence.

## Related Decisions

- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-086](ADR-086-establish-defectdojo-consumer-instance-configuration.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-114](ADR-114-select-scoped-native-defectdojo-multipart-transport.md)
- [ADR-116](ADR-116-establish-bounded-individual-sarif-selection.md)
- [ADR-135](ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md)
