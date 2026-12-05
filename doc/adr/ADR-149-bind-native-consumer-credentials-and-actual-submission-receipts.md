# ADR-149: Bind Native Consumer Credentials and Actual Submission Receipts

Date: 2026-12-05

## Status

Accepted

## Context

Task #402 composes existing native DefectDojo transport with independent
operator plan and current evidence (ADR-147/148). ADR-047 requires a
generation and analyzer for consumer delivery, but Product and Engagement
provisioning are project-scoped shared operations under ADR-109/111.
ADR-139/140 require actual request and receipt authentication, separately
from semantic provider completion. Task #399 owns full runtime integration.

## Decision

Extend the internal credential operation vocabulary with consumer provision,
requiring exact deployment, configured consumer, project and request ID,
and forbidding generation, scanner, analyzer and all forge fields. This is
an explicit narrow amendment to ADR-047 for the native shared destination
boundary only; it is not a plugin-protocol operation or capability.
Reject it before plugin invocation. Existing forge, scanner and consumer
delivery scopes, grant matching and scanner prohibition remain unchanged.

Compose ConsumerTransport from one independently verified ConsumerAuthorityPlan,
protected storage, explicit one-to-one native stream/work mapping, current
resolved configuration, independent current evidence and substantive exact
request authorizer, and explicitly injected environment mapping. No
ambient environment or inferred credentials. Bind every request to exact
plan, deployment, named instance, source/project, native operation,
method/path, typed canonical filters or fields, selected credential reference
and full effective vendor settings. Require current exact resolved
configuration digest, enabled allowed consumer and same reference/settings,
and current selected evidence. Independently authorize the complete request,
including candidate native IDs and all dynamic fields; scope matching alone
does not grant access. Use a fresh request UUID for logical reads and the
actual durable attempt UUID for mutations. Shared POST requires exact
current permanent running intent and fields; multipart POST requires exact
current durable checkpoint, original selected artifact and exact policy,
bindings, build ID and actual native baseline. No arbitrary paths,
unrelated service, source network, replay or automatic retry.

Keep reference client type and existing direct trusted compositions
compatible. Add an optional internal one-use deferred scope to the client.
Selection and actual invocation must match before any credential lookup;
only then issue exact CredentialGrant and fresh EnvironmentCredentialProvider,
build a minimal scoped environment and recheck authority. Logical
paginated GET uses only its exact base filters and bounded existing
pagination, rechecking current authority per page. No caller-supplied
limit/offset. Latch before credential resolution and release the
credential and original artifact reference after the logical call; never
reuse the scoped client for another call, including failed attempts.
This is not memory zeroization or a malicious-code sandbox. Existing
TLS, no-redirect, response validation and disclosure checks remain.

Separate pure scalar multipart derivation from credential-specific
encoding so actual bytes, running intent and fields can be checked
before credential lookup. Native importers supply the actual selected
artifact, running checkpoint, initial verified empty occupancy (empty
history set), or exact freshly observed recurring prior history IDs
through a new optional submission-client factory. No caller-selected
mutation or provider assessment. Require exact original artifact and
running checkpoint before send, and current authority immediately
before transport.

Retain only a call-local receipt witness of the actual returned
AcceptedSubmission object identity (weak reference), canonical payload
digest and status, exact authorized request, checkpoint and prior history.
No raw receipt/report persisted or logged. The scoped client records the
witness only after actual HTTPS acceptance. Verify actual object identity,
unchanged response projection, exact work/stream/checkpoint, original
artifact hash/scope and prior history, and current independent authority.
Lost, copied, substituted or changed receipts fail. Witness supports the
existing repeated semantic verification checks of one attempt, and is
replaced on the next submission; the composer is sequential, not a
concurrent transport registry. Receipt correlation is not semantic
completion: existing native observers still require actual qualified
response, candidate authority, parent/Test/history/findings verification
and durable binding/checkpoint publication. External protection and
prior-effect absence remain independent conditions.

## Alternatives

- Invent a generation/analyzer for shared provisioning: rejected because
  it creates false provenance and broadens credential scope.
- Resolve credential at factory construction and merely restrict endpoint:
  rejected because mismatched actual fields must fail before lookup.
- Authenticate a returned ID, static plan or HTTP status as completion:
  rejected because actual receipt correlation and semantic completion
  are different checks.
- Replace existing client or native verification with a generic callback:
  rejected; preserve existing type, TLS and governed verification paths.

## Consequences

The runtime can bind native request authority without fabricating source
scope or reusing unrelated secrets. It must provide substantive
independent dynamic request authorization, current evidence and external
supervision, and pass the scoped factory and receipt authenticator to
existing native components. Offline synthetic HTTPS and real local
state can test correlation and denial, not live provider compatibility
or distributed fencing.

## Compatibility

No existing persisted or plugin-protocol schema changes. Direct trusted
client and importer compositions remain compatible; the operational
runtime must use the new scoped path. Internal credential vocabulary
adds only shared consumer provision.

## Related Decisions

- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-109](ADR-109-establish-project-scoped-defectdojo-product-provisioning.md)
- [ADR-111](ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md)
- [ADR-139](ADR-139-compose-confirmed-initial-defectdojo-import.md)
- [ADR-140](ADR-140-compose-confirmed-recurring-defectdojo-reimport.md)
- [ADR-146](ADR-146-compose-independent-named-consumer-delivery.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
