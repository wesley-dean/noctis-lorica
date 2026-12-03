# ADR-043: Establish Common Executable Plugin Protocol

Date: 2026-12-03

## Status

Accepted

## Context

ADR-008 and ADR-009 require language-independent executable integrations
using versioned JSON, scoped credentials, explicit outcome validation and
bounded processes. ADR-039 defines a separate manifest version and a declared
execution-contract version. ADR-041 establishes explicit instance selection.
Task #100 defines the common wire contract before capability-specific payloads
(#101 and #102) and subprocess invocation (#103). The historical handoff
illustrates an invocation convention, not a released wire format.

## Decision Drivers

- Preserve a small interoperable contract usable from Python, Bash, or other
  executable implementations without importing plugin code.
- Distinguish complete, partial, failed and untrustworthy responses.
- Prevent ambiguous envelopes, mismatched responses and unbounded I/O.
- Keep credential injection, authorization, and capability semantics outside
  the common data validator.

## Decision

### Framing and identity

One invocation processes one operation: pass a single UTF-8 JSON request
object on stdin, close stdin after sending it, and receive one UTF-8 JSON
response object on stdout, terminated by process completion and stream EOF.
No operation argument is required: the request is the authoritative operation
selector, so there is no second operation value to reconcile. Invoke the
validated executable directly, without a shell or credential-bearing arguments.
Stdout contains only the response document; stderr is reserved for diagnostics.

Publish separate [request](../plugin-request-v1.schema.json) and
[response](../plugin-response-v1.schema.json) Draft 2020-12 schemas and a
[synthetic example](../plugin-protocol-v1.example.json).
The exact required fields common to both are `contract_version`, `request_id`,
`instance_id`, and `operation`. Version must be the JSON integer 1,
consistent with the selected implementation's declared contract version.
Reject unsupported versions instead of negotiating or silently falling back.
The remaining common fields are nonempty lower-case ASCII identifiers using
the ADR-039 grammar and at most 128 characters. The caller assigns an opaque
request ID unique for each invocation attempt and retains the original request
for correlation. Every common field must match exactly in the response.
Correlation detects mismatches; it is not authentication or replay protection.

The request also requires object-valued `configuration` and `parameters`.
Configuration contains only validated nonsecret settings relevant to the
selected instance; parameters contain operation inputs. Empty objects are
allowed by the common layer. Capability-specific contracts will constrain
the exact contents. The common layer does not define plugin-specific fields,
resolve configuration, or authorize the requested operation.

### Outcomes and process status

The response additionally requires `outcome`, `result`, and `errors`.
The following combinations are the only valid ones:

| Outcome | Result | Errors | Required normal process exit |
| --- | --- | --- | --- |
| success | Object | Empty array | 0 |
| partial | Object | Nonempty array | 1 |
| failure | Null | Nonempty array | 1 |

An error record contains exactly a common `code` and a Boolean `retryable`.
The finite codes and meanings are documented in the
[protocol specification](../plugin-protocol.md). The array is bounded to
128 records; order is preserved. Retryable is advisory and does not confer
permission to retry, bypass authorization, or assume an operation idempotent.
Free-form error messages are not part of the common envelope.

Only a normally completed invocation with the expected exit and a valid,
correlated, operation-validated response may supply an accepted result.
Exit zero alone does not establish success. Exit/outcome mismatch, any other
exit code, signal termination, timeout, overflow, malformed/incompatible
response, correlation mismatch, or I/O failure is an execution/protocol
failure; do not adopt a result from that attempt. Partial results are not
successful operations. Independently valid and authorized observations may
be preserved after capability-specific validation, while incomplete required
work remains failed under ADR-026 and ADR-032. A failure outcome supplies no
accepted result. Preserve truthful attempt history; do not conflate findings
with execution failure.

### Raw document and resource bounds

Require one JSON object with no byte-order mark, trailing document, duplicate
members at any depth, or non-JSON numeric constants. Allow surrounding JSON
whitespace. Reject unpaired Unicode surrogates, nonfinite decoded numbers,
integer tokens outside the interoperable range +/- 9,007,199,254,740,991,
and more than 64 nested object/array levels including the root. Use strings
for larger exact integers; numeric payload interpretation and precision
remain subject to operation-specific contracts. Version fields require integer
tokens, not equivalent decimal or exponential tokens. Unknown top-level
members and unknown error-record members are rejected in version one.

Set protocol maxima of 1,048,576 raw request bytes, 16,777,216 raw response
bytes, and 65,536 raw stderr bytes, independently, including whitespace.
The request must be validated before starting the process. Require an
explicit positive integer wall-clock timeout per invocation, at most 86,400
seconds; there is no implicit infinite timeout and no default chosen here.
An invocation may impose tighter bounds, not exceed these maxima. Later
configuration work owns the selection of operation budgets within these
limits. The runtime must enforce limits during streaming, drain stdout and
stderr concurrently, terminate and reap failed invocations, and never wait
indefinitely for descendants retaining pipes. Overflow on either output
stream fails the invocation, even if some bytes form a valid JSON response.
Exact process cleanup mechanisms belong to #103. Byte bounds limit transport,
not total interpreter memory or all resource consumption.

### Credential and diagnostic boundary

Do not put credential values in request or response documents, arguments,
persisted metadata, or diagnostic output. Supply only operation-authorized
secrets separately using the minimal environment governed by ADR-028 and
task #115. The common schemas intentionally have no credential field;
arbitrary configuration, parameters and result objects still require
operation-specific validation and secret handling. Shape validation cannot
prove the absence of credentials embedded in nested values.

Treat all raw stderr, response payloads and exception context as potentially
sensitive. Do not echo or persist raw stderr by default; retain only safe,
developer-controlled categories unless a later reviewed diagnostic policy
explicitly permits more. Protocol error codes are enumerated categories,
not trustworthy claims or a substitute for scoped authorization.
Process separation is not an OS sandbox. Actual plugin trust, executable
identity, and runtime isolation remain separate controls.

### Verification boundary

Provide pure standard-library request and response parsers that share the
common field rules, enforce supplemental raw-document constraints and compare
the response against the original request. Return fresh decoded data for
subsequent operation-specific checks. These functions neither serialize
outbound credentials nor launch or monitor a process. JSON Schema validates
decoded envelope shape; it cannot prove raw encoding, token representation,
byte size, duplicate-member absence, cross-document correlation, nesting
limits, secret absence or process status. These are additional contract
obligations. Verify fixture acceptance and rejection offline; the process and
capability layers must supply their own conformance evidence.

## Considered Alternatives

- In-process imports or line-oriented ad hoc output would undermine the
  language-independent and versioned boundary.
- Repeating operation names in arguments and the request would add ambiguity
  without a demonstrated requirement.
- Using exit zero for partial work would obscure incomplete operations;
  requiring nonzero for every incomplete response preserves the distinction.
- Free-form diagnostic messages and automatic retry decisions would expose
  arbitrary sensitive data and risk unintended repeated operations.
- Unbounded streaming or embedding whole artifacts in JSON would threaten
  predictable resource use. Large evidence belongs in the separately
  governed artifact contracts; larger inventory limits require reviewed
  evolution rather than silent truncation.
- Requiring a general-purpose JSON Schema runtime dependency would violate
  the standard-library-first foundation. Published schemas plus a small
  pure validator and parity verification preserve the current dependency
  policy while making drift a review responsibility.

## Consequences

Independent implementations have a common wire contract and deterministic
failure vocabulary. Strict envelopes and bounds constrain the initial
compatibility surface; unusually large inventories or very long operations
may need a reviewed protocol evolution or capability-specific batching.
The common validator does not establish safe execution, authorized scope,
secret absence, complete observations, or installed plugin conformance.

## Compatibility and Migration

This is the first executable protocol version. It does not change the
manifest schema, discovery, registry, or CLI inventory contracts. Unknown
common fields and versions fail closed. Incompatible wire changes require
explicit versioning and migration review. No new runtime dependency or
production integration is introduced.

## Open Questions and Follow-Ups

Tasks #101 and #102 define capability payloads, #103 implements bounded
invocation, #104 and #105 verify executable conformance, #106 governs
diagnostic normalization, and #107 establishes run-scoped identity.
Task #103 remains blocked by Feature 3 task #115; this decision neither
implements nor bypasses that prerequisite. Verify secret scoping and process
cleanup with controlled tests before operational use.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
