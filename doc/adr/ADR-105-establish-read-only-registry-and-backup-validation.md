# ADR-105: Establish Read-Only Registry and Backup Validation

Date: 2026-12-04

## Status

Accepted

## Context

Task #216 exposes registry integrity and backup validation. ADR-061
validates the entire observed inventory but cannot detect a project record
lost before the read. ADR-064 establishes explicit identity and read-only
CLI composition. ADR-104 separates new registry creation from recovery.
A valid surviving inventory is not evidence that every project survived.

## Decision Drivers

- Validate schema, identities, bindings and historical reservations.
- Detect missing or unexpected project membership against independent evidence.
- Never adopt, repair or initialize the selected backup.
- Avoid exposing record contents, paths, or opaque identifiers in diagnostics.

## Decision

Expose noctis projects validate with exactly one of --storage-root
or --backup-root. Both are absolute roots containing the existing ADR-055
storage marker and ADR-061 registry layout. Backup validation uses the
backup's original independently expected deployment, storage and registry
identities; the path is not the identity. Do not read a deployment file,
select a live root implicitly, unpack an archive or infer expected marker
values from the candidate. The operator supplies a stable, trusted root
and appropriate reader coordination or quiescence. Do not create locks,
perform write probes or contact integrations.

Require explicit membership mode: repeat --expected-project-id for the
independently retained exact complete UUID set (including tombstones), or
--expect-empty for independently established empty membership. Reject
duplicates, malformed UUIDs and inventories exceeding the existing
10,000-project bound. --observed-only permits limited live structural
validation with membership explicitly not verified; it is rejected for
backups. Compare sets only after complete observed registry validation.
Missing and unexpected project counts cause nonzero exit. Operator
membership evidence must correspond to the intended snapshot; do not
derive it from the candidate being checked. This is an input interface,
not a durable application membership ledger or automated backup format.

Reuse the existing registry reader without changing record schemas or
weakening the complete-inventory checks. Report only target kind,
structural validation, membership validation and observed project count.
Text and JSON have the same fields; JSON schema_version is 1. No UUIDs,
binding values, paths or record content are printed. Recognized reader
failure categories map to exact fixed diagnostics; unknown exceptions
remain behind the existing generic CLI diagnostic boundary. Membership
mismatch reports counts only. Invalid independent inputs or storage
identity return 3; registry or membership inconsistency returns 1;
syntax returns 2 and successful validation returns 0. Structural-only
success explicitly reports membership not_verified.

## Considered Alternatives

- Treat a valid marker and surviving records as a complete backup:
  rejected because individual record loss would be invisible.
- Infer membership from the candidate directory: rejected as circular.
- Introduce an authoritative membership ledger with every registry
  mutation: deferred because it requires recoverable multi-record
  coordination beyond this task.
- Automatically restore on validation success: rejected because
  validation does not grant authority, prove freshness or establish
  backup provenance.

## Consequences

The operator can validate a candidate without writes or adoption.
An exact UUID set establishes membership comparison only; it cannot
prove equality of every historical binding or record with an earlier
snapshot, authenticity, freshness, or absence of a forged marker.
Backup custody, independently retained history, restore authorization
and actual restoration remain distinct. The explicit UUID input may be
inconvenient for large inventories; a reviewed bulk input format can
be added later. No distributed snapshot or crash-durability claim
is made. Filesystem-managed access timestamps can change.

## Compatibility and Migration

No persistent schema, dependency, or existing command semantics change.
The validation output is a new independent version-one inspection
envelope, not an import or restoration format.

## Verification and Follow-Ups

Offline fixtures exercise empty and populated backup layouts, exact
membership, missing and unexpected records, malformed expectations,
duplicate historical names, corrupt JSON, wrong deployment and missing
registry state. Actual backup restoration and verification of preserved
historical associations remain #217 and controlled shared-storage
qualification remains separate.

## Related Decisions

- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-016](ADR-016-preserve-historical-identities-bindings-and-tombstones.md)
- [ADR-021](ADR-021-establish-retention-backup-and-recovery-responsibilities.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-055](ADR-055-establish-persistent-root-identity-and-local-preflight.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-064](ADR-064-establish-read-only-project-inspection-commands.md)
- [ADR-104](ADR-104-establish-explicit-first-use-registry-initialization.md)
