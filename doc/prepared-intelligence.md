# Prepared intelligence snapshot contract

[ADR-171](adr/ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
separates trusted operator preparation from offline analysis. Task #466
provides the local validation foundation only. It does not dispatch a
scanner, grant authority, acquire or refresh intelligence, implement a
cache service, or establish live compatibility.

## Selected MVP profile

A snapshot is an independently selected protected local directory with
a separately retained canonical metadata record. The record is not a
file inside the snapshot tree. The initial supported storage profile
is the selected local Linux ext4 filesystem; other filesystems are
not qualified by this implementation. Mount IDs are obtained from
Linux descriptor metadata, including for individual files, so a
nested same-device bind mount is also rejected. No generalized storage
adapter is required for the initial deployment.

The operator prepares one immutable tree per analyzer. Semgrep has a
single top-level `rules` directory. Trivy has a `db` directory and
an additional `java-db` directory only if independently selected
for the intended scan modes. These are closed snapshot roles, not
arbitrary container mount destinations. The subsequent adapter task
must verify the actual native layout and options of the pinned image.
Unsupported required inputs block admission; this contract does not
declare that these directories alone constitute a usable database.

## Version-one record

See the [structural schema](prepared-intelligence-v1.schema.json).
Encode exact ASCII JSON with sorted object keys, compact separators,
no trailing newline, no duplicate members and no nonfinite numbers.
The Python validator is authoritative for cross-field constraints,
actual calendar timestamps, canonical bytes and filesystem checks.
SHA-256 covers the entire canonical record, distinct from the
central YAML checksum.

| Member | Meaning |
| --- | --- |
| schema_version | Integer 1. |
| snapshot_id | Independently selected bounded snapshot identity, not a filesystem path. |
| analyzer_id | REPOSITORY_SEMGREP or REPOSITORY_TRIVY. |
| analyzer_version | Independently selected native version. |
| local_image_id | Exact nonzero local image SHA-256 identity. |
| inputs | Closed role map with the metadata below. |
| inventory | Complete sorted relative path/type/size/SHA-256 inventory. |

Each input role has exactly these members:

- `schema`: independently selected compatible native intelligence schema.
- `distribution`: nonsecret reviewed provider or distribution identity.
- `verification_record_id`: reference to the actual independently retained
  upstream integrity/authenticity verification evidence.
- `upstream_release`: available upstream release identity, or null if
  genuinely unavailable.
- `built_at`: actual upstream build or rules publication time.
- `expires_at`: actual upstream expiry when available, otherwise null.
- `acquired_at`, `prepared_at`: actual acquisition and preparation times.
- `max_age_seconds`: independently selected positive maximum age, no more
  than 366 days in the initial profile.

All times use canonical UTC seconds (for example,
`2026-12-06T12:00:00Z`). Build, acquisition and preparation times
must be ordered; preparation cannot be in the future at admission.
Age is measured from upstream build/publication, not download time.
Reaching either the maximum age or available upstream expiry rejects
the input. Unknown required build time or verification reference is
not admissible; do not fabricate values. Local checksums do not prove
upstream authenticity, and an evidence reference is not itself proof
that the referenced verification was performed.

Inventory rows contain exactly `path`, `kind`, `size` and
`sha256`. Directories have null size and digest; files have an
exact nonnegative byte length and lowercase nonzero SHA-256 digest.
Include every directory, including empty subdirectories, and every
regular file. Sort paths lexicographically, require all parent
directories and at least one nonempty file in each selected role,
and exclude entries outside the selected role roots. Names are
case-sensitive ASCII letters, digits, dots, hyphens and underscores,
with no dot or dot-dot segments. Initial bounds are 10,000 entries,
8 GiB total file bytes, 16 path components, 128 bytes per component,
2,048 bytes per relative path and 4 MiB canonical record bytes.
These are conservative admission limits, not measured capacity or
performance guarantees.

## Local verification and protection

`parse_prepared_intelligence` validates only canonical metadata.
`verify_prepared_intelligence` separately requires:

- The independently retained exact record digest and selected root.
- Exact expected snapshot ID, analyzer ID, analyzer version, local image
  ID and per-role schema and maximum age.
- An independently observed current UTC instant.
- Explicit excluded roots for storage, workspace and all other
  protected/unrelated runtime locations.
- An independently selected positive free-space floor.
- A current independent protection observation.

The verifier walks absolute ancestry with no-follow directory
descriptors, rejects group/other writable paths and owners other
than root or the local executor, and rejects special mode bits
inside the snapshot. It opens regular single-link files and
directories relative to their parents, verifies exact mount and
metadata identity, hashes every file in bounded chunks and compares
the complete inventory. A second traversal reopens the root and
reobserves all entry metadata and mount identities. Any mismatch,
unsafe object, absent data, capacity refusal or withdrawn protection
fails closed. It does not modify intelligence or persistent storage.

These checks are defense in depth. The independently controlled
operator must establish stable ancestry, actual disjointness
(including mount aliases), filesystem behavior, access restrictions
and exclusion of scanner and competing writers. Local mode and mount
observations do not prove ACL isolation, upstream authenticity,
immutable publication, or continuous fencing. The caller must
independently protect and verify the retained metadata record and
reestablish current protection at consequential uses. The capacity
floor concerns the prepared snapshot filesystem; per-attempt copy
capacity and deadline enforcement remain adapter responsibilities.

Publish a new verified immutable identity when updating intelligence;
never overwrite an admitted snapshot. Retain its metadata and selected
bytes for admitted original work and applicable recovery as required
by ADR-171. Do not infer that all historical inputs will be retained
forever. The operator remains responsible for capacity and protection.

## Integration and verification boundary

Task #467 establishes the fixed offline analyzer configuration and
isolated attempt cache. Task #468 binds the complete record digest to
independent authority, original/derived intent, actual observations
and durable evidence. Neither this module nor its synthetic tests
authorizes a scanner launch. Task #459 separately qualifies the actual
Semgrep and Trivy versions, native intelligence, offline behavior,
independent supervision and individual SARIF. No automatic acquisition,
distribution, cleanup, Grype expansion or production qualification
is introduced here.

[ADR-172](adr/ADR-172-bind-prepared-intelligence-references-to-independent-scan-intent.md) and the
[reference selection contract](intelligence-selection.md) define the
separate compact pins and protected digest-named retention for #471.
The original header and current scan authority retain the reference
intent rather than embedding full canonical snapshot records into the
1 MiB common executable request. Task #472 supplies the supervised
execution handoff and #468 activates managed publication integration.
