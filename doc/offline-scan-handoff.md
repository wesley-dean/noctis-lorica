# Independently supervised offline scanner executable handoff

[ADR-173](adr/ADR-173-establish-independent-offline-scanner-executable-handoff.md) extends the reference MegaLinter executable
boundary, not the common plugin envelope or the scheduler. The
[prepared intelligence selection](intelligence-selection.md) remains
part of the exact original configuration and separately issued phase
authority. [ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) connects this contract to managed execution.

## Exact reference request

In addition to the existing exact scanner configuration fields, a
prepared-profile request requires a single closed offline_handoff
object with these required members:

| Field | Meaning |
| --- | --- |
| schema_version | Integer 1 |
| scope | Complete independently selected scan PhaseScope |
| authority_path | Absolute protected exact authority file |
| authority_sha256 | Independently selected raw authority digest |
| evidence_directory | Absolute protected issuer directory |
| supervision_directory | Absolute protected supervisor directory |
| attempt_id | Exact actual started scan checkpoint attempt UUID |

The trusted parent selects these inputs, validates the full request
against original intent and actual running checkpoint and authenticates
external producers. The child independently rereads the exact current
authority and all five issuer records. The authority and prepared
profile must match the actual selected image, YAML, project, generation,
runtime, numeric identity and complete required analyzer inventory.
Protect all selected paths and ancestry and establish actual disjointness
from runtime roots, including mount aliases. A legacy profile cannot
use this handoff. No secret values or arbitrary arguments are accepted.

## Current independent observations

Use the existing digest-named local observation transport described
in [scan-runtime.md](scan-runtime.md), with the following exact v2
query fields. The record basename is SHA-256 of the canonical query
plus .json. Use canonical sorted-key compact ASCII JSON.

| Field | Value |
| --- | --- |
| authority_sha256 | Exact selected phase authority digest |
| scope | Exact selected scan scope |
| supervisor_id | Exact selected supervisor |
| claim | offline_prepare, offline_launch or offline_quiescent |
| generation | Full generation identity mapping |
| attempt_id | Actual started checkpoint attempt UUID |
| workspace | Absolute actual private attempt directory |
| request_sha256 | SHA-256 of exact raw wire request bytes |
| execution_identity | Exact selected numeric UID/GID |
| intelligence_selection_sha256 | SHA-256 of compact canonical selection |
| container_id | Null for prepare; actual full created ID otherwise |
| mounts_sha256 | Null for prepare; SHA-256 of canonical actual Mounts JSON otherwise |

The record contains exactly schema_version (integer 2), query,
record_id, observed_at, expires_at and established (literal true).
Require exact query equality and a currently valid canonical UTC
interval of at most five minutes, ending no later than the earliest
selected administrative authority/issuer expiry.

The independent external producer establishes actual started intent,
protected ancestry, isolated input and workspace ownership, egress,
effective identity, daemon and resource controls. For launch it
corroborates the actual exact-created-container mount mapping and
effective execution identity enforcement, not Docker configuration
metadata alone. For quiescence it independently establishes actual
former-writer absence and current protection. The application never
writes these records. External continuous enforcement and revocation
remain required, including while a runtime command waits. The producer
must supply current records when requested; no automatic polling or
wait is performed.

The child bounds execution by the configured timeout, earliest
administrative expiry and every selected input's maximum age and
explicit expiry. The runtime preserves the separate bounded cleanup
budget and never removes by an unverified name. Missing, changed,
expired or revoked evidence fails closed.

## Transient raw record version two

The protected raw-execution.json outside the mounted report tree
retains the original v1 fields with schema_version 2 and a closed
offline_intelligence object:

- selected_sha256: exact selected per-analyzer record digest map.
- request_sha256: exact raw request digest.
- prepare, launch, quiescent: exact affirmative independent stage
  observation records when obtained, or null.
- mounts_sha256: canonical actual Mounts projection digest, or null.
- mounts: bounded corroborated digest map and fixed destination/write
  observation, or null.
- final: actual original-input digest corroboration and literal
  originals_unchanged, or null.

This is transient evidence, not a grant or durable manifest.
Successful removal alone cannot establish native coverage. The
independent quiescence and final original-input checks must succeed
before native classification. The existing native report classifier
continues to require attributable evidence and individual SARIF.
Original report bytes are not modified by the adapter.

The caller must independently correlate these records against original
intent and actual current protected execution and publication. [ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) establishes that durable verification and managed activation.
No actual native or independent supervisor qualification is established
by synthetic runtime fixtures; #459 remains the live qualification gate.

## Managed publication verification

The managed caller derives the handoff from the actual started
checkpoint and independently selected protected directories. The exact
request guard reconstructs the same complete handoff. The parent
reverifies the actual selected trees during admission and publication;
it independently corroborates the raw record and native classifier
result before accepting structured coverage.

Retain the exact last preparation and launch records at their
query-keyed paths until publication verification. They are historical
stage evidence and may expire after the observed stage. The quiescence
record must still be current; administrative authority must remain
current throughout. Continuous independent protection, enforcement and
withdrawal remain mandatory. The application does not issue affirmative
records. Missing or contradictory structured evidence leaves the
attempt unresolved rather than authorizing publication.

Every selected digest is associated with its required analyzer in the
existing manifest v2 intelligence_sha256 member, including published
failed/unknown results. This is selected intent, not a measured
version or evidence of successful use. Original headers and retained
canonical records preserve intent even when no manifest is published.
Historical checkpoint verification compares original pins without
requiring current intelligence or transient supervision records.
