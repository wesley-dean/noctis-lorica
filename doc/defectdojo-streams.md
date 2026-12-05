# DefectDojo analyzer streams and Test title candidates

[ADR-112](adr/ADR-112-establish-stable-analyzer-stream-identity-and-test-titles.md) defines the pure
StreamKey, megalinter_test_title and validate_megalinter_titles interfaces.
Select the deployment and scanner implementation independently. StreamKey
contains consumer instance, project UUID, configured scanner instance
and exact native analyzer ID; its slot and lock_key agree with the
existing registry and destination-stream coordination contracts.

| Native analyzer ID | Candidate title |
| --- | --- |
| REPOSITORY_SEMGREP | megalinter-semgrep |
| REPOSITORY_TRIVY | megalinter-trivy |
| REPOSITORY_TRIVY_SBOM | megalinter-trivy-sbom |

These examples establish display naming only, not eligibility or
compatibility. The immutable key does not contain a title, run UUID,
configuration digest or source revision. Preserve the exact analyzer
ID and per-generation provenance separately. Distinct configured
scanner instances identify distinct streams.

The candidate removes one leading uppercase ASCII category and
underscore when present, lowercases ASCII and replaces other character
runs with hyphens. Empty or longer-than-128-character candidates fail.
Supply the complete relevant MegaLinter stream inventory (including
historical and other configured instances) to the local collision
checker. Repeated exact keys collapse; distinct keys sharing a
candidate in a consumer/project context fail closed. Do not suffix
automatically, normalize identity, or infer ownership from a title.

The pure helper cannot establish inventory completeness, remote
occupancy, provider title collation, legacy or other implementation
labels, or durable title reservations. Native Test lookup and binding,
current authority and coordination remain separately governed work.
