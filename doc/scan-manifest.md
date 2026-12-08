# Scan generation manifest, versions 1 and 2

[ADR-090](adr/ADR-090-establish-version-one-scan-generation-manifest.md) defines a separate immutable provenance declaration
for each scan attempt. Historical version-one records retain their exact
contract; see the [version-one structural JSON Schema](scan-manifest-v1.schema.json)
and [synthetic example](scan-manifest-v1.example.json).
[ADR-171](adr/ADR-171-establish-offline-scanner-execution-and-prepared-intelligence.md)
introduces version two for corrected offline execution; see the
[version-two structural JSON Schema](scan-manifest-v2.schema.json). Example values
and hashes are fictional, not observations of files or a real scan.

The application-owned identity is deployment, run UUID, project UUID,
scanner instance and generation UUID. A new attempt gets a new generation
UUID; retrying delivery of existing evidence preserves its identity. Run
allocation and collision checking are later coordinated work. UUIDs and
timestamps do not establish stream ordering.

| Member | Meaning |
| --- | --- |
| source | Installation/native ID, namespace, name, branch and exact Git revision |
| plugin | Implementation ID/version, contract version and content digests |
| tool | Actual tool name/version and actual image SHA-256 |
| configuration | Effective configuration identity and SHA-256 |
| execution_identity | Version-two exact numeric scanner uid/gid |
| scope | Include/exclude declarations and expected native analyzer IDs |
| started_at, finished_at | UTC timestamps with six fractional digits |
| execution, outcome | Execution and structured observation status |
| analyzers | Exact expected coverage, findings, support and intelligence versions |
| artifacts | Original relative references and roles |
| inventory | Every declared file and directory, including empty directories |

The containerized MVP requires actual image and configuration digests.
Unknown analyzer, rule or database versions are explicit null values,
not missing members. Version two also requires an
`intelligence_sha256` member on each analyzer row; null means no exact
prepared-intelligence snapshot is bound by that row, while a digest names
the independently selected snapshot record governed by ADR-171. This
field is reserved now so #459 can add prepared Semgrep/Trivy intelligence
without another manifest schema migration. A failed attempt may also record null tool version
and unknown SARIF support for failed/unknown analyzers. Required
provenance must otherwise exist; absent provenance cannot become a
successful or consumable generation. Success and partial follow the
[scanner protocol](observation-protocol.md); a failure without a trustworthy
structured result cannot assert complete or partial analysis. Incomplete
findings counts are null, never inferred zero.

Use original relative paths, no absolute path, empty component, dot,
parent, or backslash. List the complete tree excluding its root. Every
non-root parent directory must be represented. File entries carry size
and SHA-256; directory entries carry null for both. Sort inventory and
artifact arrays by exact path, preserving case and spelling. Analyzers
appear in the exact expected analyzer order. An artifact must name a
file in the inventory; a complete SARIF-supporting analyzer must name
its individual SARIF. Extra files are preserved regardless of role.
No reference authorizes consumption.

```python
from noctis_lorica.scan_manifest import build_manifest, parse_manifest

manifest = build_manifest(trusted_manifest_declaration)
canonical_bytes = manifest.record
digest = manifest.sha256
observed = parse_manifest(canonical_bytes)
```

Version-two execution_identity is durable provenance, not proof that the
container actually ran with that mapping. The original run header and
scan authority bind the same numeric selection before execution; the
runtime separately requires current independent mapping supervision.
The existing version-two scan checkpoint schema is unchanged. Its
prepared manifest digest anchors these version-two provenance bytes, and
terminal checkpoint verification compares execution_identity to the
original run-header scanner configuration.

The pure validator checks decoded consistency and the bounded disclosure
guard, not actual file bytes or trustworthy tool provenance. Optional
known_credentials accepts already-known values from authorized composition;
it never reads credentials from the environment. Unknown secrets cannot
be detected reliably. Protect the manifest and original reports as
sensitive evidence.

Canonical bytes use compact sorted-key ASCII-escaped JSON without newline.
The digest identifies those bytes only. Parsing differently formatted
JSON does not rewrite the original or verify its byte digest. Initial
limits: 16 MiB input and canonical output, 100,000 file/directory or
artifact records per array, 10,000 analyzer or scope entries per array,
and the existing bounded disclosure traversal. Oversize inputs fail
rather than silently truncate. The Python validator additionally enforces
cross-field relationships, path safety, exact order, valid timestamps and
other constraints beyond the structural schema.

Store manifest.json beside, never within, the original megalinter-reports
tree. Actual tree staging, complete inventory verification, atomic
publication, durable allocation and historical inspection are separate
tasks. Checksums detect divergence from recorded values, not trusted
origin or replacement of both records and data. No live scanner is
invoked by the validator or its fixtures.

[ADR-098](adr/ADR-098-establish-descriptor-relative-verbatim-report-staging.md) implements the preceding
[verbatim staging boundary](report-staging.md). Actual inventory hashes
and publication remain separately governed.

## Actual inventory construction and verification

[ADR-115](adr/ADR-115-establish-complete-report-inventory-construction-and-verification.md) defines build_staged_manifest and verify_report_inventory
in noctis_lorica.report_inventory. The builder accepts the exact private
stage, storage identity, independently verified provenance, original scan
request and correlated process-validated response, and current quiescence
guard. It derives coverage and original-root artifact references from the
response, verifies metadata correspondence, and hashes every staged file.
Failure/null preserves unknown coverage. Optional per-analyzer intelligence
is explicitly supplied; no versions are guessed. The returned canonical
manifest bytes are for later sibling placement, not publication.

The verifier requires the actual supplied canonical manifest bytes,
independently selected expected SHA-256, exact generation and storage
identity, optional explicit stage ID, and current quiescence. It independently
hashes the entire tree, re-observes metadata, and compares every row.
Unlisted, missing, unsafe and altered objects fail. No arbitrary path or
latest alias is accepted. Raw report contents remain sensitive, unmodified
and absent from manifest metadata. Known secret values in metadata fail
closed. Successful verification is an observed comparison, not proof
of origin, future integrity, publication or permission to consume.

[ADR-116](adr/ADR-116-establish-bounded-individual-sarif-selection.md) defines the separate [original individual SARIF selector](defectdojo-sarif.md). Selection requires independent publication and current authority; it does not submit or confirm delivery.

[ADR-117](adr/ADR-117-establish-exclusive-atomic-generation-publication.md) defines [exclusive generation publication](generation-publication.md), report-run coordination and explicit non-destructive abandoned stage quarantine. No-replace directory rename support must be qualified on the actual filesystem.

[ADR-118](adr/ADR-118-establish-read-only-historical-generation-inspection.md) exposes [historical generation inspection](generation-inspection.md) with independent identity, guarded provenance and optional independently anchored complete integrity verification. Candidate listing and show do not establish integrity.

[ADR-119](adr/ADR-119-establish-incomplete-scan-diagnostic-preservation.md) permits explicit absent response only for independently established invocation failure. Preserve unknown execution/coverage and actual original inventory; do not fabricate a scanner response or an empty report tree. See [incomplete scan diagnostic preservation](generation-publication.md#incomplete-scan-diagnostic-preservation).
