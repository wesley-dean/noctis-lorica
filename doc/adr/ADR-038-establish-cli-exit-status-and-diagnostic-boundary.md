# ADR-038: Establish CLI Exit Status and Diagnostic Boundary

Date: 2026-12-03

## Status

Accepted

## Context

ADR-004 and ADR-005 require independent CLI execution, and ADR-026 and
ADR-033 distinguish operational completion from security posture. ADR-028
requires safe diagnostics and prohibits exposing credentials. The initial
CLI implements help and version reporting, returns one when invoked without
operational functionality, and uses argparse's exit status two for invalid
arguments. No application configuration, scanning, or integration exists
yet. A small failure contract is needed before those operations are added.
Argparse's default errors may repeat arbitrary input; exception messages
and chained causes may also contain sensitive data.

## Decision Drivers

- Make success and failures distinguishable by unattended orchestration.
- Keep human-facing errors actionable without exposing arbitrary input,
  exception messages, chained causes, or tracebacks by default.
- Preserve standard output for successful information and future structured
  results, and retain application independence from console presentation.
- Avoid premature error schemas, integration behavior, or policy gates.

## Decision

Use the following initial CLI exit vocabulary:

| Status | Meaning |
| --- | --- |
| 0 | Requested information or required operation completed successfully |
| 1 | Execution failed, required work remained incomplete, or functionality is unavailable |
| 2 | Invalid command-line syntax or unsupported argument |
| 3 | Required application configuration is missing or invalid |

Status zero does not establish a favorable security posture. Finding
severity alone must not fail otherwise complete execution. Status one
includes missing installed package metadata when version information was
requested. Help and version remain independent of application resources.
Argparse retains its normal help and syntax exit behavior; suppress its
dynamic error text, emit static usage and a fixed help hint on stderr, and
retain status two. Do not emit raw argument values.

Define application-owned ApplicationError and ConfigurationError categories
in the core namespace, with configuration failure a specialization of
application failure. Application policy does not import argparse, print
diagnostics, or choose process exit statuses. The CLI boundary translates
these categories into statuses one and three, and maps a missing installed
distribution to status one with a reinstall hint. An unexpected ordinary
exception produces status one and a fixed maintainer-directed diagnostic.
Do not print exception text, exception representations, chained causes, or
tracebacks in these paths. Preserve the existing unavailable-functionality
message and status. Do not intercept process-control exceptions such as
KeyboardInterrupt or SystemExit in the ordinary-exception handler.

Use developer-controlled diagnostic text and standard error for these
failures. Static category-level hints are intentionally less detailed than
raw exception messages; future structured diagnostics must use an explicitly
reviewed safe-data contract rather than assuming arbitrary strings are safe.
This boundary does not guarantee that third-party programs, future plugins,
or the operating system cannot disclose secrets independently. Do not accept
credentials through CLI arguments. Actual configuration validation and
application operations belong to their approved tasks; the new exception
mappings are tested with synthetic failures only.

## Considered Alternatives

- Use argparse and exception messages verbatim: useful detail, but risks
  reflecting credentials, control characters, and other untrusted content.
- Redact patterns from arbitrary exception text: incomplete without a
  comprehensive data classification and redaction contract.
- Use a single nonzero status for all failures: preserves scheduler failure,
  but obscures actionable configuration and syntax distinctions.
- Introduce a comprehensive error hierarchy, structured error schema, or
  debug mode now: unnecessary before concrete operations exist, and expands
  the diagnostic trust boundary prematurely.

## Consequences

### Positive and expected outcome

Operators and orchestrators have a small, stable status contract. CLI error
paths are distinguishable without exposing arbitrary argument values or
exception details. Application code remains independent of delivery details.

### Costs and risks

Generic errors offer less detail, particularly for unexpected failures.
Future operations will need deliberately safe contextual diagnostics and
structured results. This decision is not a claim of complete secret isolation
or validation of Jenkins behavior.

## Compatibility and Migration

Existing statuses zero, one, and two are retained. Status three is new;
default parser error wording changes intentionally to avoid input reflection.
Wrappers must treat any nonzero result as failure; do not reinterpret status
zero as a security posture assessment. No configuration format, plugin
protocol, or public integration error schema is selected here.

## Open Questions and Follow-Ups

Verify actual configuration and execution error translation once the
relevant use cases exist. Evaluate safe structured diagnostics, interruption
handling, and orchestration semantics in their governing tasks. Validate
installed-wheel behavior and CI matrix coverage independently.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md)
- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-037](ADR-037-establish-python-packaging-and-runtime-contract.md)
