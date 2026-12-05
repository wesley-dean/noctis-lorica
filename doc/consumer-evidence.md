# Independent named-consumer evidence

[ADR-148](adr/ADR-148-establish-independent-consumer-evidence-and-current-authority.md) supplies the read-only verifier for
[ADR-147](consumer-authority.md). The operator selects an independent
protected authority JSON file, its exact raw SHA-256, an independent
protected evidence directory, and trusted storage identities and current
resolved deployment loader. Do not place these controls under candidate
plan ownership. Protect ancestors, publication, issuer roles, local
time and external supervisor controls separately.

## Authority file

All fields are required; no unknown fields. Version one:

- schema_version: integer 1.
- scope: exact ConsumerScope fields.
- plan_sha256: exact original plan bytes SHA-256.
- issued_at, expires_at: canonical UTC seconds (YYYY-MM-DDTHH:MM:SSZ).
- supervisor_id: explicit trusted supervisor identifier.
- issuers: object mapping every required claim class in the plan
  to its independently authorized issuer identifier, no extra classes.

The selected file digest is retained independently of the plan.
Deleting or replacing the selected file revokes that invocation;
changed configuration, expired evidence or missing records block.
A replacement is not automatically accepted. Keep the authority
interval and claim intervals at most 24 hours and short enough for
the actual current observation and supervision.

## Evidence records

Each independently issued record is stored as its exact raw SHA-256
plus .json in the independently selected evidence directory. Use its
digest in the plan reference. The issuer supplies actual structured
observations, independently obtained and authenticated in the
external control plane; the runtime never generates an evidentiary
echo of the candidate. No unknown fields.

- schema_version: integer 1.
- scope: exact invocation scope, without the plan file digest
  (avoids a circular digest).
- claim_path: exact array of plan path components, e.g.
  ["projects", "0", "evidence", "current_source"].
- issuer, method: independently authorized issuer and fixed claim
  method from consumer_evidence._METHODS.
- observed_at, expires_at: current canonical UTC interval, expiry
  no later than authority expiry.
- basis: system_id and record_id, identifying the independently
  authenticated source observation. Protection additionally requires
  supervisor_id, ownership_control_id, retention_control_id,
  egress_control_id, deadline_control_id, installation_control_id.
  Containment requires supervisor_id, isolation_policy_id,
  stop_policy_id. Each explicit initialization claim requires
  supervisor_id, complete_history_record_id, no_prior_intent_record_id.
  Identifiers follow the existing configured ID grammar.
- observation: the independently observed payload for the claim,
  matching the exact typed projection described below.

| Claim | Observation |
| --- | --- |
| operation_authority | consumer and current_deployment_sha256 |
| expected_coverage | complete ordered project and stream rows, without evidence/initialize maps |
| installation | plugin_id, implementation, manifest_sha256, executable_sha256 |
| provider_qualification | implementation, observed_version, settings |
| protection, containment_policy | consumer_instance_id (controls identified separately in basis) |
| current_source | project_id, source_context, observation |
| native_parent_scope | project_id, product_type_id, product_id, engagement_id, target_start, target_end |
| stream_inventory | project_id and inventory |
| stream_authority, freshness | exact stream row without evidence/initialize maps |
| product, engagement, checkpoint, ordering | exact selected project or stream row without evidence/initialize maps |

The authority is constructed after collecting independently issued
records and pinning their hashes in the plan. Only the independent
operator selects and pins the authority file. A protected record
authenticates within the assumed administrative trust boundary;
it does not cryptographically authenticate a source-system response
or measure actual continuous fencing. The supervisor must enforce
controls and withdraw authority on loss of any prerequisite.

## Runtime contract

ConsumerEvidence.verify is the concrete ADR-147 select collaborator.
It reopens protected records and corroborates actual local
installation, registry source and native bindings, retained stream
inventory subset, checkpoints, original managed scan and report
tree, and exact initialization absence. Stable protected startup
observation is independently required; it takes no mutation locks
or writes. A missing prior record never proves no prior intent/effect.
ConsumerEvidence.current rereads authority, selected evidence and
current resolved deployment without acquiring storage locks. It
is a current administrative guard, not a substitute for actual
per-attempt native, eligibility, artifact, ordering, receipt or
containment verification. No network, credentials, storage mutation,
automatic renewal or remote completion claim. Runtime #399 and
transport #402 must preserve the respective governing checks.
