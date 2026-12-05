# Scoped DefectDojo HTTP client

[ADR-087](adr/ADR-087-establish-scoped-defectdojo-http-transport.md) establishes a standard-library adapter-local
transport. The application core and read-only forge clients are unchanged.

Construct one client per independently authorized attempt with current
[settings](defectdojo-configuration.md), the scoped child environment
from ADR-047, and an exact tuple of permitted GET/POST API-relative paths.
The scope must be supplied by trusted operation composition; the transport
does not issue grants, verify remote user identity, or infer authorization
from configured credentials. Query filters and JSON bodies also require
independent operation-level authorization.

The client preserves the configured origin and deployment/API prefixes,
uses certificate and hostname verification and the configured HTTP I/O
timeout, and sends only the selected injected credential using the
candidate Token authentication scheme. It does not use ambient proxies,
follow redirects, or automatically retry any request. Request and response
JSON are bounded to 8 MiB, with strict response framing, duplicate-member
rejection and the existing disclosure guard. Raw remote response bodies
and headers do not appear in diagnostics. The client is not serializable;
guarded decoded response objects are transient untrusted evidence, not
safe to log or persist wholesale.

| Outcome | Interpretation |
| --- | --- |
| local_failure | Local scope, input, credential or pre-request failure; no submission established |
| read_failure | Unsuccessful or unverifiable GET |
| http_rejection | Observed 4xx other than 408; not proof of unchanged remote state |
| indeterminate | Attempted POST with transport failure, 408, 3xx, 5xx or invalid success evidence |
| AcceptedSubmission | Guarded 200, 201, 202 or empty 204 response; never verified completion |

A 429 blocks further requests on that client. Reconcile uncertain mutations
before any retry. A new client requires fresh authority and credential
resolution. The operation layer owns durable intent and verified remote
completion; this transport alone cannot establish either.

The initial GET pagination contract is a candidate DRF limit/offset
shape with count, next, previous and results. It uses fixed 100-item
pages and at most 1000 pages, rejects changed counts and mismatching
next links, and reconstructs the target rather than following links.
Normal exhaustion is necessary for complete traversal, not proof of
a consistent remote snapshot. An installed API that caps page size
differently or emits a different link shape fails closed.

Ordinary POST accepts JSON objects. Native identity, installed-version
permissions, actual pagination and semantic completion remain separate
boundaries. No live reference-client compatibility is claimed.

[ADR-107](adr/ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md) records the bounded operator-run POC C evidence for DefectDojo 3.5.400. These observations support later implementation; they do not qualify this reference client against the live API or modify its transport and authorization constraints.

[ADR-108](adr/ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md) defines the separate [read-only lookup](defectdojo-lookup.md) over this transport.

[ADR-114](adr/ADR-114-select-scoped-native-defectdojo-multipart-transport.md) selects a bounded multipart extension for subsequent
approved delivery tasks after the [uploader compatibility assessment](defectdojo-uploader-assessment.md).
This decision does not itself add multipart support or change the
existing GET and JSON POST interfaces.

[ADR-116](adr/ADR-116-establish-bounded-individual-sarif-selection.md) defines the separate [original individual SARIF selector](defectdojo-sarif.md). Selection requires independent publication and current authority; it does not submit or confirm delivery.

## Individual SARIF multipart submission

[ADR-137](adr/ADR-137-establish-bounded-defectdojo-sarif-multipart-submission.md) adds `submit_sarif`.
Trusted composition supplies the exact running consume_sarif checkpoint,
independently selected original evidence, exact generation and stream,
installed 3.5.400 version and explicit recurring selection. The client
derives the configured endpoint and all scalar fields from the checkpoint
and ADR-136 policy; no arbitrary fields or file path are accepted. Initial
uses engagement and derived Test title, sync mode; reimport uses bound
Test ID and async_wait. Both use original attempt UUID as build_id. Exact
source provenance is retained locally; no unqualified commit_hash field.

The caller establishes durable intent, original publication, native parent
relationships, title occupancy and collision-free inventory, authority,
stream ordering and coordination; the client cannot establish these.
The fixed file part carries original bytes under report.sarif. Artifact
ceiling is 16 MiB, multipart overhead 16 KiB, response 8 MiB. Random
boundary candidates are checked against the contents, at most eight
attempts. No raw payload or credential logging, no retries; one multipart
submission per client after local validation. Existing GET/JSON behavior
is unchanged. Guarded HTTP acceptance is not semantic completion; even
HTTP rejection is not proof of no effect.
