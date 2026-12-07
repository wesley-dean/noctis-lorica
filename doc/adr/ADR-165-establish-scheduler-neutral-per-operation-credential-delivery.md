# ADR-165: Establish Scheduler-Neutral Per-Operation Credential Delivery

Date: 2026-12-06

## Status

Accepted

## Context

Task #428 addresses the integration boundary between ADR-103's single
authorized Jenkins credential binding and the operational runtimes
established by ADR-147 through ADR-155. A discovery invocation may
enumerate multiple forge accounts and namespaces; scan may perform
multiple independently authorized checkouts; a named consumer may
make multiple individually scoped native reads and mutations. The
existing CLI composes those operations in one process with an explicit
environment mapping. Changing a Jenkins binding in a different process
does not change that process's environment. Binding every selected
credential for the duration of a phase would violate ADR-103.

The existing application CredentialGrant is an exact consistency
record, not a transferable authorization capability. ADR-149 further
constrains native consumer requests, including the internal provision
operation. A phase authority file, build parameter, credential
reference or successful earlier step is insufficient to authorize an
arbitrary credential lookup. ADR-158/159 and ADR-161–164 preserve
these constraints for complete and derived invocations.

## Decision drivers

- Preserve standalone operation without a scheduler or secret service.
- Bind the current secret only at an actual authorized attempt.
- Preserve independently established scope, current evidence, durable
  intent, and existing request/receipt correlation.
- Exclude unrelated credentials and credential-delivery channels from
  scanners, untrusted workspaces and other tenants.
- Fail closed without silently changing providers or repeating work.
- Separate offline contract verification from deployed Jenkins and
  provider qualification.

## Decision

### Provider selection and responsibilities

Retain the ADR-047 CredentialProvider.resolve(credential_id, context)
and CredentialGrant contracts and the ADR-057 environment provider.
Introduce an explicit alternative composition mode for operation-scoped
external delivery. Its application-side adapter implements the existing
provider port for exactly one authorized attempt and receives its
additional binding information through a trusted factory. It is not a
general-purpose reference lookup service.

The trusted factory is invoked only after the existing operational
authority has verified the actual request and selected durable intent.
It binds the provider to that exact grant and independently selected
invocation. PhaseAuthority and the native consumer deferred scope
retain their present checks and one-use latches; a provider must not
issue grants or decide whether remote effects may be retried. Recheck
the same authority, configuration, request and applicable durable
intent after delivery and immediately before the governed use.
For native pagination retain the existing logical-call scope and
current per-page checks. Do not resolve a second credential within
that logical call. Existing response admission, receipt authentication,
semantic completion and durable publication rules remain unchanged.

External delivery mode is explicitly selected by trusted composition,
not inferred from a missing variable or from Jenkins environment
variables. The future CLI integration must expose an explicit protected
operator selection of provider mode and authenticated service/session
identity. It must not accept an arbitrary endpoint, command, credential
name or authorization statement from a build parameter or scanned
repository. No fallback to environment mode, another reference or
another backend is permitted. The existing environment mode remains
available for independently operated CLI invocations, with its existing
scope and limitations. Nonsecret configuration overrides remain a
separate input from credential resolution.

### Attempt binding interface

The following specifies the typed information bound to a lookup,
independent of a serialization or network protocol. The implementation
must use closed, versioned records and existing identity validators;
no unknown fields or implicit defaults are allowed.

| Component | Required binding |
| --- | --- |
| Invocation | Deployment, storage, registry, run UUID, original or derived mode, exact phase, observed or independently selected header identity under the governing new-run contract, and the independently pinned authority identity. Consumer work also binds its exact plan digest and named instance. |
| Attempt | Full existing OperationContext, credential reference, and the actual logical request/attempt identity. |
| Configuration | Current independently selected resolved configuration digest, selected installation identity, applicable effective settings, and exact credential routing projection. |
| Request | Exact nonsecret typed operation and request projection, including the original evidence and actual durable intent where required. A canonical digest binds the projection; digest equality alone does not authorize it. |
| Session | Independently provisioned invocation-specific peer identities, session identifier, fresh correlation identifier, and bounded current validity. |

Forge requests bind actual instance, installation/account, namespace,
and, for revision resolution or checkout, native repository identity;
checkout additionally binds the selected original revision, access
reference and running scan intent. Discovery binds the selected
namespace and actual governed request, including its running
discovery intent. Native consumer requests bind ADR-149's actual
method, relative path, canonical typed filters or fields, project,
and, where applicable, generation, scanner, analyzer, exact selected
artifact digest and actual running mutation intent. The provision
context remains project-scoped and must not invent stream identifiers.
A logical read uses its fresh request UUID and existing applicable
current state checks rather than a fabricated mutation checkpoint.
A mutation uses the actual durable attempt identity. The service
must have sufficient independently authenticated information to
validate the scope and actual request; a request digest, arbitrary
URL, candidate-supplied fields or a reflected assertion is insufficient.
Do not transfer source trees, SARIF bodies, raw native responses,
credentials or arbitrary environment maps to authorize a lookup.

The application-side adapter checks the complete grant and bound
context before requesting delivery, consumes its one-use latch before
requesting a value, and refuses missing, mismatched or expired binding
information. The only successful value is the existing opaque
ADR-047 secret representation, returned directly through the
authenticated private delivery channel. The response must correlate
to the exact outstanding session, attempt and correlation identifier;
a mismatched, duplicate, late, malformed or unsolicited response is
discarded. A denied/unavailable result carries no credential or raw
provider diagnostic. Do not add credentials to plugin request JSON.

### External delivery and Jenkins composition

Use a separately trusted credential delivery service, with a
scheduler-neutral application-side client. For the initial Jenkins
integration, the service's credential-store adapter is responsible
for a trusted attempt-specific Jenkins binding and a dedicated
delivery process. The application must not call Jenkins APIs or
receive Jenkins administrative credentials.

The service independently authenticates the invocation and requesting
trusted peer, validates the full typed attempt against the independently
selected current phase authority or consumer plan and authority,
configuration, actual scope and applicable current intent, and selects
only the exact permitted routing record. It must deny if it cannot
corroborate current state or actual operation admission. Authorization
must not be obtained by echoing the request as an authorized projection.
Use the independently maintained authority and supervision handoff
contract, not a new self-issued authority. The application checks
remain mandatory even when the service has independently admitted
a request.

The operator establishes the service identity, protected endpoint,
client identity, invocation session and independently validated
Jenkins configuration outside workspaces and application storage.
The selected service may use only the explicitly approved deployment,
phase and credential mapping. Match the reference and authorized
environment name against the independently selected authority or
plan and ADR-102 configuration, including existing uniqueness and
phase constraints. Never infer the Jenkins credential ID from the
reference or environment name. The mapping identifies an account
or destination; it cannot establish the external permission of the
underlying token.

A trusted Jenkins adapter binds exactly one secret-text credential
for the admitted attempt using the narrow ADR-103 pattern. The
binding body may make the value available only to the trusted
delivery process for that request, through its selected environment
name. The value travels directly to the authenticated application
provider through the private channel, not through a Groovy return
value, Pipeline/CPS state, build parameter, step output, workspace
file, artifact, CLI argument or log. The binding and delivery process
end after that exchange or cancellation, not at the end of the
portfolio. The trusted application may retain the value only for
the corresponding logical operation under ADR-047/149. End of a
Jenkins binding cannot erase memory in another process or revoke a
token already delivered. The external supervisor must enforce
containment and deadline controls independently.

For this path ADR-103 is refined to include the full exact scope and
the native consumer provision vocabulary established by ADR-149.
Its existing routing projection and helper are not sufficient by
themselves; retain their exact matching and duplicate-binding
rejection, but implement a reviewed trusted adapter that checks
the independent admission before binding. In particular, no
generation/analyzer is fabricated for provision and no scanner
credential routing is added. ADR-047's provider and environment
contracts and ADR-057's standalone provider remain unchanged.

The selected service transport must provide mutually authenticated
peers, confidentiality, integrity, bounded message sizes and
deadlines, and correlation and replay protection. An endpoint
pathname, a local UID shared with untrusted work, a session ID or
a protected file by itself does not prove peer identity. Prefer a
private invocation-scoped local channel where the deployment can
actually enforce these boundaries; any controller-to-runner segment
must enforce equivalent authenticated, confidential transport.
Neither a concrete socket protocol, Jenkins bridge nor deployable
service is established by this ADR. Their exact mechanism is a
separate review and implementation gate. If the installed Jenkins
runtime cannot support the required binding without storing the
value in CPS state or exposing it beyond the attempt, do not enable
this mode or weaken the boundary.

### Lifetime, cancellation and failure

The application and service must independently reject reused
attempt identities within the selected session. Consume the service
admission before credential-store access; failed or interrupted
delivery also consumes it. Bind validity to current independent
authority and the applicable shorter observation/control interval.
Use finite operator-selected exchange and cancellation deadlines
within that validity. Recheck current admission before release.
No automatic waiting for unavailable authority, credential retry,
reconnection replay, credential cache, or implicit renewal is
permitted. A service restart invalidates outstanding sessions;
reestablish independent session and current authority and reconcile
prior effects before admitting replacement work. Closing an exchange
or timing out is not evidence that an operation was not executed.

On denial, timeout, cancellation, channel loss, invalid value or
revocation, return the existing fixed unavailable/failure category
without raw input, secret or service exception. Use existing
containment and durable recovery rules if prior effects are
uncertain; never assume no effect, delete evidence or repeat a
mutation because a credential exchange failed. Stop admission if
shared integrity or external protection is lost. Cancellation
must stop delivery and prevent further lookup; terminate and
reconcile the affected operation under independently enforced
controls where necessary. Remote revocation, actual former-writer
quiescence and secure memory erasure are not established by
closing a channel.

No credential value, secret-bearing response, raw request body or
authorization token is persisted, traced, or included in structured
run results. Protected service bookkeeping may retain only bounded
nonsecret correlation and consumed-attempt identity needed for
admission/replay prevention, with independently governed retention.
Operational diagnostics use fixed categories, not raw request or
binding data. The existing disclosure guards remain defense in
depth, not proof against arbitrary secret transformations.

### Process and operation separation

The broker channel, client authentication material and service
credentials are restricted to trusted composition and the delivery
process. Do not pass them to plugin or scanner subprocesses, Docker,
Git, source workspaces or unrelated jobs. No channel descriptors
may survive child execution. A plugin needing authentication
receives only the existing single NOCTIS_CREDENTIAL value under
ADR-047, and the native consumer retains its existing call-local
credential boundary. A scanner receives neither a credential nor
a delivery provider capability; its execution must be isolated from
the trusted process and its memory, channels and credential store.
A minimal environment or masked log alone does not establish
that isolation. External process, network, workspace and
installation controls remain mandatory. Read-only local preflight,
summary inspection and orchestration-level handoff require no
operation credential; any separately authorized connectivity probe
remains under ADR-089 and outside this delivery path.

### Illustrative operation sequences

These are synthetic routing examples, not operational grants.

- Discovery of forge-a/account-a/team-a and forge-b/account-b/team-b:
  establish the complete independently selected discovery authority.
  At each actual correlated enumeration, latch its own request,
  resolve only its exact independently admitted reference through
  the service, execute with one credential, and discard the value.
  Denial of the second reference cannot cause fallback to the first
  or turn missing discovery coverage into success.
- Scan of one original admitted candidate: independently verify the
  actual selected original revision and durable running generation.
  Bind only the exact checkout credential for its authorized request.
  Close the credential scope before scanner execution and perform
  the existing separate scanner admission. The scanner cannot reach
  the credential delivery channel.
- Named consumer: after independent plan/evidence and actual native
  request checks, a project-scoped provision read and a stream-scoped
  SARIF submission have distinct request identities and one-use
  delivery admissions. A logical paginated read may use its value
  across its bounded pages under existing current checks. A subsequent
  mutation obtains its own current value with exact running intent
  and artifact correlation; a changed or denied request never
  receives the prior value. Preserve actual submission receipt
  authentication and semantic completion verification.

### Implementation prerequisites

This is a design decision only, not a new runtime, service or
credential protocol. Propose separately approved, bounded tasks for:

1. Application-owned attempt binding records, one-use provider factory
   and synthetic external-delivery client port with exact matching,
   denial and cancellation tests.
2. Discovery/scan authority and runtime composition with that provider;
   preserve existing standalone resolution and independent checkout,
   supervision and credential-free scanner boundaries.
3. Native consumer deferred transport and runtime composition with
   that provider, preserving exact provision/delivery scope, native
   request checks and receipt correlation.
4. Authenticated invocation-scoped transport and independent service
   admission adapter, with an explicit reviewed wire/session contract,
   bounded I/O and replay/withdrawal tests. Depend on the independent
   authority and supervision design in #430; do not implement a
   producer by assuming candidate assertions are true.
5. Trusted Jenkins credential delivery bridge and binding adapter,
   including the ADR-149 scope refinement, supported installed
   Pipeline/Credentials Binding mechanism and no CPS secret transfer.
   Require a separate reviewed mechanism before implementation;
   qualification is not established by mock steps.
6. Explicit protected CLI/provider selection and original/derived
   composition integration, including standalone compatibility,
   no-fallback behavior and independently selected service/session
   configuration; coordinate with #429.

Decompose further if implementation or verification cannot fit one
bounded PR per task. Discovery, scan and consumption child jobs
(#203–205) must not bypass these prerequisites; #207 remains the
authorized live POC E. No new task is authorized by this ADR alone.

## Considered alternatives

- Bind all required phase credentials at process launch: rejected
  because selection of a portfolio is not an attempt grant and
  unrelated credentials would remain in scope.
- Run the entire phase once per credential or dynamically modify the
  already running process environment: rejected because it changes
  durable phase/coverage semantics and external environment changes
  do not update a running process.
- Add Jenkins API access or a Jenkins-specific provider to application
  logic: rejected because the core must remain scheduler-neutral and
  must not gain credential-store administrative authority.
- Have the application send a reference or its CredentialGrant alone
  to a general-purpose broker: rejected because either is insufficient
  independent evidence of the actual operation.
- Proxy all forge and native consumer operations through an external
  service instead of delivering the selected value: may reduce
  application token exposure but would move existing native request,
  receipt and provider verification boundaries and require a larger
  reviewed redesign. Not selected for this integration.

## Consequences

The external service adds a separately authenticated dependency and
one bounded exchange per logical operation; loss of that dependency
fails affected work and may require recovery. Trusted application
memory still handles the selected secret, so isolation and provider
permissions remain independently enforced and empirically qualified.
The approach preserves scheduler neutrality and the existing durable
operation and coverage semantics without phase-wide Jenkins binding.

The exact Jenkins bridge feasibility, authenticated transport,
independent service observation and cancellation controls must be
established before enabling operational jobs. No live compatibility,
remote credential revocation, cross-runner fencing, or memory
isolation follows from this decision.

## Compatibility and migration

No persisted deployment, authority, checkpoint, manifest or plugin
protocol schema changes are introduced by this design PR. Existing
environment-backed invocation behavior remains supported; external
delivery is explicit opt-in only. Future protected transport/session
and CLI selection contracts require separately approved specification
and implementation. Preserve ordinary run, resume and explicit
replay/rescan authority semantics; derived provenance is not a grant.
Do not silently migrate credentials or service configuration.

## Verification

Offline tests must verify exact request/response binding, multiple
accounts, attempt reuse and concurrency denial, absent or changed
independent authority, wrong reference or routing, expiry, revocation,
missing or malformed response, cancellation and service restart,
rotation between authorized attempts, native provision and delivery
scope, bounded logical pagination, absence of provider access by
scanner, redacted diagnostics and no fallback. Verify actual child
environment and channel/descriptor exclusion with synthetic secrets,
and preserve existing standalone and durable recovery regression
coverage. Test both successful and denied requests against independently
established synthetic records, not self-affirming mocks alone.

POC E must use an explicitly authorized disposable Jenkins environment
with synthetic credentials. Verify actual installed controller/runner
and plugin versions, supported binding mechanism, no secret in CPS
state, output, environment of unrelated processes, persisted files or
artifacts, credential rotation, cancellation, isolation and denial.
Verify that a denied or interrupted exchange cannot authorize a
subsequent attempt. Real provider permissions and external supervisor
and transport qualification remain separate evidence. These tests
are requirements for future implementation, not tests performed by
this documentation change.

## Related decisions

- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-102](ADR-102-establish-jenkins-deployment-configuration-boundary.md)
- [ADR-103](ADR-103-establish-scoped-jenkins-credential-binding.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
- [ADR-150](ADR-150-compose-independently-authorized-named-consumer-runtime.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-153](ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-158](ADR-158-compose-independently-authorized-complete-application-run.md)
- [ADR-159](ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md)
- [ADR-162](ADR-162-compose-explicit-authorized-immutable-replay.md)
- [ADR-163](ADR-163-compose-independently-authorized-cross-run-rescan.md)
