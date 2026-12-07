# ADR-169: Bound Operator-Assisted MVP and Defer Advanced Orchestration

Date: 2026-12-07

## Status

Accepted

## Context

The owner approved a narrower MVP on 2026-12-07, distinguishing
viability from completion of Features 9 and 10. The application phases,
original and derived recovery commands, and local coordination mechanisms
have offline implementation evidence. The autonomous Jenkins control
plane and credential delivery architecture in ADR-165 through ADR-168
adds substantial work before live end-to-end evidence. Passing offline
tests does not qualify a deployed system.

ADR-034 and historical handoff section 18.3 describe the original MVP,
including unattended nightly orchestration, cross-runner qualification
and retention. The core value is authorized repository observation,
durable evidence, stable DefectDojo reporting, and recoverability.
Prioritize demonstrating those outcomes on one protected runner before
building generalized orchestration infrastructure.

## Decision Drivers

- Demonstrate useful actual operation with minimal new implementation.
- Preserve existing authority, containment, scope, credential,
  provenance, durable intent and recovery invariants.
- Distinguish application viability, minimal Jenkins integration and
  wider production qualification; make evidence-supported claims only.
- Preserve deferred work and accepted designs without requiring their
  completion for this milestone.

## Decision

### Bounded operating profile

Use one independently configured deployment, one explicitly authorized
trusted Linux runner, one selected persistent storage/registry identity,
operator-installed reference plugins, one selected scanner and one
DefectDojo consumer. Retain GitHub.com and Gitea as the reference forge
scope. Begin with designated disposable repositories and destination
context; enlarge actual scope only after explicit authorization and
applicable verification.

Use the existing independent discover, scan and consume commands and
original durable run identity. Operator-assisted phase selection and
independently prepared protected records are permitted under
ADR-148/152/154/155. Preserve automatic project registration, default
configuration and native destination association within authorized work;
operator-assisted orchestration does not mean manual per-repository
onboarding or manual DD UI creation.

Use ADR-057's existing explicit environment provider for trusted
application execution. The operator selects only the references needed
by the admitted phase and supplies them through a protected, separately
controlled launcher or environment. This is not permission to bind
multiple Jenkins-managed secrets around a phase contrary to ADR-103.
Do not put secret values in job parameters, shell arguments, logs,
source trees or durable metadata. Preserve current exact operation
authorization, the minimal child environment, credential-free scanner
execution and actual isolation of the trusted process and its secrets.
The operator may select external credential provisioning rather than
the Jenkins credential store for this bounded profile. Actual
provisioning and isolation require qualification; no new launcher is
selected here.

Enforce exclusive operator-controlled execution and maintenance for
this initial deployment, including standalone/manual invocations,
actual protection against competing writers, retained evidence and
the existing applicable application locks. Use a single runner and
one authorized active invocation at a time. Establish actual access
and supervision controls; a Jenkins setting, advisory lock or operator
assertion alone is insufficient. Do not claim distributed fencing.
If storage is network-mounted, actual applicable filesystem behavior
still requires verification even with a single application runner.

Retain all evidence in this profile. Disable automatic expiration,
purge and competing retention work. The operator provisions capacity,
monitors available space, protects backups and verifies restoration.
Stop safely if capacity or protection is unavailable. This defers
ADR-021's automatic eligibility and deletion implementation, not
the obligation to preserve unresolved effects, history and evidence.
Do not perform manual deletion that would violate governing recovery
or retention constraints.

### Independent authority and supervision

Retain all current requirements in ADR-147 through ADR-159 and
ADR-161 through ADR-164. Select actual independently authenticated
observations, exact configuration, installation, identities, original
state, expected coverage and current supervision. The application
may verify records; it cannot create its own authority by reflecting
candidate inputs or claiming external conditions.

In particular, ADR-154 dynamic observations depend on actual
attempts, workspaces, admission and former-writer quiescence.
An operator cannot precompute these as affirmative records. The
existing protected-file reader requires records to be current and
available when queried; there is no implicit wait or retry.
An independently controlled producer that observes and enforces
the actual dynamic conditions, or a separately reviewed bounded
observer integration, is necessary where those conditions cannot
be met by existing controls. The generic remote authenticated
observer service is deferred; required actual supervision is not.

Before commissioning an operational run, identify the real test
runner, storage and workspace protection, trusted installations,
authorized source accounts and scopes, destination, credential
provisioning, independent issuer and supervisor identities, clock,
ownership/retention/egress/deadline and former-writer controls.
Map each required claim to its actual independent evidence source
and enforcement mechanism, including revocation and safe stop.
Prefer already available operator-controlled local mechanisms if
they demonstrably satisfy the contracts. If an essential mechanism
is absent, implement only the smallest reviewed component required
for the supported profile; if it cannot be established, stop the
affected execution. Do not substitute permissive test callbacks,
synthetic evidence or unconditional established=true.

### Minimum Jenkins integration

Refine the delivery scope of ADR-034 and ADR-102 for the initial
profile: one manually initiated, operator-assisted Jenkins pipeline
on the selected runner may coordinate independent CLI invocations
in actual dependency order, with operator-controlled authorization
and supervision at each phase boundary. The existing independently
callable CLI commands satisfy phase independence; separate Jenkins
child-job wrappers, automatic credential-store bridging and an
autonomous parent/controller are not initial acceptance requirements.
Preserve exact run identity, phase selection, protected configuration,
actual original inventory/generation and safe result handling.
Use a fixed trusted invocation mechanism, not arbitrary build
parameter commands or credential-bearing arguments. Do not occupy
a runner unnecessarily while awaiting operator input; reestablish
current admission and protected ownership before further work.

The pipeline must report FAILURE for incomplete required work,
including absent/withdrawn independent admission; findings alone
are not a failure. An operator-configured native Jenkins notification
or equivalent safe bounded integration is sufficient. Demonstrate
failure reporting and notification without leaking evidence or
credentials. Independent CLI recovery must not require Jenkins.

Keep automatic nightly triggering disabled until an independently
qualified mechanism can establish all required authority, current
dynamic supervision and safe execution without operator intervention.
A manual trigger is not a claim that unattended nightly operation
is supported. The ADR-102 parent/child architecture and ADR-165–168
external delivery architecture remain accepted designs for later
implementation; none is bypassed by falsely claiming those modes
are active. Do not activate their disabled example configuration
as a substitute for qualifying the bounded pipeline.

### Acceptance gates

These gates refine ADR-034 and historical handoff section 18.3.
No gate is satisfied merely by passing offline tests.

| Gate | Required observable evidence |
| --- | --- |
| A. Install and protect | Install reviewed pinned core and reference executables; verify actual identities, protected roots, current authority, credential handling, exclusive execution, backup/restore and available capacity. |
| B. Forge compatibility | Authorized representative GitHub.com and Gitea observations, exact checkout and stable native/UUID identity, scope denial and actual versions; distinguish synthetic failure tests from live evidence. |
| C. Scanner isolation | Actual selected scanner image, constrained mounts and egress, no unrelated secrets or privileged socket/store access, central policy and actual former-writer protection; verify unsafe output rejection. |
| D. End-to-end | Previously unregistered authorized test repository becomes a stable project with editable config; exact recorded revision scanned; full report evidence preserved and individual SARIF delivered to correct stable DD objects, including repeated import and retained triage. |
| E. Recovery | Controlled incomplete required work yields failure while independently safe work continues; consume-only recovery uses exact original retained artifacts without rescanning, preserves history and prevents stale regression; unresolved effects are reconciled or blocked. |
| F. Jenkins | Actual bounded single-runner operator-assisted pipeline invokes independent phases and preserves exit/result semantics, reports FAILURE and issues safe notification; direct CLI recovery remains possible. |
| G. Operational evidence | Document actual supported versions, installation, controls, current authority inputs, retained evidence, restore and recovery procedure, residual limitations and disabled/deferred capabilities. |

Gates A through E and applicable operational documentation demonstrate
the independently useful application. Gate F and the remaining
documentation complete this narrower integration target. Record
application viability and Jenkins integration separately; do not
claim the complete bounded MVP until all applicable gates have been
reviewed by the owner. Production, unattended, distributed and
multi-tenant qualification are separate claims.

### Issue disposition and dependency reconciliation

The following matrix covers the open technical tasks of Features 9
and 10 at the verified baseline. Completed tasks remain completed;
this decision does not reopen them. Keep deferred tasks open and
retain original objectives and evidence. Remove the approved label
from deferred or materially rescoped tasks when reconciling the
backlog; review the revised scope and dependencies and obtain a
fresh approved label before executing a materially changed task.
The owner retains story acceptance. No issue is closed as completed
solely because its work is deferred.

| Existing issues | Disposition | Reason |
| --- | --- | --- |
| #202 | Rescope | One operator-assisted pipeline; no autonomous scheduler/controller. |
| #203–205 | Defer | Separate Jenkins child jobs; independent CLI phases already exist. |
| #207 | Defer | Jenkins-managed dynamic credential binding; actual credential isolation remains mandatory. |
| #208 | Rescope | Minimal safe notification using qualified existing facilities. |
| #210 | Rescope | Verify single-runner exclusive execution and actual applicable coordination; implement only demonstrated gaps. |
| #211–212 | Defer | Distributed runner selection and cross-runner POC; actual selected root and filesystem checks remain mandatory. |
| #435–444 | Defer | General dispatch, credential transport and composition, broad coordination design, autonomous controller and remote observation infrastructure. |
| #445 | Rescope | Actual local issuer/supervisor and operator controls plan first; remove dependence on deferred generalized infrastructure. |
| #213–214 | Defer | Automated retention eligibility and deletion; retain evidence with capacity/backup controls. |
| #217–220 | Retain | Tested restore, offline and live scanner isolation, deployment identity enforcement. |
| #221 | Defer | Full two-deployment qualification; preserve single-deployment identity and access isolation. |
| #223–224 | Rescope | Minimal actual installation, bounded Jenkins and recovery/protection runbooks; remove dependency on deferred automation. |
| #225–226 | Retain | Actual authorized forge qualification; do not infer provider behavior from mocks. |
| #227–228 | Rescope | Actual standalone and bounded Jenkins success/failure/recovery gates, without cross-runner or zero-touch scheduling prerequisites. |
| #229–232 | Defer | Formal versioned reference-plugin distribution and automated release infrastructure; reviewed pinned installation and evidence remain required. |
| #447 | Current | Scope decision and acceptance gates; no implementation or live compatibility claim. |

The minimal local protection and observation plan is the next priority.
Review existing evidence and installed facilities before creating new
infrastructure tasks. Reuse existing approved unchanged tasks where
possible. Separate actual implementation gaps from qualification
activities; do not create a portfolio of speculative prerequisites.
Use one technical task per PR; preserve explicit approvals for
material scope changes. Report actual gate status independently of
the number of completed or deferred tasks.

### Handoff convention

Every subsequent development handoff must identify the bounded MVP
target, deferred work, remaining acceptance gates and actual blockers.
Prioritize demonstrated viable operation over completing Features 9
and 10. Preserve the period shorthand and immediate squash auto-merge
policy. End development status messages and handoffs with an explicit
**Next action:** stating the operator action needed, or that none is
needed and what the next status check will determine.

## Alternatives

- Complete generalized Features 9 and 10 before live operation:
  rejected for the initial milestone because it delays evidence of
  the core value and adds unverified infrastructure dependencies.
- Treat existing offline implementation as a working deployment:
  rejected because actual provider behavior and supervision are unknown.
- Remove current authority checks or treat a single runner as proof
  of protection: rejected because scope, containment and effect
  reconciliation remain security-critical.
- Omit Jenkins entirely from the integration target: rejected because
  the owner retains a minimal Jenkins orchestration requirement.
- Replace automation with manual project registration or DD UI work:
  rejected because automatic authorized onboarding is core MVP value.

## Consequences

The first usable deployment requires operator participation and
retained evidence, with associated labor and storage costs. It does
not support unattended operation or promise cross-runner recovery.
The shorter path exposes real deployment and provider constraints
before investment in generalized infrastructure. If actual protection
cannot be established, the MVP remains blocked; there is no waiver
of operational authority or credential boundaries.

## Compatibility and Migration

No code, persisted schema, credential provider contract or plugin
contract changes in this decision. Keep the existing autonomous
architecture and completed work for future development. Retain
independent CLI execution and all current recovery semantics.
Do not silently enable previously disabled configuration or migrate
operator credentials. Future automation requires the applicable
reviewed architecture and actual qualification.

## Verification

Review the matrix against live issue scopes and the accepted
decisions. Verify the actual selected test deployment and observable
gates in separately authorized tasks. At this decision, only offline
implementation evidence and existing empirical fixtures are known;
no full operational run, live supervisor qualification, single-runner
Jenkins integration or release acceptance is established by this PR.

## Related Decisions

- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-034](ADR-034-define-initial-integration-scope-and-extension-policy.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-066](ADR-066-establish-descriptor-owned-filesystem-coordination.md)
- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
- [ADR-102](ADR-102-establish-jenkins-deployment-configuration-boundary.md)
- [ADR-103](ADR-103-establish-scoped-jenkins-credential-binding.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-158](ADR-158-compose-independently-authorized-complete-application-run.md)
- [ADR-159](ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md)
- [ADR-165](ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md)
- [ADR-166](ADR-166-establish-independent-jenkins-authority-and-supervision-handoff.md)
- [ADR-167](ADR-167-validate-protected-jenkins-configuration-and-original-phase-inputs.md)
- [ADR-168](ADR-168-establish-one-use-external-credential-provider-boundary.md)
