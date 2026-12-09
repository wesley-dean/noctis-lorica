# ADR-175: Select Bounded Local Independent Supervision

Date: 2026-12-08

## Status

Accepted

## Context

Task #459 requires actual managed offline Semgrep and Trivy execution
under ADR-169, ADR-171, ADR-173 and ADR-174. The implementation and
synthetic checks do not establish external authority or actual
enforcement. Task #478 selects a minimum local commissioning profile;
it does not install a privileged component or authorize live execution.

The operator selected yaoguai, a general-purpose Linux host, for a
disposable POC, and authorized planning separate execution and
supervision identities. The production DefectDojo environment and
production repositories are excluded. Read-only operator observations
on December 8 establish the following candidate environment:

- Ubuntu 26.04.1 LTS, amd64, local ext4 on LUKS-backed storage;
  8 logical CPUs, 738 GiB available disk space and approximately
  6 GiB available memory at observation.
- Docker 29.1.3, API 1.52; root-owned, docker-group writable Unix
  socket, AppArmor, seccomp and cgroup namespaces reported enabled.
  No Docker authorization plugin is configured.
- Rootless Docker launcher and rootlesskit were not found on PATH.
  newuidmap and newgidmap are present. Rootless compatibility is
  not established. KVM and libvirt utilities are available.
- Systemd 259, Python 3.14.4, synchronized clock at observation.
- Operator account has sudo and Docker group membership.
- Existing local MegaLinter v10.2.0 image with reported local image
  ID and repository digest both
  sha256:5e2a790018a560430fcc36ab367f87a99f8e9f9a1f0af968aa9bb6db944fdf1f.
  The guarded volume projection from #476/#477 returned null.

These are time-bounded observations, not proof of actual isolation.
No separate executor, protected issuer store, independently enforced
launch or dynamic observation producer has been established. No
network-enabled acquisition, VM creation or host change is authorized.

The current runtime selects a local Docker executable and Unix socket.
ADR-171 requires the selected numeric container UID/GID to equal the
local trusted executor and private directory ownership, with actual
daemon mapping independently checked. Rootful daemon access grants
effective administrative capability; placing the executor in the
Docker group defeats protection of root-owned authority records.
The existing digest-keyed observation reader immediately reads an
already published record. Actual checkpoint attempt, workspace and
created container identities cannot all be known before execution.
Precomputing affirmative observations or guessing filenames cannot
meet the existing contract.

## Decision drivers

- Preserve all independent authority, provenance, containment,
  credential separation and former-writer requirements.
- Limit the MVP to one operator-assisted local deployment, one active
  scan worker and explicit authorization for each live experiment.
- Avoid privileged application execution and unrestricted Docker
  access, including indirect access through an unrestricted wrapper.
- Minimize new privileged code and persistent infrastructure.
- Prefer observable enforcement and bounded failure over unsupported
  assurance. Stop if a required control cannot be demonstrated.

## Decision

Select a single operator-started, time-bounded local supervision
session, with an unprivileged dedicated executor and a separately
root-controlled supervisor. Use a narrow typed mediation boundary
for the selected scanner's Docker operations and a synchronous local
observation rendezvous. Reuse the existing rootful Docker runtime
only when the operator can demonstrate that the selected POC scope
and unrelated resources are independently protected. Otherwise use
a disposable isolated guest or stop; do not weaken these requirements
to accommodate the desktop host. The first privileged integration
tests must use an isolated disposable test environment, not a
production daemon or unrestricted desktop installation.

This is a selected candidate architecture, not an implementation,
authorization to create accounts or a qualification result. Reuse
an existing independently controlled mechanism if later demonstrated
equivalent; the operator must review any consequential deviation.

### Roles and trust boundaries

The operator and root-controlled supervisor are trusted administrative
principals. The supervisor is independent of the application executor
and scanned code. The Docker daemon, kernel, reviewed installation and
operator's administrative access remain trusted. This profile does not
claim protection from a malicious root administrator, Docker daemon
compromise, kernel compromise or a concurrent unauthorized host
administrator. Host administrators must exclude competing operations
during the session; if that cannot be enforced, use an isolated guest.

The dedicated non-root executor has no sudo, Docker group, direct
rootful daemon socket, privileged service credentials or write access
to the independent authority, issuer, observation and mediation
installation roots. The executor retains only its required protected
application state and private attempt directories. The installed
application is trusted to execute its reviewed logic; untrusted source
and native scanners are outside that trust boundary. Treat even
executor-originated mediation requests as untrusted input to privileged
code. Do not claim the ability to protect executor-owned application
state from an arbitrary compromise of that executor.

The independently controlled supervisor may access the selected daemon,
observe actual host and container state, issue protected records and
stop the exact authorized operation. It must not execute application
code, plugins, repository scripts or scanner configuration as root.
Use a separately installed, reviewed, root-controlled implementation,
fixed environment and absolute executable paths. The root-owned
installation and independent record directories are readable only
where required, and not writable by the executor or scanner. Existing
protected-file ownership and canonical path checks remain in force.

### Restricted scanner operation boundary

Select one independently authorized immutable deployment and scan plan,
including the exact installed implementation, original or derived
generation, expected attempt, image identity, central YAML digest,
numeric identity, prepared intelligence, timeout, resource limits and
permitted workspace roots. Independently validate actual durable started
intent before admitting operations with dynamically allocated identities.
No credentials or production destinations are required for this POC.

The supervisor mediates only the fixed required image inspection,
container creation, exact-container inspection, start, wait and
removal operations for that authorized attempt. The mediator derives
the operation and arguments from separately pinned policy and actual
state, rather than forwarding arbitrary Docker CLI arguments or API
requests from the executor. Retain fixed offline launch arguments and
independently check the complete mount mapping, source/destination
roles, numeric user, exact image, network prohibition, capabilities,
limits, read-only inputs and private writable outputs. No arbitrary
Docker endpoint, exec, pull, build, privileged mode, socket mount,
host namespace, unrelated resource or container-name-only cleanup.

Use an explicit state machine; reject skipped, reordered, repeated,
unknown or conflicting mutations. Retain the full daemon-returned
container identity and correlate every subsequent operation with the
same admitted attempt. Refuse unknown IDs and never enumerate or
remove unrelated containers for recovery. A create with uncertain
identity or cleanup leaves the attempt unresolved and requires
independent reconciliation. Preserve existing local inspector and
command behavior for explicitly selected historical profiles; do not
expose a generic Docker proxy or silently substitute the mediated
profile. New typed composition must be explicitly selected and bound
to the protected deployment and actual intent.

Validate canonical mount source paths, protected ancestry, ownership,
mount identity and permitted directory roles independently; reject
symlinks, mount aliases and unexpected sources. A pathname check is
not protection against replacement between check and use. The
supervisor must establish actual exclusive writers and stable mount
sources through creation and use, or refuse admission. Do not grant
privileged arbitrary reads or writes into executor-selected paths.
No privileged operation may consume an unreviewed executable,
configuration or shell command from the executor.

### Local observation rendezvous

Refine ADR-154 and ADR-173 only for an explicitly selected local
supervised profile. Preserve the existing immediate protected-file
reader for legacy use and historical corroboration. Add a bounded
synchronous request/response mechanism for live dynamic queries;
do not wait for guessed files or auto-publish affirmative assertions.

Use an operator-created, protected local Unix socket or equivalent
local peer-authenticated channel owned by the independent supervisor.
The trusted client validates the selected endpoint and authenticates
the supervisor peer; the supervisor authenticates the selected
executor UID and admitted session. Require bounded framed messages,
closed operation and query schemas, finite connection and exchange
budgets, exact request correlation, and no implicit reconnect,
retry, transport downgrade or fallback to affirmative records. Deny
unknown or stale sessions, malformed messages, unauthorized peers,
and out-of-order operations. No network listener or credential broker.

Use the existing canonical exact ADR-154 and ADR-173 query and record
semantics. Send the actual query to the independent supervisor,
which checks independently selected intent and actual controls, then
publishes the corresponding exact protected record atomically before
returning success. The runtime rereads and validates that exact
record using existing digest-keyed protected-file logic. The child
and parent use the same independently selected transport; the parent
corroborates retained stage records, not a newly generated substitute.
Only the producer can publish or withdraw records. A successful
rendezvous is not itself evidence of the asserted condition.

Preserve current authority and observation expiry limits, including
the five-minute maximum for ADR-173 stage evidence. Retain the
last exact preparation and launch observations through publication;
quiescence and administrative authority remain current as governed
by ADR-174. Preserve existing query and record versions unless an
explicitly reviewed versioned selector is needed for live composition.
No change to historical manifests, original checkpoint semantics or
consume-only recovery requirements.

### Enforcement and stopping

The supervisor owns admission and the independently enforced exclusive
session covering active invocation, maintenance and retention. Reuse
existing application locks as complementary coordination, not the
sole fencing mechanism. Before starting work, verify actual deployment,
storage, installation, authority, clock, capacity and allowed source
scope. Before preparation, establish the actual started attempt and
private workspace. Before start, independently verify the full created
container ID, actual mount projection, effective identity enforcement,
network prohibition and resource constraints. Recheck original
intelligence and current authority as already required. After exit,
independently verify actual former-writer absence and continued
protection before acknowledging quiescence.

Own an independent whole-session deadline and actual stop capability,
including the case of a blocked or terminated executor, supervisor
failure, lost channel, changed authority or expired intelligence.
A bounded local watchdog or operator-controlled service lifecycle
must enforce the deadline independently of a waiting client. A process
exit or Docker removal alone does not prove former-writer absence.
Stop admitting operations on loss of protection; revoke current
authority and stop only positively identified admitted resources,
using the separate bounded cleanup budget. Preserve original evidence
and unresolved intent on uncertain cleanup; require independent
reconciliation before further affected work. Do not issue success
after a control fails. No automatic deletion or cache lifecycle.

The initial session may require operator participation for actual
independent measurements. Manual review is permissible only at real
bounded synchronous handoffs with current enforcement and the same
closed evidence checks. It must not require the operator to type
affirmative records on faith, race the reader or manually onboard
each repository. Long-term unattended operation is not selected.

## Alternatives considered

- Direct Docker group membership or generic sudo Docker wrapper:
  rejected because the executor can obtain effective root access
  and write the supposedly independent records.
- Rootless Docker: potentially attractive, but the necessary
  launcher was not found on the selected host and default UID/GID
  mapping does not establish ADR-171's same-numeric-identity contract.
  Reconsider only with actual compatible mappings, independent
  control and separately authorized installation; do not assume
  a rootless daemon automatically enforces the selected plan.
- Docker authorization plugin or existing policy gateway: prefer
  if demonstrated adequate. None is configured in the observed
  daemon. Introducing a daemon-wide policy plugin would affect
  unrelated workloads and requires separate review.
- Separate rootful daemon on the desktop: not selected as the
  default; a separate socket alone does not constrain effective
  privilege, and daemon storage/network configuration can affect
  the host. An isolated guest is preferable for initial privileged
  integration tests and remains a fallback for actual qualification.
- Disposable VM alone: useful host separation, but does not prove
  independent supervisor authority within the guest, correct
  effective UID/GID mapping or exact dynamic evidence. Memory and
  image staging costs also require measurement.
- Manual prepublication or polling for guessed attempts: rejected
  because current conditions and exact identifiers are not known
  in advance, and the reader has no bounded rendezvous.
- General remote supervision service, distributed leases or
  autonomous orchestration: deferred under ADR-169; unnecessary
  for the selected single-session MVP.

## Consequences

The selected architecture requires a small security-sensitive
mediation and observation implementation before actual qualification.
Do not install privileged code on yaoguai merely because the plan is
accepted. The operator must separately authorize an isolated
commissioning environment, accounts, installation, socket and
lifecycle setup, and each live experiment. No production DefectDojo
access, scanner network access or automatic intelligence acquisition
is introduced.

The root-controlled mediator is part of the trusted computing base;
its allowed operation set, path handling, state transitions and
failure behavior require focused adversarial review. Prefer code
reuse at unprivileged boundaries, but do not import arbitrary
application code into a privileged process. If independent controls
cannot be implemented or tested within this bounded profile, report
the blocker and reconsider the architecture explicitly. A successful
local experiment would establish only the observed single-runner
profile, not multi-tenant or general production readiness.

## Implementation and verification

Proceed in separately approved, reviewable tasks, in dependency order:

1. Specify the closed local session and typed command/observation
   wire contracts and explicit protected selection; implement and
   test the unprivileged client and existing record corroboration
   without privileged host changes. Exercise both parent and
   scanner executable queries, historical file-mode compatibility,
   exact correlation, denial, timeout and peer authentication.
2. Implement and test the minimum root-controlled mediator and
   independent observation/enforcement session for the fixed
   scanner operations. Split further if necessary for security
   review. Test with inert fake daemon operations first, including
   unauthorized peers, path substitution, arbitrary arguments,
   scope escape, declared image volumes, unsafe mounts, competing
   invocation, expired authority, unknown container identity,
   termination and uncertain cleanup. Do not deploy it on the
   desktop under implementation authorization.
3. Compose the explicitly selected local profile through actual
   managed original, derived and complete-run CLI paths, with
   dedicated prepared-profile integration regressions. Keep
   historical reading and consumption independent of live
   supervision. No generic remote observer or automatic launch.
4. Obtain operator approval for isolated commissioning and actual
   independent controls; coordinate #210 and #220. Verify actual
   executor cannot write authority or access unrestricted Docker,
   positive and negative scope/ownership checks, denial of competing
   execution and maintenance, deadline stop, revocation, exact
   container removal and actual writer absence. Record the actual
   environment and sanitized results. Do not use a real production
   repository or credential. Stop on missing controls.
5. Resume #459 under separate live authorization, including genuine
   independently verified Semgrep/Trivy intelligence preparation,
   clean and positive controls, actual individual SARIF, native
   versions, offline isolation, safe failure and original evidence
   preservation. Record qualification gates separately.

Task #478 is documentation only. The above work requires explicit
task approval and, where applicable, separate operator authorization
before host changes or experiments. Task #444 remains deferred.
No affirmative record may be manufactured to obtain passing tests
or establish operational qualification. Synthetic negative and
positive fixtures are regression evidence only.

## Related Decisions

- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-163](ADR-163-compose-independently-authorized-cross-run-rescan.md)
- [ADR-166](ADR-166-establish-independent-jenkins-authority-and-supervision-handoff.md)
- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
- [ADR-171](ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
- [ADR-173](ADR-173-establish-independent-offline-scanner-executable-handoff.md)
- [ADR-174](ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md)
