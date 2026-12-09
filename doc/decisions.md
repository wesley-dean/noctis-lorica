# Architecture decisions

## Current Decisions

### ADR-000: Capability scope, epistemic honesty, and separation of concerns

[ADR-000](adr/ADR-000-capability-scope-and-epistemic-honesty.md) establishes
honesty about capabilities, evidence-oriented reasoning, and strict scope
discipline. It prohibits unsupported claims, overcommitment, and substituting
agreement for accuracy. It continues to govern repository assistance and
engineering decisions.

### ADR-001: Shared standards and three-phase development

[ADR-001](adr/ADR-001-adopt-shared-coding-standards.md) adopts the verified shared
standards and explicitly activates the three-phase profile. Human approval
controls story decomposition and task execution; proposed stories cannot
trigger implementation automatically. Feature milestones include stories and
their eventual tasks, but not pull requests, under explicit local policy.

### ADR-002: Adopt Python as the Primary Implementation Language

[ADR-002](adr/ADR-002-adopt-python-as-the-primary-implementation-language.md)
selects Python for the core because the application requires structured domain
models, durable state, API integration and deterministic testing. Bash and other
executable tooling remain valid integration choices, including reuse of the
existing SARIF uploader when verified. The runtime version and dependency set
remain implementation decisions.

### ADR-003: Adopt Clean Architecture and a Plugin-Based Microkernel

[ADR-003](adr/ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
establishes application-owned ports, domain invariants, a composition root and
an external plugin runtime. Product-specific adapters sit outside the core so
previously unknown compatible plugins can be introduced without core edits. This
is a small clean/hexagonal microkernel, not a requirement for a speculative
distributed framework.

### ADR-004: Establish Independently Executable Processing Phases

[ADR-004](adr/ADR-004-establish-independently-executable-processing-phases.md)
defines discovery, scanning and consumption as independently executable phases
with durable run-specific inputs and outputs. The complete invocation
coordinates actual dependencies, and DD is the only MVP consumer. A downstream
failure need not repeat scanning or depend on another process's workspace.

### ADR-005: Separate Application Execution from External Orchestration

[ADR-005](adr/ADR-005-separate-application-execution-from-external-orchestration.md)
keeps Noctis an independently usable CLI and assigns scheduling, runner
selection, appropriate secret binding and notifications to an external
orchestrator. A single nightly Jenkins entry coordinates independently callable
phase jobs instead of estimated offsets or child-to-child triggering. Required
incomplete work produces FAILURE after safe independent results are collected.

### ADR-006: Distribute the Application as an Installable Python Package

[ADR-006](adr/ADR-006-distribute-the-application-as-an-installable-python-package.md)
requires an isolated, versioned Python package and console command rather than a
mandatory custom application container. Upstream tool images remain configurable
and reference plugins use the same public contract as external ones.
Distribution identifiers, Python support and publication channels require
validation.

### ADR-007: Discover Operator-Installed Plugins at Runtime

[ADR-007](adr/ADR-007-discover-operator-installed-plugins-at-runtime.md) limits
plugin discovery to operator-configured protected locations and inert manifests.
Installed implementations and configured instances are distinct; unconfigured
plugins are not executed and invalid or duplicate registrations are explicit
errors. The application does not automatically download, install or update
plugins.

### ADR-008: Establish Versioned, Language-Independent Plugin Contracts

[ADR-008](adr/ADR-008-establish-versioned-language-independent-plugin-contracts.md)
establishes versioned JSON request/response contracts for forge, scanner and
consumer capabilities. Integration implementations can be written in different
languages and must pass conformance tests rather than rely on undocumented
behavior. Persisted requests contain references and metadata, not credential
values.

### ADR-009: Execute Plugins as Independent Processes

[ADR-009](adr/ADR-009-execute-plugins-as-independent-processes.md) uses
independent executable processes with validated input/output, diagnostic and
exit semantics, timeouts and output bounds. Minimal scoped environments keep
unrelated secrets out of plugin operations. A subprocess is not an OS sandbox,
and installed plugins remain trusted dependencies.

### ADR-010: Normalize Multi-Forge, Multi-Account Repository Discovery

[ADR-010](adr/ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
normalizes authorized GitHub.com and Gitea discovery across configurable forge
installations, accounts and namespaces. Native repository IDs are opaque and
installation-scoped, so overlapping account visibility consolidates without
conflating unrelated installations. Partial enumeration remains a failure with
valid independent results retained, never evidence of deletion.

### ADR-011: Establish Scanner, Artifact, and Consumer Capability Contracts

[ADR-011](adr/ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
defines scanner and consumer capability boundaries so observation, evidence
preservation and delivery remain independent. MegaLinter interpretation belongs
to its plugin and DD selection is limited to validated original analyzer SARIF.
Future source-dependent capabilities can be expressed without implementing
speculative integrations or historical source retention.

### ADR-012: Adopt Application-Owned UUIDs and External Identity Bindings

[ADR-012](adr/ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
establishes immutable application-owned UUIDs and instance-scoped external
bindings. Authorized renames with unchanged native identity retain project
associations; recreated names or unrelated installations do not establish
continuity. Explicit reconciliation preserves historical bindings rather than
inferring identity from names.

### ADR-013: Establish Persistent Project Registry and Lifecycle Management

[ADR-013](adr/ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
makes the persistent registry authoritative for identity, internal lifecycle and
associations. Active, archived and deleted states are independent of observed
availability and scan coverage, and current authorization constrains processing.
Discovery cannot reactivate inactive records or implicitly delete remote
objects.

### ADR-014: Allocate Project Names and Resolve Naming Collisions Deterministically

[ADR-014](adr/ADR-014-allocate-project-names-and-resolve-naming-collisions-deterministically.md)
assigns names once, resolves automatic collisions with deterministic numeric
suffixes and respects historical reservations and remote occupancy. Explicit
preferred mappings are supported but conflicts require reconciliation rather
than silent suffixing or adoption. Names are reporting labels, not identity
keys.

### ADR-015: Automatically Register Authorized Repositories and Generate Default Configuration

[ADR-015](adr/ADR-015-automatically-register-authorized-repositories-and-generate-default-configuration.md)
automatically registers newly discovered authorized native identities and
generates a minimal editable configuration with inherited defaults. Recovery
must preserve the allocated UUID and operator edits across interrupted
initialization. Inactive records stay inactive and remote provisioning remains
independently reconciled.

### ADR-016: Preserve Historical Identities, Bindings, and Tombstones

[ADR-016](adr/ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
retains historical UUIDs, native bindings, allocated names and logical
tombstones independently of report expiry. Explicit migration preserves former
associations and provenance; ordinary discovery never reclaims them. Exceptional
reclamation or destructive remote operations require separate authority and
governance.

### ADR-017: Use Layered Declarative JSON Configuration

[ADR-017](adr/ADR-017-use-layered-declarative-json-configuration.md) uses
declarative JSON, with runtime overrides above environment, JSON and built-in
defaults, while retaining MegaLinter's native centrally managed YAML. Operator
settings and application-owned state remain separate and resolved run
configuration is retained without secrets. Current authorization and lifecycle
override stale run permissions.

### ADR-018: Delegate Persistent Storage Provisioning to the Operator

[ADR-018](adr/ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
defines an operator-managed filesystem contract with durable shared visibility,
atomic publication, effective coordination and detectable storage failure.
NAS/NFS is a deployment option rather than an application dependency; wrong or
absent storage must not fall back silently. Transport provisioning and backups
remain operator responsibilities.

### ADR-019: Preserve Complete Scanner Output Directories Verbatim

[ADR-019](adr/ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
preserves the entire original `megalinter-reports` tree by copying it verbatim,
including aggregate SARIF, logs, SBOMs and auxiliary output. Trusted staging and
validation reject unsafe objects and prevent partial publication without moving
or transforming original files. DD selection is separate and compression remains
deferred.

### ADR-020: Establish Immutable Scan Generations, Manifests, and Provenance

[ADR-020](adr/ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
establishes immutable scan generations and separate manifests recording exact
source, configuration, tool and analyzer identities, coverage and file
checksums. Published evidence is not overwritten during recovery and a mutable
latest pointer cannot identify resume inputs. Available vulnerability
intelligence provenance and integrity limitations must be explicit.

### ADR-021: Establish Retention, Backup, and Recovery Responsibilities

[ADR-021](adr/ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
separates configurable report retention from durable registry history and
protects unfinished or indeterminate evidence from silent expiration. Operators
own backup and recovery; a missing or corrupt registry fails closed rather than
being silently recreated. Restoration must retain UUIDs, bindings and
reservations, and storage optimization remains deferred.

### ADR-022: Support Checkpointed Execution and Independent Phase Recovery

[ADR-022](adr/ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
establishes durable run, project and analyzer/operation checkpoints so
incomplete consumption can resume without repeating confirmed scan or delivery
work. Recovery uses specific immutable generations and original resolved inputs
subject to current authorization. Interrupted remote operations require
reconciliation and original attempts remain auditable.

### ADR-023: Establish Idempotent Consumption and Remote State Reconciliation

[ADR-023](adr/ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md)
distinguishes confirmed remote completion, definite failure and indeterminate
outcomes when remote mutation and local checkpointing cannot be atomic.
Reconcile ambiguity against native destination state before retrying and require
operator intervention if it remains unresolved. Freshness protection prevents
stale imports and no exactly-once promise is made.

### ADR-024: Distinguish Resume, Replay, and Rescan Operations

[ADR-024](adr/ADR-024-distinguish-resume-replay-and-rescan-operations.md)
distinguishes resume and retry from deliberate replay and a new rescan
generation. Original run settings and immutable evidence are preserved, with
current authorization and lifecycle rechecked and current secrets resolved by
reference. Historical delivery must not silently supersede newer observations.

### ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations

[ADR-025](adr/ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
uses bounded workers and a cross-runner single-writer registry policy, with
coordinated destination streams, publication, checkpoints and retention.
Independent manual and scheduled operations must honor the same safety contract.
Jenkins concurrency alone and atomic single-file writes are insufficient; verify
actual shared-storage coordination.

### ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures

[ADR-026](adr/ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
requires independent valid work to continue through localized failures while
incomplete required processing produces nonzero status and Jenkins FAILURE.
Shared integrity or authorization failures stop unsafe work, and legitimate
exclusions remain distinct from failure. The operator receives actionable
failure context while valid findings remain available.

### ADR-027: Establish Persistent DefectDojo Product, Engagement, and Test Associations

[ADR-027](adr/ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
establishes stable instance-scoped native DD Product, Engagement and
analyzer-specific Test bindings, with automatic authorized provisioning and
explicit adoption. Only validated individual original SARIF is ingested into
stable Tests; the aggregate is preserved but not consumed. Human triage,
conservative closure policy, actual API/parser validation and reconciliation
govern reimports and any uploader reuse.

### ADR-028: Abstract Credential Resolution and Enforce Least Privilege

[ADR-028](adr/ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
abstracts externally managed credential references through a port that supports
Jenkins and independent CLI execution. Forge access is read-only, DD access is
scoped, and scanners receive no forge/DD credentials. Minimal process
environments, redaction and current authorization protect credentials during
normal operations and recovery.

### ADR-029: Isolate Untrusted Source Analysis from Trusted Orchestration

[ADR-029](adr/ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
separates trusted orchestration and publication from untrusted source, local
configuration and reports. Constrained scanners receive no privileged Docker
socket, unrelated credentials or permanent registry/artifact access; central
scanner configuration and controlled egress govern execution. Unsafe report
objects and paths are rejected and actual isolation must be demonstrated.

### ADR-030: Establish Plugin Trust and Software Supply-Chain Boundaries

[ADR-030](adr/ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
treats installed executable plugins as trusted supply-chain dependencies rather
than sandboxed data. Operator-protected search roots, inert manifest validation,
pinned identities and scoped execution constrain integration risk. Runtime
discovery never grants untrusted source or remote plugin downloads control-plane
authority.

### ADR-031: Preserve Deployment and Organizational Data Isolation

[ADR-031](adr/ADR-031-preserve-deployment-and-organizational-data-isolation.md)
establishes deployment and organizational isolation with explicit authorized
namespace and destination scopes. Separate credentials, storage, settings and
execution contexts must protect confidential full reports, with enforceable
isolation where required. Repository visibility is not permission to scan,
retain or export evidence.

### ADR-032: Distinguish Complete, Partial, and Failed Security Observations

[ADR-032](adr/ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
distinguishes complete, empty, inapplicable, partial, missing and failed
analyzer observations using actual scanner semantics. Neither file existence nor
source equality establishes current coverage, and unchanged commits remain
eligible for nightly observation. Incomplete evidence cannot imply remediation
or justify closure of previous findings.

### ADR-033: Separate Operational Execution Status from Security Posture

[ADR-033](adr/ADR-033-separate-operational-execution-status-from-security-posture.md)
separates operational execution outcome, observation coverage, vulnerability
severity and analyst disposition. Severe findings alone do not fail execution
and successful execution does not establish security. DD owns human triage; scan
evidence alone cannot establish actual incident reductions.

### ADR-034: Define Initial Integration Scope and Extension Policy

[ADR-034](adr/ADR-034-define-initial-integration-scope-and-extension-policy.md)
limits MVP integrations to GitHub.com, Gitea, MegaLinter and DefectDojo while
retaining the generic extension contract. SonarQube, GitLab, additional
consumers, storage optimization and other documented capabilities remain
deferred and unsupported unless justified and validated. The post-MVP backlog is
not a roadmap commitment.

### ADR-035: Establish Deterministic Testing Through Synthetic Plugins

[ADR-035](adr/ADR-035-establish-deterministic-testing-through-synthetic-plugins.md)
requires deterministic offline tests and conformance fixtures, including
previously unknown synthetic executables and recovery/security failure cases.
Controlled authorized live proofs of concept A through F address actual API,
scanner, persistence, isolation and end-to-end behavior. Mock success is not a
compatibility or production-readiness claim.

### ADR-036: Establish External Tool and Dependency Version Management

[ADR-036](adr/ADR-036-establish-external-tool-and-dependency-version-management.md)
requires versioned releases, reviewed pinned tools and dependencies, actual
resolved image/plugin/configuration provenance and compatibility tests. Renovate
remains the routine dependency policy; reuse of the existing uploader requires
its own verified contract and independently governed changes if needed.
Temporary development-only scanner reductions and actual release validation must
be revisited before operational readiness.

### ADR-037: Establish Python Packaging and Runtime Contract

[ADR-037](adr/ADR-037-establish-python-packaging-and-runtime-contract.md) sets CPython 3.11 as the minimum and defines the
initial runtime validation matrix, declarative Setuptools packaging, and a
src layout.  Distribution identity is `noctis-lorica`, with import package
`noctis_lorica` and console command `noctis`.  Static package metadata owns
the installed version; repository release tags must be reconciled before
publishing artifacts.  The core initially has no third-party runtime
dependencies, and package-name availability and actual support require
verification.

### ADR-038: Establish CLI Exit Status and Diagnostic Boundary

[ADR-038](adr/ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md) defines the initial exit vocabulary and a
diagnostic boundary for the CLI. Application-owned failure categories are
translated into process statuses without coupling application policy to
console presentation. Fixed stderr messages suppress untrusted argument
values and exception details; future contextual diagnostics require a
reviewed safe-data contract. Successful execution does not establish
security posture, and actual configuration and execution paths remain
separately governed.

### ADR-039: Establish the Version 1 Plugin Manifest Contract

[ADR-039](adr/ADR-039-establish-version-one-plugin-manifest-contract.md) defines the version-one
installation manifest and separates its schema version, implementation
version, and execution-contract version. Strict bounded JSON validation
returns immutable metadata without reading or executing installed software.
A published schema documents decoded fields; supplemental raw-document
checks reject ambiguity. Actual containment, trust, availability, and
capability conformance remain separate runtime responsibilities.

### ADR-040: Establish Trusted Plugin Filesystem Discovery

[ADR-040](adr/ADR-040-establish-trusted-plugin-filesystem-discovery.md) defines explicit trusted
search roots, nonrecursive installation layout, deterministic ordering,
exclusions, no-follow traversal, protected file modes, and bounded manifest
reads. Discovery returns immutable observations without invoking plugins.
Operator ownership and deployment trust remain preconditions; the registry
owns duplicate-ID rejection and runtime identity remains separate.

### ADR-041: Establish Plugin Registry and Instance Selection

[ADR-041](adr/ADR-041-establish-plugin-registry-and-instance-selection.md) defines a
read-only application registry and immutable deployment snapshot with
separate implementation and configured-instance identities. Registration
revalidates typed metadata and rejects ambiguity or incompatible bindings.
Explicit selection requires a matching kind and declared capabilities,
without fallback or execution authority. Configuration and runtime trust
remain separate responsibilities.

### ADR-042: Establish Read-Only Plugin Inventory CLI

[ADR-042](adr/ADR-042-establish-read-only-plugin-inventory-cli.md) exposes read-only plugin inventory
through explicit operator-authorized installation roots and exclusions.
Human output and a versioned JSON document reflect validated registry metadata
without exposing paths or executing plugins. Empty successful inventories are
distinct from failures, which retain the existing safe diagnostic and exit
status contract. Deployment configuration remains separate.

### ADR-043: Establish Common Executable Plugin Protocol

[ADR-043](adr/ADR-043-establish-common-executable-plugin-protocol.md) defines version-one JSON
request and response envelopes with explicit correlation, bounded transport,
and distinct complete, partial, and failed outcomes. Pure validators and
published schemas establish common data rules without executing plugins.
Credentials remain out of band, and payload conformance, scoped invocation,
and executable identity remain independently governed.

### ADR-044: Establish Forge Discovery and Checkout Contracts

[ADR-044](adr/ADR-044-establish-forge-discovery-and-checkout-contracts.md) specifies explicit forge discovery,
revision resolution and exact-revision checkout payloads. Stable installation
and opaque native IDs distinguish source identity from account access;
coverage and empty/unresolved source states remain explicit. Pure validation
rejects inconsistent scopes, duplicate observations and checkout mismatches.
Authorization, reconciliation, actual Git operations and workspace trust remain
separately governed.

### ADR-045: Establish Scanner and Consumer Capability Contracts

[ADR-045](adr/ADR-045-establish-scanner-and-consumer-capability-contracts.md) defines scanner coverage, execution,
tool and artifact references independently of trusted publication and finding
counts. SARIF consumption identifies immutable generation and analyzer
evidence, scoped destination bindings, confirmed or indeterminate outcomes,
and an optional exact-source requirement. Pure validation does not establish
actual execution, filesystem integrity or remote state.

### ADR-046: Establish Version-One Deployment Configuration Schema

[ADR-046](adr/ADR-046-establish-version-one-deployment-configuration-schema.md) establishes the initial
declarative deployment schema, explicit storage and plugin roots,
configured instance and account identities, credential references,
execution bounds and approved destination policy. Pure decoded validation
enforces local invariants and requires independent validation of nonempty
integration settings. Loading, precedence resolution, project overrides,
actual authorization and credential resolution remain separate.

### ADR-047: Establish Scoped Credential Provider and Child Environment

[ADR-047](adr/ADR-047-establish-scoped-credential-provider-and-child-environment.md) establishes an application-owned
credential-provider port, exact invocation-scoped grants and a minimal
explicit child environment. Only authorized forge and consumer attempts
receive the single resolved credential; scanner contexts and unrelated
parent variables remain excluded. Actual authorization, concrete provider
integration, process invocation and broader disclosure guards remain separate.

### ADR-048: Establish Bounded Plugin Subprocess Invocation

[ADR-048](adr/ADR-048-establish-bounded-plugin-subprocess-invocation.md) establishes direct Linux
plugin invocation using the validated registry, operation context and
scoped environment. Concurrent bounded pipes, a monotonic process
deadline, group cleanup and response/exit consistency checks invalidate
untrustworthy attempts without returning raw diagnostics. Authorization,
run-scoped executable identity and stronger isolation remain separate.

### ADR-049: Establish Normalized Plugin Diagnostics and Attempt Outcomes

[ADR-049](adr/ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md) refines typed plugin
failure categories and centralizes fixed, actionable diagnostics with
optional independently approved nonsecret context. The attempt helper
distinguishes successful, partial and failed outcomes and keeps sensitive
response evidence outside the diagnostic. It neither authorizes retries
nor decides whether unrelated work may safely continue.

### ADR-050: Establish Run-Scoped Plugin Content Identity

[ADR-050](adr/ADR-050-establish-run-scoped-plugin-content-identity.md) establishes the explicit
run-scoped instance identity snapshot, exact manifest and entrypoint
content digests, canonical protected provenance record and resume
comparison. The runtime requires this snapshot and fails closed on
selected installation drift before invocation. Content consistency
does not establish authenticated origin or race-free execution.

### ADR-051: Establish Bounded Deployment Configuration Loading

[ADR-051](adr/ADR-051-establish-bounded-deployment-configuration-loading.md) establishes explicit read-only bounded UTF-8 JSON file loading, strict
raw-document checks, and deterministic relative core paths anchored to the
resolved file directory. The typed application port preserves the decoded
schema and trusted integration collaborator. It grants no authorization
and does not establish filesystem trust or effective configuration.

### ADR-052: Establish Project Settings and Bootstrap Mapping Contracts

[ADR-052](adr/ADR-052-establish-project-settings-and-bootstrap-mapping-contracts.md) establishes versioned UUID-keyed project overrides and forge-installation/native-ID
bootstrap preferred-name mappings. Independent deployment and registry identity
checks protect application-owned bindings, and empty overrides inherit central
settings. Actual precedence, name allocation, reconciliation and registry
mutation remain separate.

### ADR-053: Establish Layered Configuration Resolution

[ADR-053](adr/ADR-053-establish-layered-configuration-resolution.md) establishes pure numeric precedence across deployment, instance, project,
environment and runtime layers, with explicit absence semantics. Disable and
eligibility denials remain monotonic, and consumer lists narrow without union.
The resolver preserves identity, central integration settings and credential
references; actual authorization and safe serialization remain separate.

### ADR-054: Establish Protected Configuration Snapshots and Redacted Inspection

[ADR-054](adr/ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md) separates redacted effective configuration inspection from complete
protected canonical run input records and their SHA-256 digests. It
revalidates trusted settings and retains nonsecret reference metadata
without resolving secrets. The standalone CLI fails closed for nonempty
integration settings until trusted production validators are composed.

### ADR-055: Establish Persistent Root Identity and Local Preflight

[ADR-055](adr/ADR-055-establish-persistent-root-identity-and-local-preflight.md) establishes an independently expected storage UUID and operator-provisioned
root identity marker. The local adapter checks identity before temporary
writes, exercises local write, flush and rename behavior, and fails without
initializing durable state or falling back. Shared filesystem visibility,
coordination and recovery remain independently verified deployment obligations.

### ADR-056: Establish Atomic Mutable Filesystem Record Publication

[ADR-056](adr/ADR-056-establish-atomic-mutable-filesystem-record-publication.md) establishes bounded, descriptor-relative mutable record replacement with
independent storage identity rechecks, exclusive same-directory staging,
file and directory flush, and distinct indeterminate publication failures.
It requires external writer coordination and prohibits silent initialization,
immutable evidence replacement and sweeping unrelated staging.

### ADR-057: Establish Explicit Environment Credential Bindings

[ADR-057](adr/ADR-057-establish-explicit-environment-credential-bindings.md) defines explicit deployment-local reference-to-environment-variable bindings
and an environment provider bound to one exact authorized grant. It reads
only the selected current value without caching or enumerating the environment,
and preserves the minimal child environment contract. Live injection and
remote authorization remain independently verified deployment obligations.

### ADR-058: Establish Bounded Credential Disclosure Guards

[ADR-058](adr/ADR-058-establish-bounded-credential-disclosure-guards.md) adds bounded decoded-data disclosure rejection for known credential
values and conventional HTTP credential metadata. Request and response
boundaries and protected snapshots fail closed; optional diagnostic
context is suppressed on rejection. Fixed diagnostics remain, and no
universal secret detection or additional credential retrieval is implied.

### ADR-059: Establish Phase-Aware Local Preflight

[ADR-059](adr/ADR-059-establish-phase-aware-local-preflight.md) composes existing configuration, storage identity and inert plugin
checks for discovery, scan and consumption. Selected enabled instances
must meet phase capabilities and explicit executable prerequisites.
Local check records exclude raw values and do not establish registry,
connectivity, credential or operational readiness.

### ADR-060: Establish Version-One Project Registry Domain Records

[ADR-060](adr/ADR-060-establish-version-one-project-registry-domain-records.md) defines frozen version-one project records, scoped source and consumer
identities, separate observed metadata and current/retired reservations.
Pure validation rejects malformed records and duplicate complete-snapshot
identities, including tombstones.  Durable continuity, storage, coordinated
mutation and remote authority remain separate requirements.

### ADR-061: Establish Read-Only JSON Project Registry

[ADR-061](adr/ADR-061-establish-read-only-json-project-registry.md) establishes a read-only JSON registry port with independent expected
registry identity and bounded complete observed-inventory validation.
It distinguishes explicit uninitialized state from missing existing
storage and rejects conflicting reservations or unsafe files.  Local
validation does not establish historical membership completeness or
distributed snapshot isolation; coordinated mutation remains separate.

### ADR-062: Establish Explicit Preferred-Name Resolution

[ADR-062](adr/ADR-062-establish-explicit-preferred-name-resolution.md) defines pure preferred-name resolution with separate bootstrap and
UUID-specific request semantics.  Existing allocations are retained;
bootstrap drift is advisory and explicit conflicts fail without suffixing.
Historical reservations remain protected, while allocation, destination
occupancy and authorized reconciliation remain separate.

### ADR-063: Establish Deterministic Project Name Candidates

[ADR-063](adr/ADR-063-establish-deterministic-project-name-candidates.md) establishes a bounded ASCII basename slug and first-free numeric suffix
policy.  It compares occupied names conservatively without rewriting
reservations, and explicit requests retain their spelling or fail.
Destination validation, stable coordinated allocation and persistent
assignment remain separate.

### ADR-064: Establish Read-Only Project Inspection Commands

[ADR-064](adr/ADR-064-establish-read-only-project-inspection-commands.md) exposes read-only list and show commands with independently expected
storage and registry identities.  Full-inventory validation precedes
filtering, ambiguous lookup fails, and guarded output exposes current
and historical associations.  Availability remains unknown until
durable observations exist; no write probe or remote call is performed.

### ADR-065: Establish UUID-Keyed Project Path and Configuration Inspection

[ADR-065](adr/ADR-065-establish-uuid-keyed-project-path-and-configuration-inspection.md) adds configured-root project path and effective settings inspection.
Selection accepts UUID, current name or exact source path and rejects
ambiguity.  UUID-keyed paths report observed presence without creation;
effective settings use the existing strict decoder and redacted
projection.  No write preflight or remote operation is performed.

### ADR-066: Establish Descriptor-Owned Filesystem Coordination

[ADR-066](adr/ADR-066-establish-descriptor-owned-filesystem-coordination.md) introduces exclusive descriptor-owned filesystem locks for registry,
run allocation and destination streams. Persistent lock files are never
deleted to break contention; local process-death recovery is verified.
Shared-storage locking, workflow scope/order, and recovery of protected
operations remain separate verification and integration requirements.

### ADR-067: Establish Coordinated Single-Record Registry Mutation

[ADR-067](adr/ADR-067-establish-coordinated-single-record-registry-mutation.md) composes the registry reader, exclusive coordination and atomic
single-record publication.  Duplicate current source bindings preserve
their owner; stale or protected-field changes and reservation conflicts
fail.  Readback and actual observed byte limits are checked under the lock.
Explicit initialization, audited transitions, multi-file onboarding and
shared-storage validation remain separate.

### ADR-068: Establish Audited Project Lifecycle Transitions

[ADR-068](adr/ADR-068-establish-audited-project-lifecycle-transitions.md) establishes explicit, currently authorized archive, restore and
logical-delete transitions under the registry lock.  A version-two
record publishes state and contiguous audit history atomically while
retaining version-one compatibility and all identity reservations.
Deleted projects remain tombstones; CLI policy composition, audit
display, operational eligibility and shared-storage validation remain separate.

### ADR-069: Establish Historical Reservation Queries

[ADR-069](adr/ADR-069-establish-historical-reservation-queries.md) exposes exact scoped source and consumer reservations and all
ASCII-case-equivalent allocated-name matches, including retired values
and tombstones.  Registration uses the complete occupied-name inventory.
Reservations remain independent of report evidence; a synthetic expiry
fixture verifies that separation without claiming operational retention.

### ADR-070: Establish Local Project Lifecycle Administration

[ADR-070](adr/ADR-070-establish-local-project-lifecycle-administration.md) composes audited project lifecycle transitions with a narrow local POSIX
ownership policy, coordinated target selection and UUID-bound deletion
confirmation.  Existing list and show projections expose guarded audit
history.  Logical deletion preserves tombstones and reservations; local
identity is not individual human authentication or shared-storage proof.

### ADR-071: Establish Typed Forge Configuration and Scoped Selection

[ADR-071](adr/ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
reuses the version-one deployment validator to project typed forge and
account declarations into an independent snapshot. Exact deployment,
instance, installation, account and namespace matching returns only the
configured reference; disabled or inconsistent scopes fail. Integration
endpoint schemas, authorization, credential resolution and live discovery
remain independently governed.

### ADR-072: Establish Explicit Repository Source Authorization Policy

[ADR-072](adr/ADR-072-establish-explicit-repository-source-authorization-policy.md)
defines exact account and namespace scope matching, case-sensitive whole-path
star and question-mark globs, exclusion precedence and effective eligibility
flags. Invalid or unsupported patterns and unknown observation flags fail
closed. The pure decision is one source-policy condition; lifecycle,
retention, destination authority and current remote evidence remain separate.

### ADR-073: Establish Authorized Source Metadata Reconciliation

[ADR-073](adr/ADR-073-establish-authorized-source-metadata-reconciliation.md)
composes current source policy, explicit trusted authorization and coordinated
registry update for existing active source identities. Renames and authorized
transfers preserve the UUID, allocated name, associations and reservations.
URLs and branches remain transient; unmatched and historical identities do
not trigger implicit registration or rebinding. Live integration and
shared-storage guarantees remain separate.

### ADR-074: Establish Current Project Work Eligibility Guard

[ADR-074](adr/ADR-074-establish-current-project-work-eligibility-guard.md)
checks the current coordinated registry record, effective source/destination
policy and independent exact-attempt authority before consequential work.
Optional exclusions remain distinct from denied required work. Execution
occurs only after normal lock release; the guard does not fence in-flight
operations, alter prior history or replace independent authorization.

### ADR-075: Establish Explicit Audited Source Binding Migration

[ADR-075](adr/ADR-075-establish-explicit-audited-source-binding-migration.md)
requires an exact administrative migration request, current target policy
and independent authorization before atomic rebinding. Version-three records
retain old bindings and contiguous audit events; legacy records remain
readable. UUIDs, names, consumer bindings and lifecycle history survive.
No automatic migration, remote mutation or shared-storage guarantee follows.

### ADR-076: Establish Read-Only GitHub REST Transport

[ADR-076](adr/ADR-076-establish-read-only-github-rest-transport.md)
defines an adapter-local, scoped, read-only REST client with explicit
endpoints, authenticated login/native user ID and verified TLS. Bounded
same-origin pagination and fixed failure codes prevent silent coverage
loss and credential forwarding. Actual normalization, executable
composition and live integration remain separate.

### ADR-077: Establish Normalized GitHub Discovery and Revision Observations

[ADR-077](adr/ADR-077-establish-normalized-github-discovery-and-revision.md)
composes the GitHub REST client into a reference executable that emits
bounded normalized discovery and exact default-branch observations.
Explicit namespace and identity checks, partial coverage and confirmed
empty versus unresolved source states preserve evidence boundaries.
Core policy enforcement, checkout and live compatibility remain separate.

### ADR-078: Establish Read-Only Gitea REST Transport

[ADR-078](adr/ADR-078-establish-read-only-gitea-rest-transport.md)
extracts shared adapter-local HTTPS safeguards and adds Gitea-specific
token authentication, configurable endpoints and bounded page/limit
pagination. Consistent count evidence or a terminal empty page is
required; incomplete attempts fail closed. Normalization and live
compatibility remain separate.

### ADR-079: Establish Normalized Gitea Discovery and Revision Observations

[ADR-079](adr/ADR-079-establish-normalized-gitea-discovery-and-revision.md)
composes the Gitea REST transport into a normalized discovery and revision
executable. Exact namespace, identity, explicit visibility and empty metadata
checks preserve the common wire shape; declared object format governs
revision validation. Partial evidence remains explicit, and checkout,
core dispatch and authorized live compatibility remain separate.

### ADR-080: Establish Scoped Multi-Forge Discovery Dispatch

[ADR-080](adr/ADR-080-establish-scoped-multi-forge-discovery-dispatch.md)
uses runtime capability selection and exact per-attempt credential grants
to invoke independent configured account/namespace scopes. Localized
failures retain their scope; unsafe shared execution failures stop
dispatch. Results remain in memory pending current repository policy,
consolidation and durable coverage integration.

### ADR-081: Enforce Discovery Restrictions Before Inventory Admission

[ADR-081](adr/ADR-081-enforce-discovery-restrictions-before-inventory-admission.md)
skips provably excluded namespaces before invocation and filters every
normalized observation through current source policy and independent retention
authority. Fixed aggregate denial counts omit rejected source metadata.
Expected exclusions do not hide incomplete required work; durable inventory
and subsequent operational authority remain separate.

### ADR-082: Consolidate Admitted Discovery by Stable Source Identity

[ADR-082](adr/ADR-082-consolidate-admitted-discovery-by-stable-source-identity.md)
groups independently admitted rows by installation/native ID and preserves
their exact access references. Conflicting normalized evidence withholds
the affected identity rather than choosing arbitrary metadata. Independent
consistent sources remain available; current authority and incomplete
coverage remain explicit.

### ADR-083: Select Current Authorized Checkout Access Deterministically

[ADR-083](adr/ADR-083-select-current-authorized-checkout-access-deterministically.md)
selects only admitted access references using current configured account
order or a strict explicit override. Current source policy and independent
checkout authority must permit the candidate; uncertain authority stops
selection. The selected reference is not a credential or grant, and actual
invocation requires fresh lifecycle and authorization checks.

### ADR-084: Negotiate Page Evidence and Aggregate Discovery Coverage

[ADR-084](adr/ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
defines a negotiated forge discovery payload extension for bounded
repository-list page evidence without changing legacy request shapes.
Account and namespace summaries distinguish failed, missing, partial,
excluded and complete empty results. Unknown page evidence stays unknown;
durable inventory and final run outcomes remain separate.

### ADR-085: Establish Exact Isolated Git Checkout

[ADR-085](adr/ADR-085-establish-exact-isolated-git-checkout.md)
composes current registry eligibility, exact authorized invocation and
shared Git retrieval. Fetch the immutable requested commit into a private
temporary workspace, independently verify detached HEAD and remove Git
metadata before exposing source. Live compatibility and scanner isolation
remain separate.

### ADR-086: Establish DefectDojo Consumer Instance Configuration

[ADR-086](adr/ADR-086-establish-defectdojo-consumer-instance-configuration.md) defines the
adapter-local nonsecret settings schema for an explicitly configured DefectDojo
destination. It retains the existing consumer instance identity and credential
reference, requires HTTPS and literal relative endpoints, and defaults to
unverified observations without automatic closure. Actual authorization, API
compatibility and remote behavior remain separate.

### ADR-087: Establish Scoped DefectDojo HTTP Transport

[ADR-087](adr/ADR-087-establish-scoped-defectdojo-http-transport.md) establishes a separate adapter-local HTTPS transport
with exact authorized method/path scopes, bounded JSON and conservative
pagination. HTTP rejection, ambiguous mutation and accepted submission
remain distinct from verified remote completion. Actual DefectDojo behavior
and multipart import remain separate.

### ADR-088: Establish Phase-Local Registry and Connectivity Preflight

[ADR-088](adr/ADR-088-establish-phase-local-registry-and-connectivity-preflight.md) extends local checks with independent expected registry integrity and a trusted central scanner YAML path. Explicit opt-in selects only applicable forge accounts or allowed consumers. A separate exact read-only probe authorization and credential scope prevents fabricated processing identities; guarded GET evidence does not establish operational readiness or installed compatibility.

### ADR-089: Establish Preflight CLI and Independent Operator Authority

[ADR-089](adr/ADR-089-establish-preflight-cli-and-independent-operator-authority.md) adds an explicit preflight CLI and version-one safe text/JSON report. A separately selected protected operator policy maps trusted reference schemas and exact read-only probe targets to reserved credential environment names. Connectivity is opt-in and local checks do not resolve credentials. External deadline/egress enforcement and empirical integration compatibility remain independent.

### ADR-090: Establish Version-One Scan Generation Manifest

[ADR-090](adr/ADR-090-establish-version-one-scan-generation-manifest.md) establishes a separate immutable manifest for each scan attempt with canonical run/project/generation UUIDs, exact source and scanner provenance, explicit coverage and unknown intelligence, and a complete declared original-tree inventory. Canonical bytes and SHA-256 identify the declaration; neither UUID nor time establishes destination ordering. Actual inventory verification, coordinated allocation and publication remain separate.

### ADR-091: Establish Immutable Durable Run Headers

[ADR-091](adr/ADR-091-establish-immutable-durable-run-headers.md) reserves canonical run UUIDs under coordinated storage and publishes one immutable header preserving original configuration and plugin snapshots, their digests and explicit phase intent. Discovery binds a pending inventory identity without rewriting the header; other runs require an explicit inventory digest. Interrupted reservation fails closed, and local checks do not establish distributed durability or current authority.

### ADR-092: Establish Durable Operation Checkpoint Transitions

[ADR-092](adr/ADR-092-establish-durable-operation-checkpoint-transitions.md) binds operation checkpoints to immutable run headers and preserves append-only transition history, exact generation evidence and scoped native IDs. Confirmed success is terminal and abandoned remote attempts are indeterminate until independently reconciled. Coordinated compare-and-swap publication prevents stale local updates; remote authority, ownership and distributed storage qualification remain separate.

### ADR-093: Establish Durable Remote Operation Intent

[ADR-093](adr/ADR-093-establish-durable-remote-operation-intent.md) holds the exact destination-stream lock while persisting original intent, invoking an independently authorized mutation and recording a separately verified outcome. Unverified effects remain indeterminate, including interrupted attempts, and cannot be blindly retried. Production freshness, actual remote reconciliation and shared-storage qualification remain independent.

### ADR-094: Establish Durable Generation and Destination Stream Ordering

[ADR-094](adr/ADR-094-establish-durable-generation-and-destination-stream-ordering.md) reserves scan attempt sequence before execution and persists a cross-run destination stream pointer before mutation. Exact checkpoint history resolves the pointer; uncertain or missing evidence blocks subsequent delivery. Stale and equal confirmed delivery are rejected without a historical override, and shared-storage and installed remote behavior remain unverified.

### ADR-095: Establish MegaLinter Instance Configuration and Central YAML

[ADR-095](adr/ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md) defines a closed reference scanner schema with mutually exclusive tag/digest selection, fixed mount roles, isolated initial network policy and bounded resource defaults. Generic execution limits retain existing precedence, while central YAML remains operator-owned and locally checked. Actual image resolution, runtime enforcement and empirical compatibility remain separate.

### ADR-096: Establish MegaLinter Runtime Image and YAML Identity

[ADR-096](adr/ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md) distinguishes configured image selectors, inspected repository digest and local image ID, and independently confirms pinned resolution before execution. Exact bounded central YAML bytes are hashed and revalidated alongside original policy and pinned identity. OCI version labels are declared metadata; actual scanner execution, publisher trust and isolation remain separate.

### ADR-097: Establish Raw MegaLinter Executable Boundary

[ADR-097](adr/ADR-097-establish-raw-megalinter-executable-boundary.md) adds an executable scanner that verifies pinned local identity and central configuration before fixed isolated container invocation. Raw exit and cleanup evidence remain separate from the report tree and normalized analyzer coverage. The existing wire contract fails closed until empirical classification, and daemon cleanup or isolation cannot be inferred from client exit.

### ADR-098: Establish Descriptor-Relative Verbatim Report Staging

[ADR-098](adr/ADR-098-establish-descriptor-relative-verbatim-report-staging.md) stages all original report paths and regular-file bytes under a fresh explicit staging UUID, using no-follow descriptor-relative copying and observed source metadata comparisons. Unsafe objects or detected changes fail closed and incomplete staging remains quarantined. Actual manifest inventory verification, atomic publication and shared-storage qualification remain separate.

### ADR-099: Establish Bounded Local Scan Worker Admission

[ADR-099](adr/ADR-099-establish-bounded-local-scan-worker-admission.md) constrains local worker waves by deployment, scanner and project-effective limits, allocates private workspaces and reserves outer supervision time for cleanup. Independent localized failures can continue, while uncertain quiescence stops new admission after draining the wave. Actual resource enforcement, durable orchestration and cross-runner scheduling remain separate.

### ADR-100: Establish Pure Processing Continuation Policy

[ADR-100](adr/ADR-100-establish-pure-processing-continuation-policy.md) establishes a pure operational outcome and stop policy for contained failures, exclusions, denials and shared integrity failures. Independent work remains conditional on established dependency independence, current authorization and verified integrity; unknown containment stops deployment admission. The caller retains exact affected identities, validates evidence and aggregates failure history; no orchestration or empirical qualification is introduced.

### ADR-101: Establish Required-Work Operational Aggregation

[ADR-101](adr/ADR-101-establish-required-work-operational-aggregation.md) matches independently established expected work against exact validated outcome histories. Missing required work and unknown coverage fail, while legitimate exclusions and independently verified recovery retain their distinct meanings. Current operational completion preserves historical failure status and remains independent of security findings; durable summaries and executable exit translation are separate.

### ADR-102: Establish Jenkins Deployment Configuration Boundary

[ADR-102](adr/ADR-102-establish-jenkins-deployment-configuration-boundary.md) establishes a separate versioned Jenkins configuration for the operator-selected nightly schedule, phase job names, runner labels and exact credential references. The parent propagates a durable run identity and uses the application-selected storage root with independently expected identities. The disabled example establishes no operational CLI, actual job behavior, credential authority or shared-storage qualification.

### ADR-103: Establish Scoped Jenkins Credential Binding

[ADR-103](adr/ADR-103-establish-scoped-jenkins-credential-binding.md) defines a narrow Jenkins secret-text binding helper for one independently authorized operation routing scope. Exact phase, deployment, instance, account and reference checks precede a single credential binding; duplicate routing metadata fails closed. The trusted body receives only reference-to-variable metadata, while actual Jenkins behavior, isolation and authorization remain independently governed and subject to POC E.

### ADR-104: Establish Explicit First-Use Registry Initialization

[ADR-104](adr/ADR-104-establish-explicit-first-use-registry-initialization.md) establishes explicit, independently authorized empty registry creation under the existing registry lock. The operation rejects any prior-use evidence, uses exclusive directory and marker creation, and verifies the empty registry through the established reader. Interrupted creation requires operator reconciliation rather than automatic retry, repair or deletion. Local behavior does not qualify shared storage or establish historical absence.

### ADR-105: Establish Read-Only Registry and Backup Validation

[ADR-105](adr/ADR-105-establish-read-only-registry-and-backup-validation.md) exposes explicit read-only registry validation against independently supplied identities and expected membership. Backup validation requires exact independent UUID membership, including tombstones; live structural-only validation explicitly leaves membership unverified. Fixed diagnostics and count-only output avoid exposing record contents. Validation does not establish historical equivalence, backup authenticity or restoration authority.

### ADR-106: Establish Empirical MegaLinter Coverage Classification

[ADR-106](adr/ADR-106-establish-empirical-megalinter-coverage-classification.md) defines version-bounded MegaLinter classification from corroborated native log and individual SARIF evidence. Missing, contradictory and unsupported evidence remains conservative while independently complete streams remain candidates. Raw execution and cleanup checks remain intact; artifact preservation, parser qualification and consumption remain separate.

### ADR-107: Establish Empirical DefectDojo Identity and Completion Contract

[ADR-107](adr/ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md) establishes a version-bounded candidate contract from operator-run DefectDojo 3.5.400 experiments. Native context and Test identities persist across tested reimports; observed completion requires explicit and independently correlated evidence. Matching import history after response loss establishes remote activity but not completed deduplication. Production authorization, TLS, broader parser behavior and permissions remain separate.

### ADR-108: Establish Read-Only DefectDojo Occupancy and Binding Lookup

[ADR-108](adr/ADR-108-establish-read-only-defectdojo-occupancy-and-binding-lookup.md) establishes bounded filtered occupancy and native Product and Engagement identity verification. A single unbound match is occupied; missing filtered results do not establish global availability. Existing bindings require exact native identity and parent correlation, and missing or inconsistent bound objects remain ambiguous. No mutation, adoption or allocation is introduced.

### ADR-109: Establish Project-Scoped DefectDojo Product Provisioning

[ADR-109](adr/ADR-109-establish-project-scoped-defectdojo-product-provisioning.md) establishes a shared destination-project lock and permanent first-create intent for native Product provisioning. Current eligibility, reserved name, complete occupancy, separately authorized detail verification and coordinated binding publication are required. Unresolved or missing intent never authorizes another create. The analyzer-specific checkpoint and registry schemas remain unchanged.

### ADR-110: Establish Explicit Native DefectDojo Product Adoption

[ADR-110](adr/ADR-110-establish-explicit-native-defectdojo-product-adoption.md) establishes explicit operator-authorized association by native Product ID. The shared project lock and permanent audit intent preserve existing reservations and block both creation and adoption after interrupted publication. Exact identity and parent observations and independently established relationship approval are required; no remote mutation or name-based adoption occurs.

### ADR-111: Establish Stable Recurring DefectDojo Engagement Provisioning

[ADR-111](adr/ADR-111-establish-stable-recurring-defectdojo-engagement-provisioning.md) establishes stable recurring native Engagement provisioning under the shared destination-project lock. Resolved Product intent, exact parent verification, current authority and complete empty occupancy precede durable context intent and one explicit creation request. Existing context identity survives rename; missing or inconsistent evidence requires reconciliation. Permanent context intent is retained independently of run retention.

### ADR-112: Establish Stable Analyzer Stream Identity and Test Titles

[ADR-112](adr/ADR-112-establish-stable-analyzer-stream-identity-and-test-titles.md) defines an exact analyzer stream key consistent with the existing registry slot and coordination scope. The stable configured scanner instance represents configuration scope; mutable generation provenance is not identity. Deterministic MegaLinter titles remain display candidates, and distinct streams sharing a title fail closed rather than merge or acquire implicit suffixes. Native binding, remote occupancy and parser qualification remain separate.

### ADR-113: Establish Native DefectDojo Test Binding Resolution and Publication

[ADR-113](adr/ADR-113-establish-native-defectdojo-test-binding-resolution-and-publication.md) establishes exact parent and analyzer Test identity resolution under project-then-stream coordination. Initial import uses durable attempt UUID correlation and independent completion assessment before binding publication and checkpoint success. Missing or inconsistent bound identity, conflicting titles and reservations, and interrupted publication remain conservative. No actual import execution or remote reconciliation is introduced.

### ADR-114: Select Scoped Native DefectDojo Multipart Transport

[ADR-114](adr/ADR-114-select-scoped-native-defectdojo-multipart-transport.md) records the source-backed evaluation of the existing v0.1.9 Bash uploader. Native Test selection, credential exposure and completion contract gaps prevent safe reuse of that release for Noctis delivery. Subsequent approved tasks extend the existing scoped HTTP client with bounded multipart support while retaining independent semantic verification. No upstream changes or new runtime dependency are introduced.

### ADR-115: Establish Complete Report Inventory Construction and Verification

[ADR-115](adr/ADR-115-establish-complete-report-inventory-construction-and-verification.md) establishes complete descriptor-relative inventory construction from protected staged bytes and correlated provenance. Independently verify exact canonical manifest bytes, scope, digest and every original file and directory through a fresh read. Missing, extra, unsafe or changed evidence fails closed; preservation remains independent of parser eligibility and origin authentication. Manifest placement and atomic publication remain separate.

### ADR-116: Establish Bounded Individual SARIF Selection

[ADR-116](adr/ADR-116-establish-bounded-individual-sarif-selection.md) selects exact original individual SARIF bytes only for complete independently corroborated streams in verified published generations. Require bounded observed parser candidates, exact size/digest and full inventory verification; aggregate, auxiliary, unsupported and incomplete streams remain excluded. Retain immutable generation and source provenance for later separately authorized transport and confirmation.

### ADR-117: Establish Exclusive Atomic Generation Publication

[ADR-117](adr/ADR-117-establish-exclusive-atomic-generation-publication.md) establishes report-run coordination, independent complete staged verification and exclusive sibling manifest placement before atomic no-replace directory rename. Reopen and independently verify the published tree before returning observed success. Uncertain outcomes require explicit reconciliation; abandoned stages may be quarantined without deletion. Shared-storage durability and checkpoint completion remain separate.

### ADR-118: Establish Read-Only Historical Generation Inspection

[ADR-118](adr/ADR-118-establish-read-only-historical-generation-inspection.md) separates historical candidate listing, declared provenance and independently verified complete inventory. Require independent storage and registry identity, exact project/run/generation UUIDs and operator-established protection and quiescence; archived and deleted projects remain inspectable. Verification requires an independently retained canonical manifest digest and fails closed without mutation. Read-only inspection does not establish publication durability, trusted origin or consumption authority.

### ADR-119: Establish Incomplete Scan Diagnostic Preservation

[ADR-119](adr/ADR-119-establish-incomplete-scan-diagnostic-preservation.md) composes trusted incomplete scan evidence with complete staging, canonical manifest construction and exclusive publication. Distinguish observed absent/empty report roots from rejected or indeterminate preservation; never invent empty SARIF or promote incomplete scan outcomes. Keep independently corroborated partial references, and unknown coverage when no trustworthy response exists. Durable checkpoint integration and actual delivery remain separate.

### ADR-120: Establish Exact Revision Scan Composition

[ADR-120](adr/ADR-120-establish-exact-revision-scan-composition.md) composes exact checkout into a fresh worker-owned source directory with independent current scan eligibility, original pinned runtime and plugin identity and bounded credential-free scanner invocation. Retain exact attempt evidence and workspace without inferring quiescence; ordinary standalone checkout retains its owned cleanup. No unchanged-revision shortcut, implicit fallback or consumer invocation. Durable publication and portfolio checkpoint integration remain separate.

### ADR-121: Establish Version-Two Scan Checkpoint Evidence

[ADR-121](adr/ADR-121-establish-version-two-scan-checkpoint-evidence.md) adds an explicit version-two scan checkpoint with analyzer outcomes subordinate to one original attempt, a prepared manifest digest before publication, and an unresolved local publication barrier. Terminal transitions independently verify exact published evidence or established no effect; partial and failed coverage remains failed required work, with verified individual references when available. Version-one records and generation order remain compatible; no independent analyzer reservation or delivery authority is introduced.

### ADR-122: Establish Single-Generation Managed Scan Composition

[ADR-122](adr/ADR-122-establish-single-generation-managed-scan-composition.md) integrates a single managed scan with durable intent before invocation, exact attempt UUID as staging identity, prepared digest before publication, and independent terminal checkpoint verification. Both successful and incomplete preservation use the same preparation gate outside the report-run lock. Unknown integrity or uncertain effects stop new admission; contained failed work remains failed and all evidence is retained. Portfolio dispatch and consumer delivery remain separate.

### ADR-123: Establish Bounded Managed Scan Portfolio Integration

[ADR-123](adr/ADR-123-establish-bounded-managed-scan-portfolio-integration.md) integrates independently verified required project selection with bounded worker waves, managed scan checkpoints, and exact per-project outcome references. Recheck current authority, shared integrity and independence before later admission; drain existing work while stopping subsequent waves on uncertainty. Aggregate all expected work and a deployment-level integrity obligation without inventing completion or duplicating durable records. Live operational composition and shared-storage qualification remain separate.

### ADR-124: Establish Coordinated Project Name Allocation

[ADR-124](adr/ADR-124-establish-coordinated-project-name-allocation.md) establishes a deployment-wide allocation lock, stable source-key batch ordering and short registry mutation scopes around independent read-only destination observations. Protect current and historical reservations and pending explicit claims; reject ambiguity, explicit conflicts, stale inventory and changed occupancy. Local reservations do not establish remote ownership or availability, and existing assignments remain unchanged. Configuration initialization, explicit reconciliation and empirical shared-storage and destination qualification remain separate.

### ADR-125: Establish Explicit Audited Project Name Reconciliation

[ADR-125](adr/ADR-125-establish-explicit-audited-project-name-reconciliation.md) establishes a separately authorized local alignment to verified existing native destination identities, coordinated with new allocations and shared Product intent. Require complete scope, claims and current native/occupancy evidence, and reject stale, ambiguous or conflicting state without remote mutation. Version-four records retain former names and exact association audit while preserving earlier schemas and histories. Remote rename, unbound reconciliation, live provider and shared-storage qualification remain separate.

### ADR-126: Establish Recoverable Project Registration and Settings Initialization

[ADR-126](adr/ADR-126-establish-recoverable-project-registration-and-settings-initialization.md) establishes version-five pending registration as an atomic UUID/name reservation and separates exclusive minimal editable settings publication from completion. Deny consequential work while pending, preserve existing edits, require independently authorized recovery of distinguishable partial states, and reject missing established settings or unresolved staging. Legacy records remain readable and settings schema stays unchanged. Discovery composition and actual shared-storage qualification remain separate.

### ADR-127: Establish Discovery Registry Reconciliation and Eligible Inventory

[ADR-127](adr/ADR-127-establish-discovery-registry-reconciliation-and-eligible-inventory.md) composes admitted consolidated discovery and original expected-scope coverage with managed registration, authorized metadata reconciliation and current optional project planning eligibility. Stable native identity, operator settings and inactive owners remain protected; missing or conflicting observations are unknown, not deletion. Definite naming conflicts are localized; uncertain shared state propagates, and incomplete evidence remains explicit. Durable run inventory and actual operation authorization remain separate.


### ADR-128: Establish Immutable Run-Specific Discovery Inventory

[ADR-128](adr/ADR-128-establish-immutable-run-specific-discovery-inventory.md) establishes a bounded canonical version-one discovery inventory, correlated to the original run header and discovery attempt. Preserve original expected-scope evidence, independently admitted exact project revisions and credential references, historical availability and explicit incomplete disposition without granting further authority. Publish each attempt exclusively under run-allocation coordination, retain unresolved stages, and require exact digest readback; absence does not establish no effect. Checkpoint binding and final operational integration remain separate.


### ADR-129: Establish Version-Three Discovery Checkpoint Evidence

[ADR-129](adr/ADR-129-establish-version-three-discovery-checkpoint-evidence.md) introduces an explicitly selected version-three discovery phase checkpoint with exact original header, attempt and prepared inventory digest. Terminal transitions verify the actual immutable inventory under run-allocation coordination; complete coverage succeeds, partial/failed coverage remains failed with its exact retained reference. No-effect requires independent authority, quiescence, prior-effect reconciliation and actual absent target/stage; unresolved work cannot retry. Existing version-one and scan version-two behavior remains unchanged; operational composition remains separate.


### ADR-130: Establish Managed Discovery and Independent Scan Planning

[ADR-130](adr/ADR-130-establish-managed-discovery-and-independent-scan-planning.md) composes original pinned dispatch, coordinated registry reconciliation, immutable inventory and version-three checkpoint verification. Exact terminal references and historical outcomes are reverified without rediscovery; incomplete discovery contributes required failure while independently current authorized original candidates remain eligible for separate scan planning. Verify exact planned candidates and independently established scan outcomes before aggregating; unknown integrity or unresolved effects reject continuation. No new persistence, scan invocation, consumer or CLI wiring is introduced.

### ADR-131: Establish Explicit Product Intent Reconciliation

[ADR-131](adr/ADR-131-establish-explicit-product-intent-reconciliation.md) establishes exact-digest recovery of permanent Product create and adoption intent under shared project coordination. Require independent original-operation correlation, former-owner quiescence, current authority and consistent native Type/Product evidence before publishing or verifying the original binding. Preserve the original intent and audit, reject unresolved ambiguity and historical collisions, and never issue another remote mutation. Existing record shapes remain unchanged; Engagement and analyzer checkpoint recovery are separate.

### ADR-132: Establish Explicit Engagement Intent Reconciliation

[ADR-132](adr/ADR-132-establish-explicit-engagement-intent-reconciliation.md) establishes exact-digest recovery of permanent recurring Engagement intent under the shared project lock. Require resolved native Product identity, original submitted context fields, independent causal correlation, quiescence, current authority and consistent scoped GET evidence before publishing or verifying the original context binding. Preserve submitted dates without asserting unobserved remote fields; unresolved ambiguity remains blocked without remote mutation or retry. Existing persistence shapes remain unchanged.

### ADR-133: Establish Read-Only DefectDojo Import Reconciliation Evidence

[ADR-133](adr/ADR-133-establish-read-only-defectdojo-import-reconciliation-evidence.md) establishes bounded read-only native Test, import-history and finding observations against the exact indeterminate consumer checkpoint. A unique matching history record establishes activity only; require independently authenticated retained explicit completion and exact attempt, artifact, native identity and history-baseline correlation before returning a confirmed assessment. Missing, contradictory or incomplete evidence stays uncertain, with no no-effect inference, remote mutation or local publication. Durable binding and checkpoint recovery remain separate.

### ADR-134: Establish Explicit Durable DefectDojo Import Recovery

[ADR-134](adr/ADR-134-establish-explicit-durable-defectdojo-import-recovery.md) composes exact read-only import evidence with native binding publication and the original indeterminate checkpoint under project-then-stream coordination. Require matching retained ordering pointer, independent current authority and quiescence, and conclusive completion or independently established no-effect; preserve the original attempt and publish any missing initial Test binding before checkpoint success. Unresolved evidence stays blocked and the next normal admission resolves the unchanged pointer from terminal history. No remote mutation, implicit retry, schema change or freshness bypass is introduced.

### ADR-135: Establish Empirical DefectDojo Triage Preservation Boundary

[ADR-135](adr/ADR-135-establish-empirical-defectdojo-triage-preservation-boundary.md) The operator-run POC C follow-up on DefectDojo 3.5.400 observed stable finding identity and selected verification, false-positive, mitigation and risk-acceptance disposition across conservative reimports. Retain explicit closure-disabled and no-reactivation fields; never automatically mutate analyst decisions, submit missing/failed reports as empty, or infer remediation from reduced scope. Empty Semgrep isolation does not qualify overlapping positive streams, and a deliberately derived subset is not fresh changed-source evidence. Production permissions, TLS, concurrent writers and other versions remain separate qualifications.

### ADR-136: Establish Conservative DefectDojo Import Policy Mapping

[ADR-136](adr/ADR-136-establish-conservative-defectdojo-import-policy-mapping.md) Map only the qualified DefectDojo 3.5.400 Info policy for a trusted selected original individual SARIF and exact generation/stream. Explicitly disable verification, closure, product-wide closure, implicit context and ticket pushes; require do_not_reactivate for recurring import. Keep the broader lexical severity vocabulary under ADR-086 but reject unqualified severity at the submission policy boundary. No I/O, authorization, binding, completion inference or analyst disposition mutation is introduced.

### ADR-137: Establish Bounded DefectDojo SARIF Multipart Submission

[ADR-137](adr/ADR-137-establish-bounded-defectdojo-sarif-multipart-submission.md) Extend the scoped HTTPS client with a closed individual SARIF multipart interface derived from the exact running checkpoint, original selection and stream. Use observed sync for first import and async_wait for recurring imports, fixed conservative policy, collision-checked bounded framing, and one submission per client. Retain verified TLS, scoped credentials, existing response bounds and no retry; acceptance is not completion. Source revision remains correlated locally rather than adding an unqualified wire field.

### ADR-138: Establish Live Initial Import Completion Verification

[ADR-138](adr/ADR-138-establish-live-initial-import-completion-verification.md) Provide a separate read-only running-attempt verifier for first import, requiring actual retained HTTP 201 sync acceptance with explicit true deduplication completion and independent exact submission/artifact and prior-empty occupancy authentication. Corroborate current native parents, unreserved Test, instance-specific parser Type, unique initial history and scoped findings, then recheck current evidence. Return confirmed only for conclusive evidence; no binding/checkpoint write or retry. Indeterminate recovery retains its separate existing entry point.

### ADR-139: Compose Confirmed Initial DefectDojo Import

[ADR-139](adr/ADR-139-compose-confirmed-initial-defectdojo-import.md) Compose exact selected original individual SARIF, current parent and empty-title verification, durable stream intent/admission, scoped multipart submission, independent initial semantic verification and native binding publication before checkpoint success. Revalidate current authority, artifact and local reservations, retain actual single response, and require the same authorized client configuration. Reject unsupported or missing evidence before mutation and preserve uncertainty after attempted submission. Explicit retry remains subject to existing failed-checkpoint and stream ordering rules; no automatic retry or analyst mutation.

### ADR-140: Compose Confirmed Recurring DefectDojo Reimport

[ADR-140](adr/ADR-140-compose-confirmed-recurring-defectdojo-reimport.md) Compose recurring import through an existing exclusively reserved native Test, using complete pre-submission scoped history, exact durable generation, fixed async_wait policy and actual response authentication. Verify the same native identities and exactly one correlated new reimport history, consistent affected findings and unchanged local binding before checkpoint success. Never create or rebind a Test, mutate analyst disposition, or retry ambiguity. Existing stream ordering refuses stale/equal delivery; completed checkpoints are returned without submission only for an exact matching selection.

### ADR-141: Establish Bounded Run Checkpoint Inventory

[ADR-141](adr/ADR-141-establish-bounded-run-checkpoint-inventory.md) Establish a bounded read-only run-wide observation of exact version-one/two/three checkpoints under run-allocation coordination. Require an independently selected original header digest, whole-run authority, integrity, quiescence and explicit minimum expected keys; reject unsafe or unresolved namespace entries and missing expected records. Return exact observed histories without inferring required coverage, remote effects, current authorization or artifact validity. No persisted index, schema migration or recovery mutation is introduced.

### ADR-142: Establish Original Resume Evidence Verification

[ADR-142](adr/ADR-142-establish-original-resume-evidence-verification.md) Compose exact original header and checkpoint observations, protected discovery inventory verification, scan reservation and complete original report verification, and consumer reference correlation without delivery admission. Preserve pending, unresolved, failed and partial histories; require explicit cross-run original header digests and pinned discovery attempt. Bound retained metadata and recheck exact records and independent protection across separate locks. No current operation authority, recovery, retry or live qualification is established.

### ADR-143: Compose Explicit Original Run Resume and Recovery

[ADR-143](adr/ADR-143-compose-explicit-original-run-resume-and-recovery.md) Compose original run evidence verification with exact current plugin and material configuration comparison, current project lifecycle and authorization, and explicit single-attempt abandonment or reconciliation. Preserve original inputs and terminal work; resolve current consumer credentials by the original reference only for authorized remote reconciliation through the existing semantic recovery port. Reject stale or ambiguous selections without retry or remote mutation. No persisted schema, CLI, live qualification or generic remote completion bypass is introduced.

### ADR-144: Select Exact Checkpoint-Based Retry Work

[ADR-144](adr/ADR-144-select-exact-checkpoint-based-retry-work.md) Define a bounded pure retry planner over independently expected units, exact verified checkpoints and current eligibility, independence and freshness observations. Retain every unit and block missing or unresolved work; exclude confirmed success and expected optional skips. Require exact confirmed original source and individual artifact references for consumer selection without admission, mutation or execution. Later composition must independently recheck authority and exact durable state.

### ADR-145: Compose Explicit Shared Consumer Parent Readiness

[ADR-145](adr/ADR-145-compose-explicit-shared-consumer-parent-readiness.md) Compose shared native Product and Engagement readiness through existing permanent intent and provisioning boundaries. Require separate explicit new-scope selection and independent no-prior-intent proof, preserve current eligibility and exact native ownership, and retain verified partial Product outcomes. Missing or unresolved intent blocks creation, with no automatic retry, adoption, recovery or analyzer execution. The result is an observation, not an authorization grant.

### ADR-146: Compose Independent Named Consumer Delivery

[ADR-146](adr/ADR-146-compose-independent-named-consumer-delivery.md) Compose one explicit named consumer phase over independently verified expected streams and exact durable checkpoint/source evidence. Reverify original successful managed scan, reservation, plugin fingerprint and individual report bytes, prepare shared parents only for eligible work, and select existing initial or recurring native import by independently resolved binding. Continue only independently contained work; retain all incomplete outcomes without repeating confirmed work or scanning. No implicit checkpoint/order initialization or provider qualification expansion.

### ADR-147: Establish Protected Named-Consumer Operational Plan

[ADR-147](adr/ADR-147-establish-protected-named-consumer-operational-plan.md) Require a separate protected bounded versioned operator plan for one independently pinned consumer run and selected destination, original artifacts, current source and native association scope. Validate exact original/current instance identity, nonsecret credential binding, complete declared expected work and individually scoped evidence references, including explicit initialization proof selections. Independent evidence verification is required and no input or digest alone is a mutation grant. Actual runtime authority, protection and completion remain separately established.

### ADR-148: Establish Independent Consumer Evidence and Current Authority

[ADR-148](adr/ADR-148-establish-independent-consumer-evidence-and-current-authority.md) Bind the exact plan to a separately pinned protected control-plane authority and individually scoped issuer evidence records with bounded validity and revocation by withdrawal or replacement. Corroborate current installed consumer content, local registry/native scope, original checkpoints and artifacts, and explicit initialization absence without mutating state. Distinguish externally authenticated administrative assertions from measured local facts; actual fencing, current operation admission and future remote completion remain independently governed.

### ADR-149: Bind Native Consumer Credentials and Actual Submission Receipts

[ADR-149](adr/ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md) Extend the internal credential context only for project-scoped shared consumer provisioning, without inventing generation or analyzer identity or extending the plugin protocol. Bind one-use native clients to exact current plan, evidence, method/path, fields, durable intent and reference; defer credential lookup until the actual invocation matches and recheck authority before wire use. Authenticate actual multipart receipt identity against the original request, artifact, checkpoint and prior native baseline while preserving separate semantic completion and external supervision.

### ADR-150: Compose Independently Authorized Named-Consumer Runtime

[ADR-150](adr/ADR-150-compose-independently-authorized-named-consumer-runtime.md) Compose one explicitly selected original named-consumer runtime from actual protected plan and current issuer evidence, current registry/source eligibility, original artifact and checkpoint observations, and exact scoped native transport. Restrict dynamic native reads to independently selected bindings or actual scoped acceptance candidates with reservation checks; preserve native semantic completion, explicit initialization, durable retry rules, and conservative independent continuation. No ambient grant, source network, implicit recovery or live qualification.

### ADR-151: Expose Independent Named-Consumer CLI

[ADR-151](adr/ADR-151-expose-independent-named-consumer-cli.md) Expose the actual independent named-consumer runtime with required original run/consumer, independently pinned plan and authority, explicit configuration and issuer directory. Require any optional project UUID to match the independently selected complete single-project plan, and apply only known local schema validation and governed configuration overrides. Emit guarded ordered checkpoint references and fixed operational outcomes under ADR-038; no implicit phase, raw receipt, alternate consumer or recovery.

### ADR-152: Establish Independent Discovery and Scan Operational Authority

[ADR-152](adr/ADR-152-establish-independent-discovery-and-scan-operational-authority.md) Establish independently pinned protected phase selections and separately issued current observations for complete discovery scopes or exact original scan inventory, current configuration and installation, explicit new-state audits and external supervisor controls. Corroborate observable local state without execution or mutation, and issue one-use exact forge grants only for actual durable discovery/checkout intent. Runtime composition and actual daemon/occupancy supervision remain distinct; consumer/preflight authority is never reused.

### ADR-153: Compose Independently Authorized Managed Discovery Runtime

[ADR-153](adr/ADR-153-compose-independently-authorized-managed-discovery-runtime.md) Compose actual independently selected discovery through scoped forge grants, complete protected destination occupancy and bootstrap claims, coordinated registration and immutable managed inventory publication. Distinguish new and exact pending runs, fresh and explicitly recovered initialization, and original admitted observations from current project eligibility. Recheck exact prepared evidence and current retention before publication, preserve partial or uncertain effects, and grant no checkout, scan, consumer or automatic recovery. External issuer and supervisor qualification remains separate.

### ADR-154: Compose Independently Authorized Original-Inventory Scan Runtime

[ADR-154](adr/ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md) Compose independently selected original-inventory scanning through read-only discovery planning, verified historical completion, explicitly authorized initialization and exact scoped checkout and scanner execution. Require current attempt-specific supervisor observations, verify terminal generations and checkpoint evidence, and preserve incomplete discovery and scan obligations in the aggregate. Restrict retries to independently audited known-no-effect work; no discovery execution, consumer delivery or automatic recovery.

### ADR-155: Expose Independent Discovery and Scan CLI

[ADR-155](adr/ADR-155-expose-independent-discovery-and-scan-cli.md) Expose the existing independently authorized discovery and scan runtimes through explicit original run, configuration, authority and evidence selections. Require an independently preselected UUID for new discovery, original header for scan and a separately protected supervision directory. Resolve current deployment and actual UUID settings, emit guarded exact result references and preserve incomplete combined outcomes with nonzero status. No implicit authorization, phase execution, recovery, or live qualification.

### ADR-156: Establish Structured Historical Run Summaries

[ADR-156](adr/ADR-156-establish-structured-historical-run-summaries.md) Build a bounded versioned historical summary from independently verified original inventory, generations and checkpoint histories. Keep independently selected required work, exclusions, missing or unexpected records, current outcomes and retained attempts distinct; use the existing operational aggregation and disclosure boundaries. Report only recorded coverage and binding evidence, retaining null for unavailable run-attributed registration/provisioning facts. No execution, recovery grant or security posture assessment.

### ADR-157: Expose Read-Only Run Summary Inspection CLI

[ADR-157](adr/ADR-157-expose-read-only-run-summary-inspection-cli.md) Expose read-only historical summary inspection over independently selected original scope, protected expected-work and inventory evidence, and explicit operator protection. Verify all evidence before presentation-only project/analyzer filtering, retain historical failure and observed recovery separately, and emit guarded text or JSON with fixed review guidance. Distinguish completed inspection from historical operational success; no execution, credential lookup, remote access or recovery authority.

### ADR-158: Compose Independently Authorized Complete Application Run

[ADR-158](adr/ADR-158-compose-independently-authorized-complete-application-run.md) Compose one independently selected new run through the existing discovery, original-inventory scan and named-consumer runtimes in actual dependency order. Require fresh independent downstream selections, verified original evidence, and explicit handoff containment; offer only successful same-run individual artifacts, preserving failures and stopping on uncertainty. Return fixed phase outcomes and a verified historical summary without implicit retry, Jenkins, or a new persistent aggregate schema.

### ADR-159: Expose Complete Run CLI and Explicit Phase Resume

[ADR-159](adr/ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md) Expose complete new-run orchestration and explicit single-phase original resume through the existing independently authorized runtime ports. Read current protected independently issued handoff, read, protection and coverage observations, pin exact downstream selections, and emit guarded complete-run results. Preserve confirmed work, reject arbitrary ranges and force, and leave effect reconciliation to its explicit application boundary. No Jenkins, controller execution, automatic waiting, or new durable schema.

### ADR-160: Partition Required Offline CI Suite with Measured Module Weights

[ADR-160](adr/ADR-160-partition-required-offline-ci-suite-with-measured-module-weights.md) Preserve the complete canonical standard-library offline suite and use measured module weights to partition all cases exactly once across three isolated CI jobs per Python version. Keep fixtures and assertions intact, emit monotonic timing and complete identity digests, and compare actual parallel critical path against the serial baseline. No production behavior, timeout, or gate-policy changes; additional runner overhead and total serial work remain explicit.

### ADR-161: Establish Immutable Derived Run Provenance and Publication

[ADR-161](adr/ADR-161-establish-immutable-derived-run-provenance-and-publication.md) Extend ADR-091 with a closed version-two immutable run header containing exact independently selected replay or rescan intent, original evidence pins and current selection digests. Verify protected original inventory and generation, exact current configuration/installation and project eligibility before exclusive publication. Preserve version-one behavior and prevent ordinary phase execution from treating derived provenance as authority. Separate replay and rescan execution remain downstream.

The historical handoff used provisional decision numbers 001–035. ADR-000 and
ADR-001 were already present; its decision N maps to repository ADR N+1. Each
new ADR links to the handoff and the formal related decisions. The handoff
remains historical evidence, not an independent authority that supersedes
accepted ADRs. Implementation and integration validation remain separate from
architectural acceptance.

See the [complete ADR inventory](adr/README.md).

### ADR-162: Compose Explicit Authorized Immutable Replay

[ADR-162](adr/ADR-162-compose-explicit-authorized-immutable-replay.md) composes the prepared version-two replay with the existing protected consumer plan and native runtime. A noncircular selection projection pins exact current mapping, artifact and initialization intent; independent issuer evidence remains mandatory. Require a new per-run checkpoint, exact original inventory and current project/installation, and unchanged stream freshness. No source access, retry, historical override or live qualification is introduced.

### ADR-163: Compose Independently Authorized Cross-Run Rescan

[ADR-163](adr/ADR-163-compose-independently-authorized-cross-run-rescan.md) The explicit rescan application boundary admits one prepared scan-only version-two run and pins the complete substantive scan selection without a recursive header digest. Reverify exact original protected inventory and scan evidence, current project settings and installation, and independent supervisor protection. Reuse the existing exact-revision checkout, scan admission, reservation and publication; aggregate only the new required scan and its integrity obligation. No implicit retry, discovery, consumption, or new CLI command is introduced.

### ADR-164: Expose Explicit Prepared Rescan CLI

[ADR-164](adr/ADR-164-expose-explicit-prepared-rescan-cli.md) Expose a separate top-level rescan command using the existing independent phase CLI selectors and the prepared ADR-163 runtime. Keep resume and ordinary scan restricted to original work; select the actual current configuration loader directory and independent supervision. Validate new required scan and portfolio integrity outcomes separately from historical references, using the existing safe diagnostic and exit contract. No automatic preparation, retry, discovery or consumption.

### ADR-165: Establish Scheduler-Neutral Per-Operation Credential Delivery

[ADR-165](adr/ADR-165-establish-scheduler-neutral-per-operation-credential-delivery.md) preserves the standalone environment-backed provider and selects explicit scheduler-neutral, one-use external credential delivery for individually authorized logical operations. Bind the full actual request and grant to independent current authority, exact routing, authenticated invocation and bounded private exchange; keep Jenkins secret-text binding confined to one attempt and exclude credential-delivery capabilities from scanners. Refine ADR-103 for native provision scope without changing the existing application grant or plugin contract. Concrete transport, independent service admission, runtime/CLI composition, Jenkins bridge feasibility and POC E remain separately authorized work.

### ADR-166: Establish Independent Jenkins Authority and Supervision Handoff

[ADR-166](adr/ADR-166-establish-independent-jenkins-authority-and-supervision-handoff.md) separates Jenkins dispatch from independently authenticated controller, issuer, supervisor and credential-delivery roles. Bind the original run and each protected phase selection to actual verified durable evidence, independent current protection, complete coverage and the configured job; retain ADR-158 continuation and aggregation rules across child jobs. Preserve standalone protected-file observations and select a separately reviewed bounded authenticated observer mechanism for dynamic claims when required. Concrete control-plane implementation, actual supervision, shared coordination and authorized deployment qualification remain prerequisites; no new application schema or live compatibility is established.

### ADR-167: Validate Protected Jenkins Configuration and Original Phase Inputs

[ADR-167](adr/ADR-167-validate-protected-jenkins-configuration-and-original-phase-inputs.md) implements external trusted configuration loading and closed original-phase input validation using existing bounded protected JSON, identity and path checks. It rejects disabled, ambiguous and placeholder settings, preserves exact independent selectors, and produces configured placement and a nonsecret immutable argument vector without executing or authorizing a phase. Actual Jenkins schedule and runner qualification, independent handoff, credential delivery, storage and supervision remain separate prerequisites.

### ADR-168: Establish One-Use External Credential Provider Boundary

[ADR-168](adr/ADR-168-establish-one-use-external-credential-provider-boundary.md) establishes the immutable typed attempt binding and scheduler-neutral one-use credential provider for ADR-165. Exact grant, invocation, actual request, route and session correlation plus current guards and local replay latches deny changed or repeated delivery; a bounded trusted client supplies the private value without environment fallback. Concrete authenticated transport, service-side admission, runtime composition and live qualification remain separate.

### ADR-169: Bound Operator-Assisted MVP and Defer Advanced Orchestration

[ADR-169](adr/ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md) narrows initial delivery to a single protected operator-assisted deployment and minimal Jenkins integration, with existing independent authority, credential isolation, exact evidence and recovery invariants intact. Actual application viability and Jenkins integration have separate empirical acceptance gates; autonomous control-plane and credential delivery infrastructure, distributed execution, automated retention, multi-tenant qualification and release automation are deferred. Keep deferred work open, reapprove materially revised tasks, and prioritize the smallest real protection/observation gap before adding infrastructure. Subsequent handoffs must preserve the MVP boundary and explicit next action.

### ADR-170: Install Reference Native Consumer Identity

[ADR-170](adr/ADR-170-install-reference-native-consumer-identity.md) supplies the missing reference DefectDojo manifest and native consumer entry point, delegating to the existing authorized named-consumer CLI. Clarify ADR-009 for the already composed native reference transport without introducing a generic in-process plugin mechanism or duplicate ingestion implementation. Preserve exact installed identity and authority checks; protect the whole reviewed wheel environment and retain its separate provenance. Installed-wheel regression checks the complete reference set; actual provider and supervision qualification remain separate.

### ADR-171: Establish Offline Scanner Execution and Prepared Intelligence

[ADR-171](adr/ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md) refines the initial MegaLinter policy following POC E: explicit non-root numeric execution identity and private container-local HOME/cache preserve private mount access without capabilities or network. Separate trusted operator-managed acquisition and prepared intelligence snapshots from credential-free offline analysis; admit only independently pinned, compatible, fresh inputs and never reuse scanner-writable state. Bind exact selection and observed intelligence evidence to original and derived scan provenance, retain historical semantics and conservative incomplete coverage, and verify any required versioned contract extensions before deployment. Implementation, Trivy qualification and actual managed supervision remain separately authorized; Grype expansion and automated distribution are deferred.

### ADR-172: Bind Prepared Intelligence References to Independent Scan Intent

[ADR-172](adr/ADR-172-bind-prepared-intelligence-references-to-independent-scan-intent.md) establishes a closed compact operator-owned intelligence profile and version-two scan authority with independently pinned digest-named retained metadata. The existing original header and complete derived selection retain exact reference intent without inlining up to 4 MiB records into the bounded plugin request. Independently corroborate metadata, compatibility, freshness, required analyzer membership and image identity; keep historical configuration validation pure. The corrected managed path remains disabled until supervised execution and durable publication are integrated.

### ADR-173: Establish Independent Offline Scanner Executable Handoff

[ADR-173](adr/ADR-173-establish-independent-offline-scanner-executable-handoff.md) carries independently selected authority and protected local observation references across the existing scanner executable boundary. Exact current v2 observations bind the raw request, actual attempt, selected intelligence and created container/mount identity before launch and after independently established former-writer quiescence. Reuse fixed offline staging and execution with bounded validity and transient raw v2 evidence; do not generate authority or infer coverage from removal. Managed activation and durable verification remain #468, and live qualification remains #459.

### ADR-174: Activate Managed Prepared Intelligence and Verify Original Provenance

[ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) composes independently selected prepared intelligence with the actual managed scan handoff, protected raw observation corroboration, native report classification and manifest v2 selected digest pins. The trusted composition compares exact original intent at preparation and terminal checkpoint verification; historical reads compare immutable pins without current intelligence. Retain original report bytes and selected metadata including failures, and reject unverified structured coverage. Actual native and independent supervisor qualification remains #459.

### ADR-175: Select Bounded Local Independent Supervision

[ADR-175](adr/ADR-175-select-bounded-local-independent-supervision.md) selects a single operator-started local supervision session with an unprivileged executor, independently controlled protected records, typed restricted scanner operation mediation and bounded peer-authenticated dynamic observation rendezvous. Actual host diagnostics show no configured Docker authorization plugin or available rootless launcher; unrestricted daemon access is incompatible with independent authority protection. Preserve exact existing evidence, independent enforcement and historical file-mode semantics, with initial privileged integration tests isolated from the desktop and production services. Implementation and empirical qualification require separately approved bounded tasks and explicit environmental authorization; generalized remote supervision remains deferred.

### ADR-176: Define Bounded Local Supervision Wire Contract

[ADR-176](adr/ADR-176-define-bounded-local-supervision-wire-contract.md) defines an independently pinned root-controlled local session, Linux peer authentication, bounded one-request framing and exact typed operations. A correlated successful observation acknowledgement selects a separately published protected record by digest; the client rereads the record and retains existing claim-specific validation and historical semantics. No arbitrary Docker forwarding, privileged producer, managed activation or operational qualification is introduced. The remaining mediator, composition and empirical tasks are separate.

### ADR-177: Bind Restricted Scanner Attempt and Effect State

[ADR-177](adr/ADR-177-bind-restricted-scanner-attempt-and-effect-state.md) selects one independently pinned root-owned exact request and reconstructs fixed scanner operations from the bounded typed attempt. Reuse the existing pure offline launch vector and mount roles, enforce exact identity and ordered effects, retain unresolved state on uncertainty, and permit only independently authorized exact-ID cleanup. Actual durable intent, stable sources, independent current controls, deadline stop and record issuance remain mandatory supervisor obligations; the core is not privileged deployment or operational qualification. No generalized admission infrastructure or new wire schema is introduced.
