# POC C follow-up: analyst disposition

Task [#179](https://github.com/wesley-dean/noctis-lorica/issues/179).
Operator-run disposable experiment, December 5, 2026; not a
test executed by the assistant. The supplied archive was inspected
locally. The following original byte digests were independently
computed:

| File | SHA-256 |
| --- | --- |
| triage.jsonl (175 events) | d07a4cd387246aee1a5d04c9f84e55d73df75e7035851c19632553dfa04284de |
| triage-v2.jsonl (477 events) | 8a72bb4439dee61d99dc0538a67db75208ffc4c4c8fdaceba84674dae1e637bc |
| openapi.json | 5535c82846c43f3178c98c4f0d2e6dd5f1c40476ca94663be5904bfa654eb906 |
| poc_c_triage_v2.py | aa2e571cebc5648a01b5abe2b1ebc60a3aea12e4cecbc9f11dc61e9fd86bf529 |

Retain the original operator archive independently. The accompanying
JSON is a compact selected projection of the observed fields, not
a byte-identical journal, full HTTP exchange or executable runner.
No credentials, raw schema, full response headers or unrelated
remote records are published. The captured schema digest matches
the recorded version 3.5.400 schema observation. API origin was
loopback HTTP; no production transport or role qualification.

## Analyst operations

The first run stopped on PATCH findings/4/ with active=false,
is_mitigated=true, an explicit mitigated timestamp, and
push_to_jira=false (HTTP 400; error keys message, mitigated, pro).
The operator's subsequent detail GET showed active=true,
verified=true, is_mitigated=false, mitigated=null. This is a
selected-field readback, not proof of no other remote effect.

The second run created a fresh Product Type 4, Product 3,
Engagement 3 (deduplication_on_engagement=true), Trivy Test 5
(type 395) and Semgrep Test 6 (type 396). Instance-local IDs are
not portable constants. Three Medium Trivy findings were IDs
7, 8, 9. The verified finding 7 remained active after its
verification PATCH; setting false_p=true and active=false on
8 also set is_mitigated=true and a mitigation timestamp. POST
risk_acceptance/ with accepted_findings=[9], decision A,
owner 1, expiration_date=null and reactivate_expired=false
created risk acceptance 2. Finding 9 became inactive and
risk_accepted=true, with that association. POST findings/7/close/
with duplicate=false, false_p=false, is_mitigated=true and
out_of_scope=false returned 200; finding 7 became inactive and
mitigated, retaining verified=true. These are manual analyst
actions in the experiment only.

## Reimports

All eight successful responses explicitly reported
deduplication_complete=true; seven sync, one async_wait
(empty Semgrep reimport). Each had one correlated new history
record. All nine import/reimport intents, including malformed,
used explicit conservative flags as recorded in ADR-107.
No initial async_wait was tested here.

| Observation | Test | New history | Finding IDs |
| --- | ---: | ---: | --- |
| Initial Trivy | 5 | 13 | 7, 8, 9 |
| Initial Semgrep | 6 | 14 | none |
| Verified identical | 5 | 15 | 7, 8, 9 |
| Mitigated identical | 5 | 16 | 7, 8, 9 |
| Reduced | 5 | 17 | 7, 8, 9 |
| Valid empty | 5 | 18 | 7, 8, 9 |
| Returning positive | 5 | 19 | 7, 8, 9 |
| Independent Semgrep | 6 | 20 | none |

The reduced control retained one result from the positive SARIF
(source digest 839c95a479c3b3a72144e5ff02cb88b4f031c2dfc7aee34604617fe5292bc5bd;
derived digest 4937247d2b8864e855d70ceaf66a3b1cf6e407a4f6311be3d400dbda31fa3317).
It changes report scope, not a freshly scanned source revision.
The original empty Trivy and Semgrep reports retain their POC B
digests. The reduced and empty reimports had no affected finding
IDs; the returning positive affected 8 and 9, not 7. Selected
finding identities and dispositions persisted across all these
observations; risk acceptance 2 retained exactly finding 9.
Empty Semgrep added only its own history. This does not qualify
overlapping positive cross-stream findings.

The missing-report control deliberately made no submission.
Malformed Trivy reimport returned 400. Before/after selected
finding and history observations were unchanged for both streams
in both controls. No closure-enabled, risk-expiry, concurrent
writer, positive Semgrep, production permission or TLS test was
performed. These results establish the conservative candidate
policy, not general compatibility or remediation safety.

See [ADR-135](../../../../doc/adr/ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md).
