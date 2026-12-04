# Plugin diagnostics and attempt outcomes

[ADR-049](adr/ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md) defines the diagnostic
boundary. Use the existing typed exception hierarchy for direct callers,
or the normalized diagnostic and attempt helpers.

## Diagnostic categories

| Code | Meaning |
| --- | --- |
| incompatible_manifest | Unsupported manifest or contract version |
| invalid_manifest | Malformed or invalid manifest |
| duplicate_plugin | Ambiguous installed implementation ID |
| missing_plugin | Configured implementation is absent |
| missing_instance | Requested configured instance is absent |
| incompatible_plugin | Configured binding or selected capability is incompatible |
| invalid_registration | Other invalid registry data |
| invalid_selection | Other invalid selection request |
| unsafe_installation | Explicit discovery trust check failed |
| missing_installation | Required installation filesystem object is absent |
| discovery_failed | Other discovery failure |
| incompatible_response | Unsupported response contract version |
| invalid_response | Invalid response evidence or correlation |
| incompatible_protocol | Unsupported protocol version outside response validation |
| invalid_protocol | Other invalid protocol document |
| plugin_identity_changed | Recorded run identity missing, changed or unverifiable |
| timeout | Process deadline expired |
| output_limit | Output budget exceeded |
| invalid_exit | Unexpected exit or exit/outcome mismatch |
| cleanup_failed | Termination or reaping could not be established |
| invocation_failed | Other invocation failure |
| credential_unauthorized | Credential scope rejected |
| credential_unavailable | Required credential could not be resolved |
| invalid_environment | Explicit environment invalid |
| execution_failed | Other application failure |
| partial_result | Validated response reports incomplete work |
| plugin_failure | Validated response reports failure |

Each exception category maps to a fixed hint. No exception text, cause,
raw stderr or payload is included. The CLI uses these hints for application
execution failures; its established exit statuses remain unchanged.

## Use in a trusted application caller

```python
from noctis_lorica.plugin_diagnostics import (
    DiagnosticContext, diagnose_failure, report_attempt,
)

context = DiagnosticContext(
    plugin_id="known-plugin",
    instance_id="known-instance",
    operation="scan",
)

diagnostic = diagnose_failure(application_error, context=context)
attempt = report_attempt(validated_invocation_callback, context=context)
```

The example assumes the caller has independently established that the
identifiers are correct and nonsecret, and the callback delegates to
invoke_plugin with the actual validated request and authorized context.
Context fields are optional, use the ADR-039 identifier grammar and must
never be copied from raw error messages or plugin output. This helper is
not itself an operation validator or authority check.

Only attempt.complete identifies the success outcome. A validated partial
or failure response is available separately in attempt.response;
an application exception yields no response. The response is not
a diagnostic and must not be serialized or logged as part of the whole
attempt record. Unexpected exceptions propagate.

A failure does not establish absence of external side effects. Partial
results remain incomplete; use only independently authorized and validated
evidence. Continuation requires an independent safety decision under
ADR-026, especially for cleanup or shared-integrity failures. No fallback
or retry is performed.

## Verification

Run `python -I -B tests/run_tests.py`. The offline tests exercise typed
categories, redacted hints, context validation, real temporary
installations and subprocess outcomes. No real credential, remote effect,
or production orchestration is verified by these fixtures.

[ADR-058](adr/ADR-058-establish-bounded-credential-disclosure-guards.md) permits callers to supply an explicit
known_credentials tuple to diagnose_failure or report_attempt. If the
optional context matches a known value or fails the disclosure guard,
the entire context is omitted. Fixed codes and messages remain unchanged.
No secret is acquired for reporting; arbitrary exception text and raw
stderr are still discarded, never pattern-redacted for display.
