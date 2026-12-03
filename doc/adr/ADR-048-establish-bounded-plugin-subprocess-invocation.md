# ADR-048: Establish Bounded Plugin Subprocess Invocation

Date: 2026-12-03

## Status

Accepted

## Context

ADR-009 requires direct, independently executed plugins, bounded transport,
validated responses and scoped credentials. ADR-030 requires trusted installed
executables, not automatic code acquisition or an OS sandbox. ADR-040 and
ADR-041 establish trusted discovery and compatible instance selection.
ADR-043 defines common framing, limits and exit/outcome consistency;
ADR-044 and ADR-045 define operation-specific payloads. ADR-047 establishes
the application-owned credential port and minimal environment.

Task #103 implements a single Linux subprocess attempt using these contracts.
It does not implement orchestration, retry policy, credential backends,
full authorization, or run-scoped executable identity verification (#107).

## Decision Drivers

- Make partial, malformed, oversized and timed-out attempts explicit.
- Avoid sequential pipe I/O deadlocks, implicit environment inheritance,
  shell interpretation and unconfigured plugin execution.
- Prevent indefinite waiting for a child or an inherited output pipe.
- Retain useful validated incomplete outcomes without treating them as success.
- Avoid collecting raw diagnostics that might disclose sensitive data.

## Decision

### Selection, authorization and preparation

Expose invoke_plugin in the standard-library process adapter. Accept a
trusted registry snapshot, independently authorized OperationContext,
nonsecret JSON request object, explicit trusted absolute control-plane
working directory, explicit nonsecret environment, positive integer timeout,
optional tighter output limits, and the ADR-047 credential inputs.

Serialize the request as a single compact UTF-8 JSON document and reject
invalid serialization or oversized input. Apply the known forge or observation
request validator, including the common envelope rules. Require the actual
request instance, operation and request ID to match the authorized context.
Compare the represented forge scope and native ID or the observation
project/generation and consumer stream identifiers exactly. Select the
explicit configured instance through the registry, requiring the operation
as a declared capability of the correct kind. There is no fallback.
Use only the selected registration's absolute executable path. Build the
environment through ADR-047 after validation and selection; do not receive
an arbitrary preassembled credential-bearing environment from the caller.

The caller independently authorizes the entire request and selected
executable, including configuration, exact revision, repository and
destination policy, artifact references, credential grants and trusted
working directory. Context matching is a consistency check, not an
authorization engine. The deployment identity belongs to the trusted
composition boundary and is not a common envelope field. Selection
does not re-establish filesystem trust or prove a file has not changed.
Run-scoped identity verification remains #107; do not consume untrusted
registries or execute from repository-local working directories.

### Bounded process transport

On Linux, start the selected executable directly with one argv element,
no shell, three unbuffered pipes, closed unrelated file descriptors, the
explicit working directory and the scoped environment. The request is the
only operation selector. No secret is supplied as a command argument.
Start a monotonic process deadline immediately before process creation.
Timeout seconds must be a positive integer no greater than 86,400; the
caller chooses a bound. Stdout and stderr limits are independent positive
integers no greater than the ADR-043 maxima of 16 MiB and 64 KiB. Requests
remain capped at 1 MiB. The initial implementation serializes before
checking the request byte limit; this is not a total Python memory cap.

Use nonblocking pipes and a selector to write the entire request and drain
both outputs concurrently. Close stdin once the request is sent. Bound
reads by the remaining stream allowance plus one byte, so exact-limit
output is permitted but overflow fails. Accumulate only stdout; count
and discard stderr bytes. Check the same deadline during readiness
processing and while waiting for normal child exit. Do not use unbounded
communicate, sequential stream reads, or implicit truncation. A child
which closes pipes without exiting, or descendants retaining pipes after
the leader exits, remains subject to the deadline.

The deadline governs pipe exchange and normal child-exit observation.
Credential resolution, request serialization and response validation
are outside this process budget. Python process creation and some OS
operations cannot necessarily be interrupted by this deadline. Cleanup
has an additional bounded direct-child wait. This is not an unconditional
hard wall-clock guarantee covering an unresponsive kernel or provider.

### Cleanup and exit interpretation

Create a dedicated session and process group for each attempt. Require
normal SIGCHLD handling and exclusive ownership of direct-child reaping;
a competing waiter or automatic reaping is unsupported. Use Linux waitid
with WNOWAIT to observe termination while preserving the leader's PID
until group cleanup. On every exit from pipe exchange, including failure,
signal the original group with SIGKILL, close the pipes and reap the
direct child with an additional two-second wait. Check child ownership
before signaling; if it cannot be established, fail cleanup rather than
signal a potentially reused group. If group signaling fails, attempt
direct-child termination and report cleanup failure. On ordinary success,
also stop any lingering group members; an operation is not a daemon
launch interface.

A cleanup failure invalidates the attempt. Group signaling does not prove
that every descendant has terminated or been reaped, particularly if a
descendant changes process group/session, or a task is stuck in
uninterruptible kernel work. The adapter cannot reap unrelated descendants.
Require separate runner isolation for stronger containment.

Only accept normal exit status zero or one and a complete, correlated
operation-validated response. Status zero must correspond to success;
status one must correspond to partial or failure. Return these validated
response documents with their original declared outcomes. Incomplete or
failed operations are not successful observations. Any other exit,
signal, timeout, overflow, transport failure, malformed response,
incompatible version, correlation or payload mismatch, or cleanup failure
invalidates the attempt. Do not retry or return partial transport bytes.

### Diagnostics

Use fixed application-owned invocation, timeout, overflow and cleanup error
categories, and existing protocol/selection/credential errors. Do not
return or log raw stderr, arguments, environment or exception details.
Validated responses remain sensitive untrusted data; shape validation
cannot certify absence of secrets embedded in payload values or actual
remote effects. The caller must apply the appropriate evidence, persistence
and diagnostic boundaries. Broader diagnostic normalization remains #106,
credential disclosure guards #117, and actual integration behavior later
tasks.

## Considered Alternatives

- A shell command string would introduce unnecessary interpretation and
  weaken the explicit executable/argument boundary.
- Unbounded communicate or sequential reads would permit output exhaustion
  or deadlocks; concurrent bounded transport makes failure observable.
- Terminating only the direct child leaves descendants and inherited pipes
  uncontrolled. A dedicated process group improves ordinary cleanup,
  without claiming containment of escaped descendants.
- Reaping the leader before signaling its group risks process-group ID reuse.
  Linux WNOWAIT provides non-reaping observation under exclusive ownership.
- Returning raw diagnostics or retrying automatically could expose secrets
  or replay an indeterminate remote mutation.

## Consequences

The first actual plugin process adapter is usable for controlled synthetic
conformance tests on Linux. It composes existing registration, request
validation and credential scope instead of introducing alternate mechanisms.
The adapter requires trusted composition and exclusive reaping; full
operational security depends on later authorization, executable identity,
isolation, and integration work.

## Compatibility and Migration

The Linux process adapter implements existing version-one wire contracts
without changing their schemas. It introduces no third-party dependency,
implicit timeout default, shell invocation or persistent state. Supporting
other operating systems or stronger containment requires reviewed design.

## Open Questions and Follow-Ups

Use #104/#105 to establish the reusable conformance harness and independent
synthetic installations. Normalize diagnostic reporting in #106 and
implement run-scoped identity in #107. Verify deployment-specific isolation
and integration behavior before operational use.

## Related Decisions

- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-040](ADR-040-establish-trusted-plugin-filesystem-discovery.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
