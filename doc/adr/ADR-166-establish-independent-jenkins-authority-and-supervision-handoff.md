# ADR-166: Establish Independent Jenkins Authority and Supervision Handoff

Date: 2026-12-06

## Status

Accepted

## Context

Task #430 defines the control-plane prerequisite for the independently
callable Jenkins jobs and the scheduled parent. ADR-102 establishes
operator-owned scheduling and job configuration. ADR-147 through
ADR-155 require independent exact phase selections, issuer evidence
and current protection. ADR-158/159 compose the complete application
run and read the external controller's current observations; neither
implements that controller. ADR-165 similarly requires independent
admission for per-operation credential delivery.

A Jenkins trigger, job parameter, result, credential binding or locally
computed digest cannot establish those external conditions. Furthermore,
downstream selections depend on actual durable discoveries and
generations that do not exist when the nightly schedule fires.
A precomputed affirmative supervisor record cannot establish a
future dynamically allocated workspace, attempt or former-writer state.

## Decision Drivers

- Preserve independently callable, scheduler-neutral application phases.
- Maintain independent, current operation admission and actual protection.
- Select one durable original run and exact independently verified
  downstream evidence, including complete expected obligations.
- Permit governed independent continuation without converting incomplete
  required work into success.
- Separate dispatch, authorization, credential delivery, execution,
  supervision and empirical deployment qualification.
- Fail closed on unavailable or changed authority, ambiguous effects
  or unqualified shared coordination.

## Decision

### Roles and trust boundaries

Use an independently operated trusted control plane outside the
Jenkins job execution and application runtime identities. The parent
is a scheduling and dispatch client, not an issuer or supervisor.
The following roles describe distinct authority and access boundaries;
they do not mandate a particular number of machines or services.

| Role | Responsibility and restriction |
| --- | --- |
| Operator | Independently authenticates controller, issuer, supervisor and credential service identities; approves deployment, schedule, policies, reference implementations and access boundaries. |
| Controller | Selects exact original invocation and obtains independent issuer observations; verifies actual durable evidence and establishes handoff and expected coverage. No authority derived solely from job output. |
| Issuer | Independently obtains and authenticates each substantive observation and issues its exact scoped record. Cannot accept an echo of a candidate selection as evidence. |
| Supervisor | Establishes and enforces actual ownership, retention, egress, deadline, installation, containment and former-writer controls, including scanner-specific observations. Withdraws admission on change. |
| Credential service | Independently admits and delivers one exact operation credential under ADR-165. It does not issue application grants or control-plane observations. |
| Jenkins parent | Uses protected configuration and exact controller selections to schedule and dispatch; observes job results; reports incomplete work. Has no operation credentials or issuer write access. |
| Phase child | Invokes the selected portable CLI once with exact protected selections; preserves safe results and actual exit status. Cannot modify or issue authority or supervisor observations. |

Do not put independent authority producer credentials, authenticated
control-plane write access, or service credentials in a phase job,
an analyzed checkout, a scanner process or a parent build parameter.
Trusted service identities and their independently selected endpoint
and access configuration must be operator-provisioned. Separate
deployments must have separately scoped identities and authority.

An operator may independently prepare exact selections for a manually
invoked phase using the existing protected-file interfaces. For
unattended nightly execution, select a separately trusted controller
and supervisor implementation able to make actual observations on
demand and enforce the selected policies. The application and Jenkins
do not implement those external control claims by asserting them.
An installed service, its access rights and actual protection must
be independently qualified before production activation.

### Admission and original run allocation

The operator enables one protected deployment and one explicit
nightly schedule under ADR-102. The scheduling adapter validates
the installed Jenkins scheduler's cron/timezone semantics and job
identities, with no implicit defaults. An enabled schedule only
permits requesting admission; it grants no run authority.

The parent requests admission from its independently selected
controller using the actual configured deployment, independently
expected storage and registry identities, one named scanner and
one named consumer, and a unique scheduler invocation correlation
identity. The correlation identity is not a run UUID. The controller
independently selects a canonical UUIDv4 candidate, verifies current
deployment, installation, coverage, bootstrap and applicable complete
destination occupancy, and obtains the actual independent discovery
authority under ADR-152. It supplies the exact selected raw authority
digest and protected evidence directory. The parent does not generate
or replace the run UUID after authorization.

Obtain independent current ownership and shared protection before
admission. A queued or overlapping trigger does not confer admission
and must not reserve a second run merely to retry an unavailable
controller. Distinguish parent overlap exclusion from application
coordination; #210 must establish the latter across child and
standalone invocations. No global application mutation lock is held
while requesting external authority, waiting for jobs or collecting
results. Do not hold an application runner while waiting for
child execution.

The independently authorized new discovery runtime alone reserves
the original run/header through the existing ADR-091 run-allocation
boundary. This refines ADR-102's allocation wording: the parent
propagates the candidate bound to the independent authority; it
does not independently create a second header. Candidate uniqueness
is not durable reservation. Exact pending original discovery uses
the independently retained original header digest instead; there
is no implicit reuse, latest selection or automatic retry.

### Protected dispatch and handoff interface

Use closed versioned control-plane records and an independently
authenticated controller-to-parent/child handoff channel. Reuse
the existing protected-file authority, plan and evidence contracts
rather than introduce alternate application authorization records.
The initial handoff interface must bind the following typed
information before dispatch:

| Component | Binding |
| --- | --- |
| Invocation | Deployment, storage, registry and exact run UUID; named scanner and consumer; independently selected controller and supervisor identities; unique scheduler invocation correlation. |
| Job | Exact configured full job identity, phase, original mode, authorized runner label and trusted installation selection. |
| Authority | Exact canonical absolute authority path, independently retained raw digest and protected issuer directory. |
| Original evidence | Null header only for explicitly new discovery; otherwise exact original header digest and applicable independently verified inventory, checkpoint and generation references. |
| Phase input | Discovery new/pending selection; scan supervision selection; consume named destination and exact protected plan path/digest. All schema mappings and configuration selectors are explicit and trusted. |
| Current admission | Exact independently established selection and scope, actual protection and containment, bounded validity, correlation and one-dispatch identity. |

This table defines the typed selection contract, not a deployed
wire schema, a second grant, or a mechanism for transferring secrets.
The independently authenticated handoff carries the actual selectors
or an exact protected record reference and independently retained
digest. Do not pass raw authority JSON, arbitrary commands, secret
values or application runtime settings supplied by an unrestricted
build parameter. The parent supplies the exact RUN_ID and dispatch
correlation and the child obtains the pinned protected selection
from the trusted control plane. #429 must validate explicit
configuration and job inputs; an additional implementation task
must define the protected handoff record and its authenticated
selection mechanism. The selected phase and run must match the
configured job and dispatch exactly. A manual invocation also
requires separately selected current authority, not only RUN_ID.

The parent obtains selections only from the independent controller.
The child separately validates the exact selected authority using
the current CLI/runtime contracts and independent local storage
and registry observations. All participants recheck current
protection before consequential work; the controller and supervisor
must withdraw admission or stop affected execution on change.
Paths, hashes, administrative assertions and scheduler output alone
cannot establish actual external controls.

### Phase sequence and independent observations

For the scheduled original invocation, coordinate discovery, scan
and consumption in that order. Apply ADR-158's existing dependency,
coverage, containment and aggregation rules at the external child-job
boundary; do not reimplement application authorization or infer
business policy from Jenkins statuses. ADR-158 remains the portable
complete-run use case. Its rejection of scheduler-dependent
application orchestration does not preclude the ADR-102 external
parent dispatching independently callable phases with equivalent
handoff requirements. No child calls another child or implicitly
executes another phase.

After each phase, the controller independently observes the actual
original state under applicable read, retention and writer protection.
Verify durable identity, original configuration and installation
provenance, applicable checkpoints, immutable inventory and
generation manifests with the existing ADR-142/156 verification
boundaries. The trusted child result is useful diagnostic input,
not sole evidence of completion, absence or authority. Compare it
with exact actual original evidence; reject substituted run/header,
unexpected or missing coverage, inconsistent results, and changed
or unavailable shared state.

- Discovery: obtain the exact observed original header, terminal
  discovery checkpoint and inventory attempt/digest. A terminal
  partial inventory can permit independent scanning only under
  actual containment, current protection, exact selected coverage
  and a fresh separately authorized scan selection. Missing or
  unresolved original inventory prevents downstream admission.
- Scan: independently establish the full original eligible inventory,
  actual current dispositions and exact original scan scope. Use
  the named scanner and the current independently selected supervisor
  controls. Retain verified successful same-run generation and
  analyzer references; do not select failed or partial generations
  for consumption. A stopped or unverified portfolio or unknown
  shared integrity prevents consumer admission.
- Consume: derive proposed offers using the same verified successful
  same-run source and selected scanner rules as ADR-158. Independently
  establish the actual complete offer set and its containment, then
  obtain a protected ADR-147 plan, ADR-148 authority and evidence
  for the exact named consumer. The plan must match the offers;
  no source substitution, arbitrary project filtering, unselected
  checkpoint reuse or implicit consumer selection. A verified empty
  offer set still requires independently selected empty coverage
  and governed consumer verification.

No downstream authority is issued solely because the upstream
process exited zero. No precomputed downstream selection for
unobserved state, blind reflection of child results, or fallback
to a later run is permitted. If an independent selection changes
after dispatch, withdraw it rather than silently accept replacement.
No phase grants the parent or controller operation credential access.

### Current dynamic supervision and independent issuance

The external producer must enforce controls and make actual current
observations available at the relevant operation boundary. Existing
ADR-148/152 issuer evidence remains independently selected, digest
pinned and bounded by its existing validity interval. Use the
existing ADR-154 exact scan supervision query/response semantics
for dynamic claims, including actual run protection, discovery
containment/independence, candidate, admission, active, quiescent,
contained, no-effect, historical and independent claims. Bind each
to the pinned authority, exact scope, supervisor, applicable actual
project/generation/attempt/workspace and related generation.
Establish actual active intent and independently verify quiescence
before report publication. A process exit is not former-writer
evidence. Recheck or withdraw observations as controls change.

For the portable complete-run mode, preserve ADR-159's exact
controller query/response semantics and protected observation
reader. For the external job parent, the controller establishes
equivalent read, protection, handoff and expected-coverage claims
over the actual original evidence and exact selections. It must
corroborate independent expected obligations, not infer them from
the files the application happened to produce.

Protected-file readers can consume already available current
observations, but a dynamic claim may include a newly observed
attempt or workspace unknown before execution. The unattended
deployment must establish a bounded, authenticated, current
observation mechanism that can handle those actual claims. Select
an explicitly injected synchronous trusted observer for dynamic
claims if the file publication timing cannot guarantee availability.
It may request one exact observation from the authenticated
supervisor, outside conflicting locks where required, with a
bounded deadline and fixed denial on unavailable, stale, mismatched
or unauthenticated response. The supervisor independently observes
and enforces actual conditions; the query is not the proof.
Do not introduce application polling, implicit retries, indefinite
waits, affirmative defaults or generated candidate evidence.

This is a refinement of ADR-154/159 for an explicitly selected
external composition mode. The existing protected-file adapters,
query semantics, maximum five-minute current observation interval
and authority-expiry restrictions remain valid. Define the exact
observer transport and CLI composition in a separate reviewed
task; ensure callbacks used while existing read/operation locks
are held remain bounded and do not take conflicting application
locks. Do not deploy dynamic observation support until actual
producer timing, cancellation, authentication and controls have
been verified. Reuse ADR-165's independently authenticated session
principles where applicable without conflating the credential
delivery service with a supervisor.

### Failure, recovery and aggregation

Use existing operational statuses and independently established
required-work aggregation (ADR-026/038/100/101). Preserve each
child's actual exit status and separate guarded stdout/stderr,
including trustworthy partial results. Report FAILURE for
incomplete required processing, denied admission, unavailable
evidence, unexpected/missing results, lost protection or invalid
configuration. Never substitute UNSTABLE or suppress a nonzero
required phase result. Findings alone are not an operational
failure. Continue only independently safe work under existing
containment and original evidence rules.

At final aggregation, obtain independently protected complete
expected-work selection and actual original durable summary under
ADR-156/157. Establish applicable read/retention and writer
quiescence; no automated confirmation flag without real controls.
A successful summary inspection exit is not successful processing.
The original invocation's child statuses and independent summary
must agree with complete required work for overall success. A
later successful delivery or recovery cannot erase earlier
incomplete original invocation obligations. If safe summary
evidence is unavailable, fail rather than invent a summary.

Cancellation, timeout, controller loss, expired/revoked admission,
or suspected lock/storage loss stop affected admission. The
supervisor independently enforces operation deadlines and former
writer termination/containment. Preserve actual durable records and
mark uncertain effects for governed reconciliation. A controller
restart or lost job result does not authorize repeating a mutation
or reusing a dispatch identity. Do not silently restart the
nightly invocation or create a replacement UUID.

Recovery remains explicitly selected original phase execution,
with exact retained original header and current independent
authority. Uncertain effects require ADR-143/144 reconciliation.
Replay and rescan remain separately prepared derived invocations
under ADR-161–164, outside this scheduled-original job contract.
Notification #208 receives only safe run identity, phase status,
counts and recovery reference; do not transmit raw findings,
authority records, credential or exception text.

### Implementation and qualification prerequisites

This ADR is a design decision; it neither provides a live control
plane nor authorizes work beyond #430. Propose separately approved
bounded tasks for:

1. Protected dispatch selection and authenticated handoff client
   contract, including exact pinning, scope, one-dispatch correlation
   and withdrawal; coordinate with #429 and ADR-165.
2. Independent controller admission and original-run handoff
   composition using actual governed read/coverage verification
   and separately supplied issuer authority. Keep controller
   observation separate from its candidate input and child output.
3. Independent downstream selection and final expected-work
   verification using the existing original evidence and outcome
   boundaries. Decompose discovery-to-scan, scan-to-consume and
   summary if necessary.
4. Bounded dynamic supervision observer transport and explicit
   application composition, with exact current query semantics,
   authenticated peer selection, denial, withdrawal, and standalone
   protected-file compatibility.
5. Deployment-specific issuer/supervisor producer implementation
   or integration and separate qualification of its actual
   protection/observation mechanisms. Specify the source and
   enforcement of each claimed control, not synthetic affirmative
   responses. Split by independent control boundaries as needed.

Actual issuer observation sources, service deployment, supported
Jenkins mechanism, runner/storage layout and supervisor enforcement
are operator/deployment decisions requiring separate review. No
particular remote provider or distributed fencing mechanism is
selected here. #210 must define overlap and shared coordination;
POC D (#212) and POC E (#207) remain necessary. Do not activate
#202 or consequential shared-runner operation before the applicable
independent controls and prerequisites are implemented and
qualified. Offline job wrappers and synthetic tests alone do not
qualify the control plane.

## Considered Alternatives

- Use Jenkins itself as issuer and supervisor by interpreting the
  job parameters or success status: rejected because the executor
  cannot independently establish its own external authority.
- Precompute every phase selection when the schedule fires:
  rejected because the original inventory, generations and actual
  downstream coverage are not yet observed.
- Use only manually prepared protected files for unattended nightly
  operation: retained for standalone/manual use; insufficient for
  dynamic future attempts without independent current publication.
- Delegate all processing to one complete-run CLI call: remains a
  supported portable alternative under ADR-158/159, but does not
  satisfy the approved independently callable child-job design
  and separately configured runner placement.
- Let the application poll for external evidence or synthesize
  positive supervisor answers: rejected because unbounded waiting
  and self-authorization violate existing fail-closed boundaries.
- Implement a new distributed scheduler or duplicate application
  state in Jenkins: rejected; retain original durable state and
  existing application coordination and recovery contracts.

## Consequences

Unattended scheduling requires a separately authenticated control
plane, independent evidence sources and real externally enforced
supervision. This adds implementation and operational complexity.
The controller's inability to establish current authority is a
legitimate operational failure, not a reason to weaken phase
authorization. An operator may still invoke individual portable
commands with independently selected protected authority.

The independent handoff preserves inspectable original evidence,
exact scope, current admission and recovery distinctions. It does
not itself establish distributed ownership, remote visibility,
provider permissions, credential secrecy, scheduling correctness,
or actual control-plane availability.

## Compatibility and Migration

No existing application deployment, checkpoint, manifest, authority,
plan, plugin protocol or run-header schema changes are made by
this design. The existing standalone file-based observation mode,
independent phase CLI, complete-run CLI and recovery semantics
remain supported. Any protected external handoff schema, transport,
observer selection or CLI extension requires separate reviewed
implementation. Do not infer controller trust from existing
configuration or enable the disabled Jenkins example automatically.

## Verification

Use synthetic independently issued records, actual protected local
original run/checkpoint/inventory/generation fixtures and controlled
fake scheduling. Verify exact new-run selection, exclusive original
header reservation, independent job invocation, valid partial
discovery and scan continuation, denial of stopped or unverified
work, exact offer coverage including verified empty coverage, and
final required-work failure aggregation. Exercise missing, stale,
withdrawn, changed or substituted selections, duplicate dispatch,
lost controller or supervisor, cancellation, unknown effects,
unexpected work, invalid independent summary and no fallback.
Verify that observations reflect independently obtained state,
not input echoes. Verify that the parent retains no operation
credentials or issuer write capability and that child outputs
cannot grant authority.

Authorized empirical verification must establish actual controller
and supervisor identities, access isolation, current observation
sources and enforcement, supported Jenkins scheduler/runner
behavior, deadlines, cancellation and former-writer controls,
shared filesystem semantics and credential delivery isolation.
Capture observed versions and limitations. Local mocks and
protected files alone cannot establish those properties.
This documentation change performs none of those live tests.

## Related Decisions

- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
- [ADR-102](ADR-102-establish-jenkins-deployment-configuration-boundary.md)
- [ADR-142](ADR-142-establish-original-resume-evidence-verification.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-151](ADR-151-expose-independent-named-consumer-cli.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-153](ADR-153-compose-independently-authorized-managed-discovery-runtime.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-156](ADR-156-establish-structured-historical-run-summaries.md)
- [ADR-157](ADR-157-expose-read-only-run-summary-inspection-cli.md)
- [ADR-158](ADR-158-compose-independently-authorized-complete-application-run.md)
- [ADR-159](ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md)
- [ADR-165](ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md)
