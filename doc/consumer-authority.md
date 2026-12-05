# Named-consumer operational plan

[ADR-147](adr/ADR-147-establish-protected-named-consumer-operational-plan.md) defines a separate version-one operator input.
It is not the ADR-089 preflight policy, a credential grant, or a processing
command. The operator independently selects the exact scope and raw
file SHA-256, protects ancestors and publication, and supplies actual
authenticated current external evidence. All fields are required unless
their value is explicitly nullable below. No unknown fields or duplicate
keys. Maximum one MiB and 1000 entries in any project, stream or
inventory list. Digests are lowercase SHA-256, not evidence by themselves.

## Contract

| Root field | Shape |
| --- | --- |
| schema_version | Integer 1 |
| scope | deployment_id, storage_id, registry_id, run_id, header_sha256, consumer_instance_id |
| consumer | plugin_id, implementation (defectdojo), observed_version (3.5.400), manifest_sha256, executable_sha256, credential_id, environment_name, settings (full effective vendor settings) |
| current_deployment_sha256 | SHA-256 of canonical fully resolved deployment settings |
| evidence | operation_authority, expected_coverage, installation, provider_qualification, protection, containment_policy |
| projects | Ordered project records |
| streams | Ordered expected stream records |

Each evidence member above is a digest of independently retained
evidence. The verifier checks actual evidence against exact claim
path and plan scope, not just digest syntax.

Each project contains:

- project_id; source_context (all OperationContext fields, exact forge
  discover_repositories scope); observation (closed ADR-044 normalized
  repository observation, including current source attributes).
- product_type_id, product_id and engagement_id (positive native
  integers; existing Product/Engagement IDs may be null); target_start
  and target_end (canonical dates).
- inventory (complete retained title inventory; scanner_instance_id
  and analyzer_id per entry).
- evidence (current_source, native_parent_scope, stream_inventory).
- initialize (product and engagement: independent no-prior-intent
  proof digest for explicitly selected initialization, otherwise null).

Each expected stream contains:

- project_id, scanner_instance_id, analyzer_id, required (Boolean).
- checkpoint_sha256 (exact observed digest or null for declared absence).
- artifact (null for absent original evidence, otherwise run_id,
  generation_id, source_header_sha256, source_checkpoint_sha256,
  manifest_sha256, artifact_path, artifact_sha256).
- test_type_id and native_test_id (positive native integers or null).
  A supported parser selection requires a known parser analyzer;
  unsupported obligations remain observable but cannot authorize delivery.
- evidence (stream_authority, freshness).
- initialize (checkpoint and ordering: independent proof digest for an
  explicitly selected new scope, otherwise null).

Consumer settings must include the full effective conservative vendor
defaults. Credential environment_name is an explicit NOCTIS_SECRET_
reserved variable, never a value. Exact original/current selected
instance settings, credential reference and original plugin hashes must
agree with the independently selected plan. Current config must be
resolved, including inherited execution limits.

## Selection

ConsumerAuthorityPlan.load reads a protected bounded file and compares
exact bytes and independent scope; parse supports equivalent supplied
bytes. Neither performs network or credential I/O. select reparses the
input, validates the observed original header, matches fresh resolved
configuration, and invokes the independently trusted verify_evidence
collaborator for every reference. A missing, denied, exceptional or
non-Boolean-true verification fails closed.

A verifier must authenticate actual evidence, verify its digest and
exact claim path, complete invocation scope, current validity, and
substantive sufficiency. The input contract supplies no default
verifier or proof of current source eligibility, complete coverage,
actual fencing, prior-effect absence, or remote completion. Native IDs
and current observations are independently selected candidates.
Runtime #399 must verify actual protected storage, current installed
bytes, registry/source state, exact scoped request and credential
authority, freshness and containment, and semantic remote confirmation.
No preexisting file can prove a future submission outcome. External
ownership, protection, egress and deadlines are prerequisites, not
properties measured by this parser. Do not use the read-only probe
authority as a mutation grant. No implicit initialization or recovery.
