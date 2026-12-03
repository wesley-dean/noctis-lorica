# Common executable plugin protocol, version 1

[ADR-043](adr/ADR-043-establish-common-executable-plugin-protocol.md) governs this contract. Use the
[request schema](plugin-request-v1.schema.json),
[response schema](plugin-response-v1.schema.json), and
[synthetic example](plugin-protocol-v1.example.json). The example operation
is illustrative, not an implemented capability.

## Transport and fields

Send one UTF-8 JSON request on stdin to the directly invoked executable,
close stdin, and read one JSON response from stdout. No shell or separate
operation argument is required. Stderr is diagnostic-only.

| Field | Direction | Meaning |
| --- | --- | --- |
| `contract_version` | Both | JSON integer 1 |
| `request_id` | Both | Caller-assigned unique invocation-attempt identifier |
| `instance_id` | Both | Explicit configured instance identifier |
| `operation` | Both | Declared operation identifier |
| `configuration` | Request | Object of validated nonsecret instance settings |
| `parameters` | Request | Object of operation inputs |
| `outcome` | Response | success, partial, or failure |
| `result` | Response | Object for success/partial; null for failure |
| `errors` | Response | Array of at most 128 common error records |

All listed fields are required in their respective envelopes. Reject unknown
common fields. IDs and operation tokens use
`[a-z0-9]+(?:[-._][a-z0-9]+)*`, 1–128 characters, matched in full.
Echo all four shared fields exactly. Capability contracts define the actual
operations and payload shapes; common shape acceptance is not conformance.

## Outcomes and errors

| Outcome | Errors | Expected normal exit |
| --- | --- | --- |
| success | Empty | 0 |
| partial | Nonempty | 1 |
| failure | Nonempty | 1 |

Each error record has exactly `code` and Boolean `retryable`. Codes:

| Code | Meaning |
| --- | --- |
| invalid_request | Requested operation or parameters invalid |
| invalid_configuration | Relevant settings invalid |
| unauthorized | Operation not permitted or authentication failed |
| unavailable | Required resource or dependency unavailable |
| operation_failed | Requested operation failed |
| incomplete | Required work incomplete |
| internal_error | Unexpected plugin failure |

Retryable is advisory, not retry authority. Errors are declarations;
the core must validate actual operation evidence. Exit mismatch, abnormal
termination, transport failure, or malformed, incompatible, oversized or
uncorrelated output invalidates the attempt. Retain partial results only
after independent authorization and capability-specific validation; the
required operation remains incomplete. A failure supplies no result.

## Bounds and diagnostics

| Bound | Maximum |
| --- | --- |
| Raw request | 1,048,576 bytes |
| Raw response | 16,777,216 bytes |
| Raw stderr | 65,536 bytes |
| Explicit invocation timeout | 86,400 seconds |
| Nested JSON object/array levels | 64 including root |

Use one JSON object, no BOM, duplicate members, trailing documents,
unpaired surrogates, or nonfinite decoded numbers. Integer tokens must be
within +/- 9,007,199,254,740,991; larger exact values use strings. Surrounding
JSON whitespace counts toward byte limits. Contract version must be an
integer token, not a decimal, exponential representation, string or Boolean.

Timeout must be an explicit positive integer; no default is defined here.
The eventual invocation layer must enforce limits while reading and writing,
drain both outputs concurrently, terminate and reap on failure, and bound
waiting for stream EOF. A byte cap does not guarantee a total memory cap.

No credential values belong in envelopes, arguments, persisted metadata
or diagnostics. Use scoped environment injection under ADR-028. Nested
payloads require separate validation; the common schema cannot detect all
secrets. Raw stderr and payloads are sensitive and must not be echoed or
persisted by default. The process boundary is not a sandbox.

## Pure validation interface

```python
from noctis_lorica.plugin_protocol import parse_request, parse_response

request = parse_request(request_bytes)
response = parse_response(response_bytes, request=request_bytes)
```

The parsers return fresh decoded objects and raise application-owned
validation or compatibility errors with fixed diagnostics. They perform no
operation-specific validation, credential resolution, I/O or invocation.
The example assumes the caller supplies complete raw documents and bounds
upstream reads. Preserve the exact request bytes for correlation.

Run `python -I -B tests/run_tests.py` for the standard-library offline
fixture tests. The JSON schemas describe decoded envelope shape only;
the raw parser enforces supplemental constraints and correlation. Successful
validation does not establish process success or secret absence.
