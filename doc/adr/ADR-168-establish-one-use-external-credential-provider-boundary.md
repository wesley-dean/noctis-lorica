# ADR-168: Establish One-Use External Credential Provider Boundary

Date: 2026-12-07

## Status

Accepted

## Context

Task #434 implements the application-owned in-memory portion of
ADR-165. Existing operational runtimes retain their authority and
environment-backed provider; concrete transport and composition
remain #437–441.

## Decision

Use a closed version-one AttemptBinding with immutable typed invocation,
session, grant, route and request records. The invocation distinguishes
new/pending discovery, original scan/consume and derived rescan/replay.
New discovery pins the actual observed running header separately from
the independently selected null-header scope. Forge metadata uses the
existing canonical validated request envelope and exact running intent;
scan additionally identifies the original inventory and selected work.
Native metadata uses exact relative method/path and canonical fields,
the source identity, project-scoped provision or selected stream artifact,
and actual running intent for mutations. Logical reads do not fabricate
mutation evidence. Endpoint-specific semantic verification remains at
the native transport boundary. The route pins the selected configuration,
installation contents, effective settings and exact reserved environment
name. External credential-store IDs remain service-side routing metadata.
The complete canonical digest is a correlation token, not a grant.

Use an explicit trusted DeliveryClient protocol with an absolute
monotonic exchange deadline and cancellation predicate. A factory owns
one exact invocation/session and reserves unique request and correlation
identities before delivery. The local session interval is at most
24 hours; each exchange has an explicit positive bound at most 300
seconds and no later than session expiry. Actual authority and shorter
observation intervals are separately checked by trusted collaborators.
Keep at most 100,000 attempt identities per session without eviction.
Fail closed on exhaustion. This local latch is not service-side replay
protection or durable restart recovery.

The existing CredentialProvider port is unchanged. Require the exact
separately supplied grant, matching reference/context, current session
and actual request/intent before delivery, and consume the attempt
before invoking those checks. Recheck both guards and cancellation
after the response. A response must have the exact version, session,
request, correlation and binding digest, explicit delivered status and
a valid ADR-047 value. Ordinary failures return None, without a retry,
fallback or raw diagnostics. Closing the factory cancels outstanding
attempts; a single provider may also be cancelled. The synchronous port
cannot interrupt a misbehaving client; actual bounded authenticated
delivery, independent service admission and external cancellation must
be enforced and verified by the future transport. Last-mile runtime
authorization and actual effect reconciliation remain mandatory.

## Alternatives

- A globally reusable reference lookup: rejected because it would
  bypass exact attempt authority and permit reuse.
- Reuse the mutable environment provider for a remote session: rejected
  because the two delivery and lifetime boundaries differ.
- Automatically retry or recreate a factory after failure: rejected
  because unknown delivery and operation effects require reconciliation.
- Introduce a wire protocol, concrete authentication or runtime flags
  here: rejected as separately scoped work.

## Consequences

Trusted composition has a synthetic-testable one-use provider without
Jenkins dependencies or changes to the existing credential interface.
The in-memory binding does not authenticate its own origin; a digest
and local replay latch cannot establish actual independent authority,
distributed fencing, service replay prevention or remote no-effect.
No credential is retained by the provider after resolution. Redacted
representations and pickle denial reduce accidental disclosure; they
do not protect against introspection or guarantee memory erasure.

## Compatibility

No existing CLI, environment provider, persisted schema or plugin
contract changes. The version-one in-memory binding is not a wire
schema. Actual runtime integration must supply the exact existing
request and current evidence, rather than constructing affirmative
test collaborators in production.

## Verification

Offline tests cover separately selected synthetic admission, multiple
accounts, exact child environment, scanner exclusion, binding mismatch,
duplicate attempts, expiry, withdrawal, cancellation, concurrent
resolution, native provision and stream scope, exact checkout source,
response correlation and fixed failure diagnostics. Concrete transport,
authenticated service admission, deployed isolation and real
credential qualification remain separate.

## Related Decisions

- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
- [ADR-165](ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md)
- [ADR-166](ADR-166-establish-independent-jenkins-authority-and-supervision-handoff.md)
