# Prepared intelligence reference selection

[ADR-172](adr/ADR-172-bind-prepared-intelligence-references-to-independent-scan-intent.md) defines the selection layer for ADR-171.
This is nonsecret operator configuration and separately issued authority,
not an authorization or successful scan on its own.

The optional operator-owned scanner configuration field
`prepared_intelligence` has this closed decoded shape:

~~~json
{
  "schema_version": 1,
  "minimum_free_bytes": 1048576,
  "analyzers": {
    "REPOSITORY_TRIVY": {
      "root": "/srv/intelligence/trivy-20261205",
      "record_path": "/srv/intelligence-records/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.json",
      "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "expected": {
        "snapshot_id": "trivy-20261205",
        "analyzer_id": "REPOSITORY_TRIVY",
        "analyzer_version": "0.76.1",
        "local_image_id": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        "inputs": {
          "db": {
            "schema": "trivy-db-v2",
            "max_age_seconds": 86400
          }
        }
      }
    }
  }
}
~~~

All values are fictional. The digest is over the exact canonical
[prepared record](prepared-intelligence.md), not the YAML checksum,
a database file or the compact selection itself. The record basename
must be the exact nonzero lowercase digest followed by .json. Select
the absolute canonical snapshot root and record path independently.
Every root and record must be disjoint from every other selected path,
persistent storage, scratch workspaces and the applicable protected
runtime exclusions. Independently establish actual disjointness,
including mount aliases. The compact canonical selection is at most
64 KiB and minimum_free_bytes is an exact positive integer at most
2^53-1; the capacity is checked separately by the preparation adapter.

The analyzer map is nonempty and limited to the following reference
identities and exact compatible native roles:

| Analyzer | Version | Role schema |
| --- | --- | --- |
| REPOSITORY_SEMGREP | 1.182.1 | rules: semgrep-yaml-v1 |
| REPOSITORY_TRIVY | 0.76.1 | db: trivy-db-v2; optional java-db: trivy-java-db-v1 |

Choose independently appropriate positive maximum ages no greater than
366 days. Require the complete analyzer membership to match the
original required coverage for each selected executable project.
Every expected local_image_id must match that project's independently
selected local image. Configuration requires the reference security
image repository and explicit non-root numeric identity. No arbitrary
native arguments, new analyzers or acquisition are introduced.

The original header retains this complete configuration. Independently
issued scan authority version two repeats it exactly, including the
separately retained record identity and policy; the existing derived
rescan selection projection pins all of those members. The request
already includes the exact original policy. Do not embed the full
record, which may exceed the common 1 MiB wire limit.

## Protected retention and verification

The operator retains the canonical metadata record under its exact
digest-named path independently of the scanner, before original run
reservation. Retain these records and their exact association with
original intent even when scanning fails before publication. Protect
ancestry, actual ownership, write exclusion, capacity and backups;
retain the actual selected snapshot bytes as required for admitted
original work and recovery under ADR-171. No automated retention or
garbage collection is provided.

The protected local metadata reader checks no-follow descriptor
ancestry, regular single-link file, mode/owner, mount identity,
bounded complete bytes, stable local metadata and exact digest.
It does not authenticate a provider or establish continuous writer
exclusion. Current scan admission also compares exact expected
identity, role schemas and independently selected maximum ages with
actual canonical metadata and the independently maintained UTC clock.
The historical configuration parser is pure, and retained metadata
audit does not apply current freshness.

The new profile cannot launch through the existing raw executable or
managed runtime. Task #472 must connect the exact references to actual
current independent supervision, tree verification and the dormant
offline adapter. Task #468 must bind trusted actual evidence to
manifest/checkpoint verification and activate the managed path.
Live native qualification remains #459. Do not use synthetic fixture
metadata as actual Semgrep or Trivy intelligence.
