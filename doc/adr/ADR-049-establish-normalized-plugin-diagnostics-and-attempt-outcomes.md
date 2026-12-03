# ADR-049: Establish Normalized Plugin Diagnostics and Attempt Outcomes

Date: 2026-12-03

## Status

Accepted

## Context

ADR-007, ADR-008 and ADR-009 establish explicit plugin selection,
versioned executable contracts and bounded invocation. ADR-026 requires
truthful failure reporting while allowing independently safe work to
continue. ADR-028 and ADR-038 prohibit arbitrary input, exception and
credential disclosure in default diagnostics. ADR-040 through ADR-048
implement the relevant discovery, selection, protocol, credential and
process boundaries, but several distinct failures share broad exception
types and the CLI maintains its own category mapping.

Task #106 normalizes those existing failure paths and distinguishes
validated partial results from successful attempts. It does not implement
portfolio orchestration, retry policy, persistent attempt history or
run-scoped executable identity (#107).

## Decision Drivers

- Distinguish missing, incompatible, ambiguous and unsafe installations
  from malfunctioning executable attempts.
- Supply actionable hints without rendering raw exception or plugin data.
- Preserve existing callers' typed exception handling and CLI statuses.
- Retain valid incomplete observations for independently authorized
  handling without treating incomplete required work as success.

## Decision

### Typed source failures

Refine existing exception hierarchies rather than replace their public
parent categories. Discovery raises UnsafeInstallationError for explicit
trust-path, mode and installation-object checks, and PluginUnavailableError
when a required filesystem object is missing. Other filesystem failures
remain discovery failures; do not infer a more specific cause from an
arbitrary OS error. Registry construction distinguishes missing configured
implementation and incompatible binding. Selection distinguishes absent
configured instance and incompatible declared capabilities. Invalid
registration or selection data retains the existing parent category.
Duplicate implementation IDs and manifest incompatibility remain distinct.

The process adapter distinguishes unexpected exit or exit/outcome mismatch,
invalid response evidence and unsupported response version. Preserve the
existing protocol exception ancestry. Invalid request data remains a
protocol validation or compatibility failure. Existing timeout, output
limit and cleanup exceptions retain their meanings. Validated success,
partial and failure responses still return from invoke_plugin unchanged.

### Normalized diagnostic record

Introduce the source-level plugin_diagnostics module. Its diagnose_failure
function maps exception types to stable lower-case diagnostic codes and
fixed developer-authored actionable hints. Derived exception types take
precedence over parent types. Unknown application failures map to a generic
execution failure. Never derive a category from exception text, raw stderr,
exception attributes or chained causes. See the
[diagnostic guide](../plugin-diagnostics.md) for the initial vocabulary.

Optionally attach a DiagnosticContext containing independently approved
nonsecret plugin_id, instance_id and operation identifiers. Each may be
absent when the application has not established its identity. The
context accepts only the bounded ADR-039 identifier grammar, and callers
must supply a proper context record. Do not derive this context from
untrusted plugin output, raw command arguments, secret-bearing configuration,
or error messages. The trusted caller must independently classify the
values and associate them with the attempted work. Lexical checks cannot
prove provenance or distinguish a syntactically valid secret from a
legitimate identifier. No account, repository, path, URL, credential
reference, request payload or raw diagnostic is included.

The CLI uses the same diagnostic mapping for application execution
failures, retaining ADR-038's exit vocabulary, configuration error
precedence, fixed unexpected-error boundary and existing public inventory
behavior. Inventory discovery need not have established a trustworthy
plugin identity, so the CLI supplies no diagnostic context there. No new
CLI command or machine-readable CLI error wire format is established.

### Attempt outcome

Provide report_attempt for callers that need a normalized result instead
of catching each plugin exception. Invoke exactly one trusted callback
that delegates to the validated invocation boundary. Do not use the
helper to accept arbitrary response dictionaries as valid evidence.
Capture application failures as failure outcomes with a diagnostic and
no response. Preserve validated success, partial and failure responses;
attach fixed diagnostic categories for partial and failure. Unknown
declared outcomes are invalid responses. A complete property is true only
for the success outcome. Unexpected ordinary exceptions and process-control
exceptions propagate to their governing boundary.

Keep the response separate from the diagnostic, and exclude it from the
record's representation. Responses remain sensitive, untrusted evidence.
Only the diagnostic is intended for safe reporting; never serialize the
whole result. This is not a comprehensive serialization or memory guard
(#117). The helper neither validates operation-specific evidence itself
nor guarantees that a successful response represents an actual external
effect.

The helper does not retry, choose another instance, authorize
continuation, or assert absence of remote effects after transport failure.
Partial is incomplete under ADR-026, and only independently validated
authorized observations may be preserved or consumed. A failed cleanup,
shared integrity failure or lost authorization may require a broader stop.
A subsequent caller-selected independent attempt may proceed only after
its own safety and authority are established. Real aggregation, recovery
and status reporting remain orchestration responsibilities.

## Considered Alternatives

- Parsing exception text would make diagnostics dependent on incidental
  implementation wording and might disclose secrets.
- Replacing existing exception classes would needlessly break callers
  and conformance fixtures.
- Including raw stderr or response payload in a diagnostic would violate
  the established default disclosure boundary.
- Automatically retrying or continuing after every typed failure would
  conflate reporting with authorization, resource integrity and
  indeterminate-effect recovery.
- Converting partial into success would violate ADR-026.

## Consequences

Discovery, registry and invocation failures can be classified consistently
through a small source-level diagnostic API. The CLI remains compatible
with its existing status contract and uses more specific hints when
possible. Callers can retain validated partial data separately from safe
diagnostics, subject to independent evidence and authorization checks.
Fixed hints trade arbitrary detail for a narrower disclosure surface.
Operational context provenance and policy still require trusted
composition.

## Compatibility and Migration

Existing broad exception catches and invoke_plugin response behavior
remain supported. The new diagnostic codes and result types are initial
source-level contracts; they do not change the version-one executable
protocol. No runtime dependency, imported standards modification or
ruleset change is introduced.

## Open Questions and Follow-Ups

Implement run-scoped executable identity in #107, and wider credential
serialization guards in #117. Verify localized versus shared failures
and aggregate required-work outcomes in the applicable orchestration
tasks. Live integration semantics remain separate.

## Related Decisions

- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-048](ADR-048-establish-bounded-plugin-subprocess-invocation.md)
