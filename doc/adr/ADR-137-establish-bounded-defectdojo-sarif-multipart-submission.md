# ADR-137: Establish Bounded DefectDojo SARIF Multipart Submission

Date: 2026-12-05

## Status

Accepted

## Context

Task #383 implements the narrowly scoped multipart transport chosen
by ADR-114. ADR-107 and ADR-135 establish the observed DefectDojo
3.5.400 candidate contract; ADR-136 supplies the conservative
finding policy. ADR-116 selects exact original individual evidence.
Transport acceptance and semantic completion remain separate.

## Decision

Extend the existing scoped DefectDojoClient with submit_sarif.
Trusted composition supplies the exact independently selected
generation, StreamKey, SelectedSarif, original durable running
consume_sarif checkpoint, independently observed installed version
and explicit recurring Boolean. Reparse the canonical checkpoint,
require exact scope, generation manifest and artifact identity,
current running attempt and canonical positive native parent IDs.
Initial import requires an absent stream binding and derives
engagement and collision-checked title candidate from the current
context and stream. Recurring import requires the exact bound
native Test ID. The caller independently establishes durable intent,
current authorization, actual immutable publication, title inventory
and occupancy, native parent relationships, stream ordering and
coordination. A constructed checkpoint is not proof of persistence.
The client does not establish these external facts.

Derive the endpoint only from the original parsed configuration.
Use the existing policy mapper without caller overrides. The attempt
UUID is build_id, not a provider idempotency key. Use explicit sync
for initial import: ADR-107's initial async_wait candidate has not
been exercised. Use async_wait for recurring import, which was
observed for both eligible analyzer shapes. This refines the
initial-mode selection in ADR-107; other completion requirements
are unchanged. Do not send commit_hash or other unqualified metadata
fields. The exact source revision remains locally correlated by the
selected generation and manifest; later qualification of additional
wire fields requires review.

Encode one fixed-order multipart body, with sorted scalar field
names, ASCII values, lowercase Boolean text, CRLF delimiters and
one file part named file with fixed filename report.sarif and
application/octet-stream media type. Preserve exact file bytes,
never reopen paths. The generated ASCII boundary uses 192 random
bits; reject any candidate occurring in the bytes or scalar values,
with at most eight candidate attempts. Bound original artifact to
the existing 16 MiB selector ceiling and framing overhead to
16 KiB; retain the existing 8 MiB response bound. Guard scalar
metadata and reject the known scoped credential's literal bytes in
the report rather than rewrite evidence. This is not a general
secret detector. Do not log body, response or credential.

Reuse exact endpoint allowance, same-origin prefix, hostname and
certificate verification, configured I/O timeout, rate-limit latch,
bounded response parsing and fixed diagnostics from ADR-087. Never
follow redirects, use ambient proxies or retry. One multipart
submission per client instance is permitted after local validation,
even if the attempt fails. GET and ordinary JSON POST behavior
remain unchanged; trusted composition must not use generic JSON POST
for SARIF. A fresh client does not grant permission to repeat an
attempt. Outer invocation deadline and durable ordering remain
independent responsibilities.

Return AcceptedSubmission with guarded transient response only.
Neither HTTP success nor rejection establishes semantic effect or
no-effect. No native binding publication, completion verification,
checkpoint write or analyst mutation is introduced. Subsequent
tasks establish semantic confirmation before success and retain
ambiguity under ADR-093 and ADR-134.

## Considered Alternatives

- Generic caller-provided multipart fields or paths: rejected
  because this permits unqualified policy, identity and file changes.
- New HTTP library or external uploader: rejected under ADR-114;
  reuse the existing audited scope and response boundary.
- Select async_wait for initial import without evidence: rejected
  because only initial sync was actually observed.
- Infer completion from HTTP acceptance or automatically retry:
  rejected because remote effects and deduplication may be ambiguous.

## Consequences

Initial and recurring delivery can share a bounded transport.
Encoding holds the selected file and multipart body in memory within
the declared bounds; it does not stream arbitrary paths. The 16 MiB
and 16 KiB limits are local safety limits, not provider upload
capacity claims. Actual framing interoperability, installation,
permissions and production HTTPS remain separately qualified.

## Compatibility and Migration

No application wire protocol, registry, checkpoint or configuration
schema change. Existing GET and JSON POST callers retain their
interfaces. No runtime dependency or production mutation is
introduced by verification, which uses synthetic HTTPS responses
and preserved report controls.

## Related Decisions

- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-114](ADR-114-select-scoped-native-defectdojo-multipart-transport.md)
- [ADR-116](ADR-116-establish-bounded-individual-sarif-selection.md)
- [ADR-135](ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md)
- [ADR-136](ADR-136-establish-conservative-defectdojo-import-policy-mapping.md)
