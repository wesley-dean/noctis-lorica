# ADR-107: Establish Empirical DefectDojo Identity and Completion Contract

Date: 2026-12-04

## Status

Accepted

## Context

Task #168 characterizes DefectDojo 3.5.400 using explicitly authorized
operator-run POC C experiments. ADR-023 and ADR-027 require stable native
identity, preservation of analyst decisions, and conservative reconciliation.
ADR-086 and ADR-087 establish configuration and scoped transport but do
not qualify live integration. The selected empirical records and limitations
are preserved in [POC C evidence](../../tests/fixtures/empirical/defectdojo/README.md).

## Decision Drivers

- Use the observed native context, Test and import-history identities.
- Preserve human disposition and independent analyzer streams.
- Distinguish remote activity from independently established completion.
- Do not generalize a disposable experiment to production authority,
  TLS, concurrent operation, arbitrary scanner reports or other versions.

## Decision

Use the tested API v2 endpoints and Token authentication as the initial
version-specific candidate contract for 3.5.400. Verify the installed
identity and required behavior; unsupported or contradictory evidence
fails closed. Preserve ADR-086 HTTPS and ADR-087 scope, deadlines,
disclosure, pagination and no-retry requirements. The POC used loopback
HTTP only; it does not authorize HTTP in the reference integration.

Use Product Type lookup by name, Product lookup by name_exact, Engagement
lookup by product and name, and Test lookup by engagement and title as
candidate occupancy queries. Independently validate exact names, numeric
native IDs and required parent associations. Use native detail endpoints
for bound objects; a name is never authority to adopt, provision or
replace a binding. Treat missing, duplicate, contradictory, incomplete
or unauthorized observations conservatively. The POC exercised small
single-page lists only, not multi-page traversal, collision races,
case-folding, rename or deletion. ADR-014 and ADR-027 remain governing.

Provision context explicitly using authorized JSON requests and confirm
returned identity by retrieval. Initial multipart import uses the native
Engagement ID and stream-specific test_title; subsequent multipart
reimport uses the exact bound native Test ID. Do not use implicit
auto_create_context. For this version, scan_type SARIF accepted original
MegaLinter Trivy positive and empty reports and Semgrep empty reports.
Native parser-created Test types differed by analyzer; do not hardcode
their numeric IDs or substitute type name alone for a binding. Positive
Semgrep and other report signatures remain unqualified.

Retain minimum_severity Info for the tested baseline and explicitly
supply verified=false, close_old_findings=false,
close_old_findings_product_scope=false and push_to_jira=false.
Supply do_not_reactivate=true for reimport. The tested reimports
preserved finding IDs, selected hashes and an analyst's verification
flag, including reduced and empty reports. These observations do not
prove every disposition, reactivation, severity or cross-stream
deduplication behavior. Do not send missing or failed scanner evidence
as an empty report. Continue to select only independently complete
eligible individual SARIF under ADR-027 and ADR-106.

Adopt async_wait as the initial candidate import execution mode, with
independent bounded deadlines. The experiment observed sync imports and
reimports, and async_wait reimports for empty Semgrep and positive
Trivy, all with deduplication_complete=true. Initial async_wait import
was not exercised. Require the explicit Boolean true, verified
correlation to the intended native context and Test, unique new matching
import-history record, and consistent independently retrieved remote
evidence before confirming completion. HTTP 201 alone, a statistics
object, unchanged findings, or mere Test existence is insufficient.
Missing or contradictory evidence remains indeterminate. Do not infer
server completion from a client timeout or poll count.

Persist a fresh unique build_id and intended native stream, generation,
artifact digest and parameters before each submission. It is an
operation correlation value, not a server-enforced idempotency key or
a substitute for application-owned provenance. Reconcile response loss
through bounded read-only Test and test_imports queries and consistent
finding observations. The recorded disconnected reimport produced
exactly one new history record with the intended build_id while the
Test still reported the preceding build_id. Do not require the Test
build_id alone to identify the attempt; do not treat the matching
history record as proof of completed deduplication. A matching record
prohibits blind retry; no match is not proof of no mutation, and
multiple or inconsistent matches require operator reconciliation.
Do not invent exactly-once delivery or a completion signal in history.

The selected POC journals are offline evidence fixtures, not raw
provider responses or replayable mutation commands. Preserve their
recorded distinctions and test the evidence invariants without
credentials or live requests. Production transport and operation
implementation remain separate approved tasks.

## Considered Alternatives

- Adopt by name or use implicit context creation: rejected because
  names alone cannot establish authorization or identity.
- Treat repeated reimport as exactly-once delivery: rejected because
  repeated uploads generated distinct import history even when findings
  were unchanged.
- Confirm completion from HTTP acceptance or a matching history record:
  rejected because the disconnected operation lacked an observed
  completion indicator.
- Extend all observed behaviors to every parser or version: rejected
  because the controls establish only a narrow empirical contract.

## Consequences

Later adapter tasks have concrete endpoint, identity, field and
completion evidence. Conservative reconciliation may require operator
intervention after a lost response even when an import is visible.
No production adapter, transport change, schema migration, live
credential configuration or permission grant is introduced here.

## Compatibility and Migration

No application wire or persistent schema changes. Existing ADR-086 and
ADR-087 constraints remain in force. Compatibility is limited to the
observed disposable 3.5.400 API and tested report/operation shapes.
A production release requires separate integration and permissions
qualification. A different version or untested response shape requires
reviewed evidence rather than automatic fallback.

## Open Questions and Follow-Ups

- Qualify least-privilege provider permissions, HTTPS and the reference
  transport against the intended deployment.
- Exercise multi-page lists, name collisions, rename/deletion, competing
  writers, stale attempts, and ambiguous provisioning and initial imports.
- Qualify positive Semgrep, other parser signatures and human dispositions
  beyond the observed verification flag.
- Determine whether independent deduplication completion evidence can be
  obtained after response loss. Until established, retain ambiguity.
- Evaluate the existing uploader under ADR-027 and ADR-036; no decision
  about reuse or replacement is made by this POC.
- Implement occupancy, provisioning, multipart upload and recovery in
  their separately approved technical tasks.

## Related Decisions

- [ADR-014](ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
- [ADR-023](ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-035](ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-086](ADR-086-establish-defectdojo-consumer-instance-configuration.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
