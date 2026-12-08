# Independent discovery and scan authority

[ADR-152](adr/ADR-152-establish-independent-discovery-and-scan-operational-authority.md) defines PhaseAuthority.
The operator independently selects scope, authority file and exact raw
SHA-256, evidence directory, observed StorageIdentity, current resolved
deployment and project settings loaders, trusted schema validator,
trusted UTC clock and explicit live environment mapping. Protect all
ancestors, issuer roles, record publication, clock and external controls.
This is not a sandbox or an assertion that external controls are measured.

## Authority version one

All fields are required, no unknown fields. Scope has deployment_id,
storage_id, registry_id, run_id, phase (discovery or scan), header_sha256
(null only for explicitly new discovery). The authority has schema_version
(integer 1), scope, issued_at, expires_at (canonical UTC seconds),
supervisor_id, selection, evidence. A separately selected raw digest pins
all bytes. Withdrawal or replacement revokes the invocation.

Selection has configuration_sha256 (canonical resolved deployment),
plugin_identity_sha256 (canonical RunPluginIdentity.record),
control_directory (absolute private), nonsecret (explicit approved
child environment names), forge_scopes, discovery and scan (exactly
one non-null). Each forge scope has instance_id, installation_id,
account_id, namespace, credential_id, environment_name (reserved
NOCTIS_SECRET_ name), configuration_sha256 (canonical vendor settings).
Discovery covers all enabled potentially admitted namespaces. Scan
covers exactly the access references selected for executable candidates.

Evidence maps the exact five claim names operation, coverage,
installation, protection, phase_policy to {issuer, sha256}. Each
independently issued digest-named JSON record in the evidence directory
contains schema_version, scope, claim, issuer, observed_at, expires_at,
basis and observation. The issuer independently obtains the actual
structured observation; never generate an evidentiary echo of an
untrusted candidate. The authority pins the scope and record selection.
Intervals are at most 24 hours and currently valid; evidence expires
no later than authority. Basis always includes system_id and record_id.
Protection also requires supervisor_id, ownership_control_id,
retention_control_id, egress_control_id, deadline_control_id,
installation_control_id, containment_policy_id and former_writer_control_id.
Phase policy requires supervisor_id, initialization_audit_id,
source_authority_record_id and discovery-specific
allocation_visibility_record_id, bootstrap_coverage_record_id or
scan-specific inventory_authority_record_id, resource_budget_record_id,
daemon_control_id. Each is an independently authenticated source
record identifier, not a Boolean authorization shortcut.

Operation observation is the configuration_sha256, control_directory,
nonsecret and forge_scopes projection. Coverage is forge_scopes for
discovery; for scan it is inventory_attempt_id, inventory_sha256,
discovery_checkpoint_sha256 and projects. Installation is
plugin_identity_sha256. Protection is control_directory and scan
(boolean identifying phase, not a claim of protection). Phase policy
is the entire selected discovery or scan object.

## Discovery policy

- checkpoint_sha256: exact pending v3 record or null for exclusive creation.
- new_run_audit_id: independent first-use audit ID or null for existing run.
- new_checkpoint_audit_id: distinct audit for null checkpoint, otherwise null.
- bootstrap: complete existing version-one bootstrap mapping document.
- allow_new, allow_metadata: explicit policy bounds, not proof of no prior effect.
- recover_pending: explicit project_id/audit_id pairs, no inferred recovery.
- destinations: complete applicable enabled/allowed destination scope for
  new allocation, otherwise empty. Each has instance_id,
  configuration_sha256, visibility_record_id and complete actual observed
  names. The issuer and supervisor independently establish current
  complete occupancy, equivalence, adequate visibility and exclusion
  of competing mutation. Do not infer absence from incomplete results
  or an unqualified provider. No consumer grant is issued.

Runtime uses authorize_run, authorize_discovery and authorize_observation
with ManagedDiscovery and the actual correlated dispatcher. It must
provide governed registration, allocation and retention callbacks and
honor the independently selected policy. Current protection is an
administrative guard, not a local measurement of distributed ownership.
The issuer must revoke on change. New run and checkpoint creation remain
separate governed operations.

## Scan policy

scanner_instance_id, plugin_id, workspace_root, workers, runtime
(executable, socket, config_directory), execution_identity (closed numeric
uid/gid matching the operator-owned scanner configuration),
discovery_checkpoint_sha256,
inventory_attempt_id, inventory_sha256 and projects. Runtime paths
are absolute and observed without invoking Docker. Select every original
eligible candidate exactly once. Each project has project_id,
candidate_sha256 (canonical original inventory row), project_settings_sha256
(canonical actual UUID settings document), effective_sha256 (canonical
resolved effective deployment), disposition (scan, complete, excluded,
blocked), access (exact original access row or null), generation_id
(new UUID or null), checkpoint_sha256 (exact existing checkpoint or null),
expected_analyzers, image, initialize, retry_audit_id. Image contains
repository_digest and local_image_id (sha256: prefixed), declared_version
(nullable), configuration_sha256 (actual YAML bytes digest).
Initialize has checkpoint, ordering, report_parent (each explicit audit
ID or null). A failed checkpoint can only be selected with a separately
audited known-no-effect retry; unresolved states never qualify.
Nonexecuting projects have null access, generation, image, retry audit,
empty analyzers and all initialization audits null. Complete requires
actual successful checkpoint. The runtime must substantively confirm
the independently selected disposition and account for all obligations.

The complete phase_policy evidence projection includes execution_identity,
so changing either numeric ID revokes the selected scan authority. The
original run header independently retains the same operator-owned scanner
configuration as durable pre-execution intent.

Use scanner_identity to obtain the selected policy and locally
corroborated YAML/image declaration; the runtime must independently
inspect the exact pinned image using the selected daemon. Actual
initialization, original scan planning/eligibility, complete
provenance and publication remain governed by ADR-120–123 and #410.
Use authorize_checkout for the existing checkout authorization port.
The exact request, actual current project, original admitted source
and revision, durable selected running scan and private empty reserved
workspace must match. PhaseAuthority.resolve implements the existing
CredentialProvider with one-use exact grant matching, current authority
and intent checks, and one selected environment lookup. No scanner or
other-phase credentials, ambient enumeration, fallback, or credential
cache. No source or scanner execution, daemon inspection, remote
mutation, initialization or durable write occurs in authority selection.

[ADR-153](adr/ADR-153-compose-independently-authorized-managed-discovery-runtime.md) composes the actual [independent discovery runtime](discovery-runtime.md), with distinct started and prepared-intent guards. [ADR-154](adr/ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md) composes the [independent scan runtime](scan-runtime.md) with separate current supervision observations.

## Scan authority version two: prepared intelligence

[ADR-172](adr/ADR-172-bind-prepared-intelligence-references-to-independent-scan-intent.md) adds a closed scan-only version two.
The outer authority and all five issuer observations use integer version 2.
The scan selection has one additional required member, prepared_intelligence,
equal in canonical representation to the original configuration's complete
[reference profile](intelligence-selection.md). The phase_policy observation
includes it, and its basis additionally requires intelligence_control_id.
Version one retains its exact original member sets and cannot select the
new profile. Discovery continues to use version one. The original header
and exact current configuration/installation checks remain mandatory.

The selected executable project must have exactly the configured native
analyzers and corresponding local image identity. Observe protected
retained record bytes and independently selected current freshness policy
when corroborating scanner identity. This is metadata verification, not
actual tree, daemon, upstream authenticity or supervision qualification.
The new managed profile is disabled until #472 and #468.
