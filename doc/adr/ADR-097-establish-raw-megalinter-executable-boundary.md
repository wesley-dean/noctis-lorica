# ADR-097: Establish Raw MegaLinter Executable Boundary

Date: 2026-12-04

## Status

Accepted

## Context

Task #152 implements raw scanner invocation before POC B and the
coverage classifier (#162). ADR-045 requires actual version and
analyzer evidence for a success or partial scan response; process exit
and file presence are insufficient. ADR-095 and ADR-096 govern the
operator-owned policy, image identity and central configuration digest.
The trusted checkout and preservation boundaries remain separate.

## Decision Drivers

- Execute only the independently selected immutable local image.
- Restrict mounts, credentials, network and resource declarations.
- Preserve raw exit and report evidence without claiming coverage.
- Distinguish CLI termination from daemon-owned container cleanup.
- Maintain the existing executable protocol and avoid premature
  MegaLinter-specific semantic claims.

## Decision

Provide noctis-megalinter-scanner and an inert installation manifest
example with the scan capability and docker executable requirement.
Use the existing ADR-045 request shape. Its integration-specific
configuration is a derived, closed launch envelope, not an editable
deployment instance document. Trusted orchestration supplies the
ADR-095 policy, ADR-096 repository digest/local image ID and declared
version, explicitly selected local runtime paths, original storage and
workspace roots, excluded roots and resolved per-attempt timeout.
Do not accept a credential, arbitrary runtime arguments or an implicit
image selector. The caller independently authorizes the full request
and verifies exact source revision and original run inputs.

Require existing canonical storage and workspace roots that do not
overlap. Source and output must be distinct siblings under an exclusive
private attempt directory inside workspace, with an initially empty
output root. Require caller-owned private directories under stable
trusted ancestry. Never mount the output parent, persistent storage,
daemon socket or another job's workspace. Runtime executable, daemon
socket and protected empty configuration directory must be outside
both storage and workspace. Require the local daemon to observe the
same host filesystem. This is a trusted host precondition, not a
property proved by the command.

Use ADR-096 explicit local Docker selection, bounded process exchange
and cleanup. Construct a fixed direct create vector with no shell or
ambient Docker context. Reinspect repository digest association and
local image ID, compare declared label and exact central YAML hash.
Create using the local image ID, pull never, no restart, no network,
private IPC, all capabilities dropped, no-new-privileges, no daemon
log driver, explicit CPU, memory (swap total equal to memory) and PID
limits. Bind source read-only to /tmp/lint, central YAML read-only to
/etc/noctis/central.yml and only the new megalinter-reports child
read-write to /tmp/noctis-reports. Disable recursive bind inclusion
and use private propagation. Reject mount CSV delimiters/quotes;
do not interpret a path as additional options. Set only fixed
MegaLinter environment selectors for default workspace, central config,
report folder, no fixes and no report clearing. No credential variables,
arbitrary environment values or source-local configuration path are
forwarded. The image's configured user and writable root filesystem
remain reviewed runtime/image preconditions, not independently enforced
non-root or root-filesystem isolation. Actual central policy precedence
and runtime compatibility must be demonstrated by POC B.

The initial argument choices use documented Docker bind-mount controls
and MegaLinter configuration variables. These references are design
inputs, not proof that an installed image supports them:

- [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
- [MegaLinter configuration](https://megalinter.io/latest/configuration/)

Use a deterministic generation-specific container name. After create,
accept only the exact returned nonzero container ID and verify the
created container's image ID before starting. Recheck central YAML
immediately before start. Start detached and obtain raw exit status
using wait; accept only a bounded integer exit code. Do not interpret
findings-related statuses. Keep stdout/stderr bounded and discard
runtime diagnostics; scanner-native reports and logs are preserved in
their original report tree if produced. The daemon log driver is
disabled to avoid unbounded daemon console logs; actual diagnostic
coverage must be qualified. No automatic retry or pull is performed.

Use one monotonic attempt budget across image inspection and container
commands. A separate bounded 15-second cleanup command removes the
exact returned ID with its anonymous volumes. Normal successful
removal is recorded as confirmed local daemon evidence; failure is
uncertain. CLI timeout is not evidence that the container stopped.
If create is interrupted or returns no trustworthy ID, do not remove
by an unverified name. Retain the deterministic name for independent
operator reconciliation. Process interruption or outer plugin timeout
can prevent cleanup and evidence publication. The supervisor must
reserve time for cleanup and independently establish daemon
quiescence before trusting outputs or reusing a workspace; otherwise
quarantine. The scanner boundary cannot enforce daemon-side fencing
or guarantee termination. Do not confuse lock release or process
exit with daemon cleanup.

Retain raw stage, nullable raw exit code, timeout flag, cleanup
classification, deterministic name, optional container ID, report
state and nullable post-attempt YAML comparison. Observe only whether
the expected report root is present/nonempty, empty, unavailable or
unobserved; when cleanup is uncertain, do not inspect the report
tree. After confirmed removal or no create attempt, compare central
YAML again. This detects observed change, not a change restored
between observations. The caller must preserve the verified central
bytes through execution. Do not traverse, classify, copy or publish
reports at this boundary.

Write a separate version-one raw-execution.json record in the protected
caller output root, outside the scanner-mounted megalinter-reports
directory. Include original correlation/identity, configuration
checksum, repository digest, local image ID and optional declared OCI
version; do not persist raw runtime responses, source contents or
credentials. Use exclusive no-follow file creation with mode 0600.
This is transient workspace evidence, not a durable manifest or
authorization grant. Interruption may leave missing or invalid evidence;
later trusted code must validate and correlate it before use. No
generation publication or durable checkpoint is performed here.

Until POC-backed classification exists, the wire adapter always emits
a correlated failure with null result and exit one. If raw exit and
cleanup were observed with unchanged YAML, use the incomplete error
code; otherwise a fixed operation or preparation failure. This
preserves ADR-045 rather than fabricating actual tool version, SARIF
support or analyzer coverage. A raw exit of zero or one does not
establish success or failure of analysis. Task #162 must integrate
validated semantic interpretation before the executable can return
success or partial results. The raw evidence record and original
reports remain available for independently authorized inspection.

## Considered Alternatives

- Return success on container exit zero: rejected because it cannot
  establish expected analyzer coverage or runtime version.
- Add an unreviewed result shape to the generic protocol: rejected
  because existing failure/null and success/partial contracts govern.
- Use a single attached docker run and assume client timeout stops
  the container: rejected because the daemon owns execution.
- Automatically remove by name after an uncertain create: rejected
  because ownership of the existing object is not established.
- Mount the entire output root or host socket: rejected because
  trusted evidence and daemon authority must remain separate.

## Consequences

The executable provides a bounded, inspectable raw-runtime boundary.
Fake runtime tests capture command arguments, exit evidence and cleanup
uncertainty without actually invoking Docker or MegaLinter. The
initial reference scanner cannot yet produce a normalized successful
observation. Actual image behavior, analyzer semantics, runtime security
and central configuration precedence remain unverified. Operator
quarantine and reconciliation are required for ambiguous daemon state.

## Compatibility and Migration

The common and observation wire schemas remain unchanged. The
reference integration's derived launch configuration and temporary
raw evidence are new, separately documented version-one conventions.
No new Python dependencies or durable state migration is introduced.

## Open Questions and Follow-Ups

- #161 must characterize the authorized installed MegaLinter version.
- #162 must interpret actual raw evidence without fabricated coverage.
- #153 composes verified checkout, current authorization and scanner
  invocation; #164 provides bounded worker orchestration.
- POC B must establish mount, network, resource and configuration
  isolation, actual report behavior and cleanup on interruption.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-049](ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
- [ADR-096](ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md)
