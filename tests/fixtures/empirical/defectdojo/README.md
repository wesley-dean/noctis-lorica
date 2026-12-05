# DefectDojo empirical evidence (POC C)

Task [#168](https://github.com/wesley-dean/noctis-lorica/issues/168)
records the authorized operator-run disposable DefectDojo 3.5.400
experiments conducted on 2026-12-04. See
[ADR-107](../../../../doc/adr/ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md).
These fixtures are selected request, response and observation projections
from the supplied journals, not full HTTP exchanges. They were retrieved
as text from the supplied files and stored with a terminal newline; original
byte identity is not independently asserted. The recorded schema digest
is a runner observation, not an independently computed digest here.

## Provenance and boundaries

The operator initialized a standalone Compose project with Django and
Nginx images tagged 3.5.400, then ran the two POC scripts locally with
an API token retained on the execution host. The recorded API origin
was http://127.0.0.1:18080, and the generated API v2 schema reported
3.5.400. Both journals record schema SHA-256
5535c82846c43f3178c98c4f0d2e6dd5f1c40476ca94663be5904bfa654eb906.
No production instance was authorized or contacted by these experiments.
The effective provider role and negative permission cases were not
independently established. Successful operations demonstrate permission
for the tested principal only. No TLS or production network qualification
is claimed. The scripts are exploratory tools, not the reference adapter.

The runner reports archive checksums matching the POC B manifest for
the empty and findings controls. Original individual SARIF digests are
in the fixture_inputs event. The reduced Trivy control is deliberately
derived, not original scanner output; malformed input is also a
deliberate negative control. No aggregate SARIF was imported.

The journals contain 172 baseline and 46 follow-up events. Review of
the recorded keys and unique string values found only disposable
identifiers, selected fields, public CVE IDs, digests, counts, dates,
loopback origin and fixed labels; no credentials or arbitrary remote
error messages are included. This is a review of these selected
projections, not a general secret-detection guarantee. Retain the
operator's original journals and schema independently if needed.
No raw response headers, unselected remote fields or full schema are
published here.

## Recorded API observations

All paths below are relative to /api/v2/. GET and POST requests used
Token authentication as reported by the operator's local runner.

| Operation | Observed request and result |
| --- | --- |
| Schema | GET oa3/schema/?format=json; 200, version 3.5.400 |
| Product Type | GET product_types/ with name and limit=100; count 0 then 1; JSON POST name returned 201, ID 2; detail GET 200 |
| Product | GET products/ with name_exact and limit=100; count 0 then 1; JSON POST name, description, prod_type returned 201, ID 1; detail GET 200 |
| Engagement | GET engagements/ with product and name; count 0 then 1; JSON POST product, name, target dates, status, engagement_type, deduplication_on_engagement returned 201, ID 1; detail GET 200 |
| Test | GET tests/ with engagement and title before creation; count 0; detail GET tests/1/ and tests/2/ returned 200 |
| Import | Multipart POST import-scan/ with engagement and test_title; 201 |
| Reimport | Multipart POST reimport-scan/ with test; 201 for valid observed responses |
| Findings | GET findings/ with test; selected finding records |
| History | GET test_imports/ with test; selected native history records |
| Analyst verification | PATCH findings/1/ with verified=true and push_to_jira=false; 200 |
| Malformed report | POST reimport-scan/; 400, selected history and finding IDs unchanged |

All observed listings are small single-page results. The journals
preserve count and selected rows, not raw next/previous URLs or all
response fields. No full pagination, case-insensitive filtering,
provider role boundary, rename, deletion or adoption test is claimed.

## Import and reimport sequence

| Operation | Test | New history ID | Findings | Mode |
| --- | ---: | ---: | ---: | --- |
| Trivy initial | 1 | 1 | 3 | sync |
| Semgrep initial | 2 | 2 | 0 | sync |
| Trivy identical | 1 | 3 | 3 | sync |
| Trivy after verification | 1 | 4 | 3 | sync |
| Trivy subset | 1 | 5 | 3 | sync |
| Trivy empty | 1 | 6 | 3 | sync |
| Semgrep identical | 2 | 7 | 0 | async_wait |
| Trivy positive follow-up | 1 | 8 | 3 | async_wait |
| Trivy response unobserved | 1 | 9 | 3 | sync |

The first journal records 64 GET 200, ten POST 201 (three context
creations and seven imports/reimports), one PATCH 200 and one POST
400. The follow-up records 19 GET 200 and one POST 201, plus a
separate mutation whose HTTP response was deliberately unobserved.
All eight observed successful import responses report the Boolean
deduplication_complete=true. The final disconnected attempt has
no observed response status or completion field.

The original positive Trivy report yielded three Medium findings
with native IDs 1, 2 and 3 and three corresponding CVE IDs. The
two analyzer Tests have distinct Test types (395 and 396 in this
instance); these numeric IDs are instance-specific. The original
Trivy findings were retained across reimport with automatic closure
disabled and the selected verification flag on finding 1 remained
true. The empty Semgrep Test remained empty. This demonstrates the
tested operations, not general protection for every analyst
disposition, rule, finding type or concurrent writer.

Repeated import operations produced distinct history records despite
unchanged finding identity. The follow-up's deliberately disconnected
request had exactly one new history record (9) matching its unique
build_id; selected finding records were unchanged. The Test detail
still reported the preceding positive-async-wait build_id. No
independent deduplication completion was established after response
loss. There was no retry. History visibility alone does not prove
completion or exactly-once behavior.

## Offline regression fixtures

The JSONL journals preserve actual selected records and event order.
The offline tests verify recorded invariants, including identities,
conservative fields, counts, import-history progression, analyst
verification and the distinction between observed response completion
and an unobserved response. They do not execute DefectDojo, validate
raw HTTP framing, authorize production operations, or implement the
consumer. Subsequent adapter tests must use the appropriate evidence
and explicitly synthetic negative cases, not pretend they are live
observations.

Additional qualifications and follow-up constraints are recorded in
ADR-107. The disposable instance can be removed after evidence
preservation is accepted; retain the original operator evidence.

## Analyst disposition follow-up

Task #179 extends this baseline with the [December 5 triage evidence](triage.md)
and ADR-135. The selected follow-up does not change production policy or
qualify closure-enabled behavior.
