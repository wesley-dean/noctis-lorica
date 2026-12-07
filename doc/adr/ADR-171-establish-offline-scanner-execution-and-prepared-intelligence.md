# ADR-171: Establish Offline Scanner Execution and Prepared Intelligence

Date: 2026-12-07

## Status

Accepted

## Context

Task #457 resolves the compatibility gaps observed in
[POC E](../../tests/fixtures/empirical/megalinter/POC-E.md).
The selected MegaLinter v10.2.0 image defaults to root; removing all
capabilities leaves that identity unable to read UID-owned private
source/configuration or write private reports. Separate diagnostic
containers using numeric UID/GID 1000:1000 and container-local HOME
successfully ran a synthetic offline Semgrep rule and produced one
individual SARIF finding. All 15 access assertions passed. Default
Semgrep rule retrieval and Trivy database retrieval failed without
networking; zero outer exit did not mean completed analysis.
The current adapter and managed runtime remain unqualified.

The owner's [Grype benchmark](https://wesleydean.com/blog/griping-about-grype/)
(2026-11-18) distinguishes distribution proxy caching from persistence
of installed database state. In that separate Jenkins experiment,
approximately 190-second cold scans became 4.2-second warm scans
with a node-local prepared database. A proxy alone did not resolve
the preparation cost. The original experiment used a writable
persistent volume; its performance result is relevant, but its
trust model is not the Noctis scanner policy.

ADR-169 limits the MVP to one independently protected operator-assisted
deployment. ADR-029, ADR-030 and ADR-036 require isolation, supply-chain
review and explicit provenance even when the analyzer depends on
external security intelligence.

## Decision Drivers

- Keep untrusted analysis entirely offline and credential-free.
- Permit legitimate private workspace access without DAC bypass.
- Preserve trusted prepared intelligence across disposable attempts
  without persistent scanner-writable state.
- Make freshness, compatibility, exact identity and coverage explicit.
- Avoid a new distribution service or autonomous updater for the MVP.

## Decision

### Numeric execution identity and local writable state

Refine ADR-095/096/097: the bounded reference Linux deployment shall
select an explicit numeric nonzero execution UID and primary GID
matching the independently observed owner and group of the private
attempt source and report directories. Derive the selection in trusted
composition, corroborate it against independently authorized deployment
identity and actual daemon UID/GID mapping; never accept a source
supplied UID or assume that host and container IDs map identically.
Reject incompatible mapping, root identity, or incompatible private
central configuration/rules readability. No new host account or
supplementary group grant is required for the selected deployment.
Do not broaden directory permissions or add capabilities to compensate.
Require and verify a fixed Docker --user UID:GID selection, with no
added supplementary groups; qualify the effective identity.

Set fixed HOME=/tmp and XDG_CACHE_HOME=/tmp/noctis-cache for the
initial pinned image, using only its disposable container filesystem.
These observed paths are candidate defaults, subject to qualification
of actual image ancestry, access and isolation. Require private
per-attempt writable state and reject unsafe image paths, links or
unexpected persistent volumes. No ambient host HOME, cache, secret,
proxy, environment or arbitrary arguments are forwarded. Keep all
existing fixed image, no-pull, no-network, no-new-privileges,
cap-drop ALL, IPC, resource, read-only mount, deadline and exact-ID
cleanup controls. The writable root filesystem and daemon trust
remain explicit preconditions; this is not a general sandbox claim.

### Separate acquisition from analysis

An operator-controlled trusted preparation operation may access
explicitly approved intelligence providers or mirrors before analysis.
It must never receive scanned repository content or scanner outputs,
forge/DD credentials or authority to mutate original scan evidence.
Pin and review the preparation software, provider identity,
distribution and relevant analyzer/database schema versions;
verify upstream integrity/authenticity according to the selected
provider policy. Do not equate a locally computed checksum with
upstream authenticity. Record acquisition and preparation outcomes.
The MVP requires manual operator provisioning, not an embedded
network client, automatic refresh or distribution service.

Prepare a complete analyzer-specific immutable snapshot outside
source, attempt, persistent report/registry and unrelated deployment
roots, under protected stable ancestry. Prefer node-local prepared
database state over repeated installation from archives. The trusted
preparer may reuse an acquisition proxy and its own cache; publish
the verified prepared snapshot under a fresh immutable identity,
without modifying an admitted snapshot in place. Independently
protect it from scanner and competing writer access. Enforce
bounded safe names, regular single-link files and directories,
no symlinks/special objects or nested mounts, finite tree and byte
limits, capacity and actual local filesystem semantics. Use
deterministic full path/type/size/SHA-256 inventory and a canonical
protected snapshot record; reject incomplete, changed or ambiguous
inputs. Record identity, analyzer/version and supported schema,
distribution source, available upstream release/build and
expiration metadata, acquisition/preparation timestamps and
verification evidence. Do not invent unavailable upstream metadata.

Select explicit offline Semgrep rules (including all referenced
local dependencies) and independently prepared Trivy vulnerability
and applicable auxiliary intelligence required by the selected
scanner modes. Disable automatic updates, remote rule retrieval,
telemetry and other unnecessary online behavior using reviewed
version-specific settings. Actual dependencies and supported
offline options must be verified with the selected image; a
network-denied download is not a substitute for successful offline
analysis. Grype and additional analyzers remain future compatibility
work, not expanded MVP coverage. An unsupported required analyzer
or missing dependency blocks the affected obligation.

### Mount and cache ownership

Extend ADR-095/097's fixed role mapping only for independently
selected analyzer intelligence. Use closed analyzer-specific roles
and fixed container destinations under trusted composition; no
arbitrary host path, mount CSV fragments, user-selected destination,
source-supplied config or command flags. For Semgrep use a protected
read-only local rules input. For Trivy prefer a verified independent
copy of prepared database state into a fresh attempt-private writable
cache when the tool needs writable state. No scan may receive write
access to the prepared snapshot or any cache reused by another scan.
A direct read-only prepared snapshot is permissible only after the
specific analyzer/version has been shown to operate correctly with
that mode, including any database locks, temporary files and SQLite
behavior. Do not add an unqualified shared writable NFS database,
Docker volume or writable cache. Never hardlink a writable copy to
trusted files. A copy-on-write optimization requires separate
verification of independent writes; the initial supported fallback
is a bounded full copy. Verify the complete copy before invocation,
preserve actual observed source and snapshot identities and check
trusted snapshot stability afterward. Any scanner-modified cache
is untrusted; do not promote it back to trusted intelligence.
Cleanup only after independently established former-writer quiescence.

### Authority, freshness and provenance

Refine ADR-096, ADR-120, ADR-152/154 and ADR-163: require independently
issued exact intelligence and execution-identity selection together
with image, configuration, analyzer inventory and attempt authorization.
Correlate to deployment, scanner, original run and generation,
effective policy and supported implementation. Pin complete canonical
snapshot record digest and per-analyzer identity in the authorized
selection and durable original scan intent. For derived rescan include
the new selection in its independently pinned selection projection.
Keep exact original YAML digest distinct from the intelligence digest.
Verify actual selected bytes and policy before admission, before
mounting and after quiescence as applicable. No mutable latest-cache
selection or silent substitution during an original run.

For each required input the operator must independently set a maximum
acceptable age and any stricter upstream expiry, supported schema
and compatibility requirements. Evaluate against trusted UTC and
actual upstream build/release metadata where required; downloading an
old database again does not make its intelligence fresh. Unknown
freshness where freshness is required, future/invalid timestamps,
expired intelligence, invalid identity or failed verification denies
admission. Bound admission and execution against current authority and
freshness validity; an expired or changed selection must not count as
completed required work. Use the existing containment, independent
subsequent admission and safe failure rules. No automatic refresh
or implicit retry within scan. A separately authorized new observation
may select newer intelligence; consume-only recovery and replay of
retained reports use exact original evidence without requiring current
intelligence or rescanning.

Retain trusted nonsecret selected intelligence metadata and exact
digest association with every new generation or failed attempt through
the original intent, request, raw observation, manifest and checkpoint
verification boundaries. Record actual native analyzer/rule/database
version evidence separately from selection; do not assert measured
versions or successful use from configuration alone. Preserve original
report bytes and existing trusted publication rules. Preserve the
protected canonical snapshot metadata and its verified identity
association with the generation under existing retain-all policy;
retain the selected bytes at least while required by admitted original
work/recovery, and do not promise arbitrary historical reconstruction
without retained inputs. Document the operator's retention/capacity
obligation and any missing historical intelligence. No scanner may
write provenance or published metadata.

### Coverage and operational limits

Refine ADR-106 only through separately verified classifier signatures.
POC E's positive Semgrep report establishes a candidate native
signature, not that the installed classifier accepts it. Require
corroborating successful analyzer execution and attributable individual
SARIF, distinguish findings from execution failure, and preserve
unknown/incomplete coverage on missing or inconsistent intelligence
and native evidence. Aggregate SARIF, zero outer status or database
file presence cannot establish complete coverage. A failed required
stream never becomes zero findings or a closure-authorized result.
Preserve safely usable complete streams only under existing partial
coverage and consumer authority rules.

Preserve ADR-154 dynamic independent supervision and ADR-169 exclusive
local admission, retention and backup requirements. The application
must not create its own authority, assert quiescence from container
exit or bypass the current independently observed controls.
Use actual selected storage and capacity checks, bound preparation,
copy and scan costs, and measure cold preparation, warm staging/copy,
analysis and cleanup separately. Optimize prepared-state reuse only
after measuring actual safe behavior. No performance target is
established by the external Grype experiment.

## Considered Alternatives

- Enable network access inside source analysis: rejected for this MVP.
  Even provider-only egress would require separate qualification of
  exfiltration paths, DNS and untrusted tool behavior.
- Restore DAC override, run privileged, or broaden host permissions:
  rejected; the numeric identity probe demonstrated a narrower path.
- Reuse a writable persistent scanner cache: rejected because a
  compromised or malformed scan could affect subsequent observations.
- Cache only upstream archives: insufficient to address repeated
  preparation cost; still useful on the trusted acquisition side.
- Bake each intelligence release into a new scanner image: viable
  alternative if separately reviewed, but couples image release and
  rapidly changing intelligence and requires frequent image
  distribution. Not selected for the operator-assisted MVP.
- Build a generalized intelligence distribution/refresh service:
  deferred; manual verified provisioning is sufficient initially.

## Consequences

The corrected reference scanner can be qualified without enabling
source-analysis network access or adding privilege. Prepared state
can reduce repeated initialization while keeping scan writes local.
The operator must provision and verify compatible intelligence,
maintain freshness and capacity, and withdraw admission when any
required control fails. Copy costs and database read-only behavior
may differ by tool; no warm-runtime guarantee follows from this ADR.
Strict selection may fail otherwise useful scans; retain diagnostics
and report incomplete work rather than weaken coverage.

## Compatibility and Migration

This ADR refines ADR-095/096/097's initial image-defined user,
fixed three-role mounts and YAML-only identity; ADR-106 remains
conservative pending new evidence. Existing accepted implementations
do not automatically satisfy the new policy. The closed scanner
launch envelope, typed policy/identity, original selection and
durable intent, phase authority/issuer schema, derived rescan
projection, raw evidence and manifest/checkpoint correlation must
be reviewed together before implementation. ADR-090's nullable
version metadata does not by itself bind exact intelligence bytes.
Where a closed record cannot represent the selected identity
without ambiguity, introduce an explicit versioned extension with
strict validators, canonical digest binding and compatible readers.
Never repurpose the YAML checksum, overload a version string as
proof of integrity or append unvalidated arbitrary fields.
Preserve historical version-one evidence and its existing read-only
and delivery/recovery semantics; do not rewrite old manifests or
claim they contain verified intelligence. Historical records lacking
new required pins cannot admit corrected-profile scans without a
separately authorized compatible selection. No automatic migration,
new schema or implementation is introduced in this ADR-only task.

## Verification and Follow-Ups

- #458 implements explicit identity/HOME and exact launch vector;
  verify private permissions, mapping, negative overrides, current
  authorization, effective cgroup and isolation controls.
- #459 implements trusted offline intelligence selection/provisioning
  and end-to-end provenance integration; split into independently
  approved bounded tasks if the closed schema and runtime changes
  cannot be reviewed in one PR.
- Qualify actual pinned Semgrep and Trivy successful positive and
  clean controls, individual SARIF and compatible classification;
  test stale/absent/mismatched snapshots, attempted modification,
  shared cache denial, bounded failure, independent cleanup and
  actual original evidence preservation.
- Verify original and derived selections, historical reads and
  consume-only recovery, actual current supervision and retained
  evidence; #227/#228 and MVP gates C/D/E remain unqualified.
- Do not enable Grype, automatic refresh, distribution or unattended
  scheduling merely because this decision is accepted.

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-030](ADR-030-establish-plugin-trust-and-software-supply-chain-boundaries.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-090](ADR-090-establish-version-one-scan-generation-manifest.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
- [ADR-096](ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
- [ADR-120](ADR-120-establish-exact-revision-scan-composition.md)
- [ADR-152](ADR-152-establish-independent-discovery-and-scan-operational-authority.md)
- [ADR-154](ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md)
- [ADR-163](ADR-163-compose-independently-authorized-cross-run-rescan.md)
- [ADR-169](ADR-169-bound-operator-assisted-mvp-and-defer-advanced-orchestration.md)
