# ADR-103: Establish Scoped Jenkins Credential Binding

Date: 2026-12-04

## Status

Accepted

## Context

Task #206 defines reusable Jenkins credential-reference binding after
ADR-102 and the application credential port and environment provider.
Phase execution and live Jenkins validation remain separate. Jenkins
requires an explicit mapping to its credential store, but configuration
and a build parameter cannot establish authority for remote operations.

## Decision Drivers

- Bind one current token only for an independently authorized attempt.
- Retain exact deployment, phase, instance, account and reference scope.
- Never interpolate a secret into a command, persist it or give it to
  a scanner or unrelated attempt.
- Keep Jenkins-specific code outside the portable Python application.

## Decision

Provide a trusted Groovy script loaded from reviewed orchestration tooling.
It accepts already validated, protected ADR-102 configuration, the
routing projection of the actual attempted operation, the independently
authorized current projection, and a trusted body closure. The projections
are closed in-memory maps, not a new durable or wire authorization format.
They identify phase, deployment, configured instance, kind, operation,
request ID, credential reference, and forge installation/account where
applicable. The full ADR-047 operation context and independently issued
grant remain mandatory; matching projections cannot establish source,
endpoint, lifecycle or destination authority on their own.

Require exact equality and match the enabled deployment. Discovery permits
forge enumeration; scan permits trusted forge revision resolution and
checkout only; consume permits the established consumer operations.
Scanner execution, parent orchestration, unknown operations, missing
bindings and mismatched scopes are denied before invoking Jenkins.
Reject malformed records and duplicate references, environment names
or Jenkins credential IDs. A Jenkins ID is bounded printable ASCII
without edge spaces; reference and variable names retain ADR-039 and
ADR-057 grammar. No name inference, default or alias fallback exists.

Use one Credentials Binding secret-text string specification inside
withCredentials. The trusted body receives only the selected reference
to environment-name metadata, not a value. It composes the existing
environment provider with the exact grant; the child environment builder
retains the one fixed NOCTIS_CREDENTIAL boundary. The script never
reads or enumerates the environment, constructs a shell command, or
logs a credential. Binding failure or body failure propagates to the
caller; no silent success or retry is introduced. Do not nest unrelated
bindings or run repository-controlled code in the body. External runner
isolation, protected installation, independent authorization and
non-interpolated command construction remain necessary. Jenkins masking
does not establish secrecy.

## Considered Alternatives

- Bind all deployment credentials around an entire phase: rejected
  because unrelated accounts and destinations would be exposed.
- Infer Jenkins IDs or environment variables from references: rejected
  because implicit aliases and collisions weaken exact scope.
- Construct shell commands from credentials or repository data: rejected
  because interpolation and untrusted execution create disclosure risks.
- Add Jenkins credential retrieval to the Python core: rejected because
  standalone operation must remain independent of Jenkins.

## Consequences

A narrow reusable orchestration boundary can be reviewed and mock-tested
without an actual controller. It assumes trusted configuration loading,
independent authorization, trusted body code and an isolated runner.
The mock covers routing and the binding call shape, not Jenkins CPS,
plugin behavior, shell execution, process isolation or masking.
Actual installed behavior and remote permissions require authorized
POC E, including failure, rotation and absence of unrelated credentials.

## Compatibility and Migration

No application configuration, operation grant, CLI, plugin protocol or
persisted state changes. The routing projection is local to the Jenkins
helper; do not accept it as a user-controlled request or persist it as
authority. Additional credential kinds or phase-operation combinations
require review rather than permissive fallback.

## Related Decisions

- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-102](ADR-102-establish-jenkins-deployment-configuration-boundary.md)
