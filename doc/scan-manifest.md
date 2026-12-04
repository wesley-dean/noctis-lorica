# Scan generation manifest, version 1

[ADR-090](adr/ADR-090-establish-version-one-scan-generation-manifest.md) defines a separate immutable provenance declaration
for each scan attempt. See the [structural JSON Schema](scan-manifest-v1.schema.json)
and [synthetic example](scan-manifest-v1.example.json). Example values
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
| scope | Include/exclude declarations and expected native analyzer IDs |
| started_at, finished_at | UTC timestamps with six fractional digits |
| execution, outcome | Execution and structured observation status |
| analyzers | Exact expected coverage, findings, support and intelligence versions |
| artifacts | Original relative references and roles |
| inventory | Every declared file and directory, including empty directories |

The containerized MVP requires actual image and configuration digests.
Unknown analyzer, rule or database versions are explicit null values,
not missing members. A failed attempt may also record null tool version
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
