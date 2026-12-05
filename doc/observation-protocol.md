# Scanner and consumer capability protocol, version 1

[ADR-045](adr/ADR-045-establish-scanner-and-consumer-capability-contracts.md) governs these operations within the
[common executable protocol](plugin-protocol.md).
The [synthetic request/response pairs](observation-protocol-v1.example.json)
are fixtures, not observed execution. All fields below are required;
operation-specific member sets are closed. Common configuration remains
integration-specific, validated and nonsecret.

## Shared identity

All parameters and non-failure results include:

| Field | Meaning |
| --- | --- |
| project_id | Application-owned project UUID |
| generation_id | Immutable scan generation UUID |
| revision | Exact Git revision, algorithm and oid as in ADR-044 |

UUIDs are canonical lower-case hyphenated non-nil strings. The revision
has algorithm sha1 or sha256 and the full lower-case nonzero hexadecimal
object ID (40 or 64 characters). All three fields must match the request.
Instance IDs identify configured instances under ADR-041. Native analyzer
and destination IDs are opaque strings: preserve case and exact values.
They are not display slugs or globally scoped native identifiers.

## Scanner: scan

Additional request parameters:

| Field | Meaning |
| --- | --- |
| source_workspace | Caller-allocated absolute verified source path |
| output_root | Separate caller-allocated absolute output path |
| configuration_digest | Effective configuration SHA-256, 64 lower-case hex digits |
| expected_analyzers | Nonempty array of unique opaque native analyzer IDs |

The caller establishes expected coverage from authorized effective
configuration and known supported analyzers, not discovered output files.
The workspace and output root must not overlap. Actual filesystem and
revision verification are separate obligations.

Success and partial results add:

| Field | Meaning |
| --- | --- |
| output_root | Exact echoed output root |
| configuration_digest | Exact echoed effective configuration digest |
| tool | Object with name, version, image_digest |
| execution | completed or failed, interpreted by the scanner adapter |
| analyzers | Exactly one coverage record per expected analyzer |
| artifacts | Array of original relative artifact references |

Tool name and version are nonempty metadata; image_digest is a SHA-256
hex string or null for a non-containerized tool. For the containerized MVP
the actual image digest is required by ADR-020. Execution describes the
normalized tool execution result, not security findings.

Each analyzer record has analyzer_id, status, reason, findings_count, and
sarif_supported (Boolean). The permitted status, reason and count combinations
are:

| Status | Reason | Count |
| --- | --- | --- |
| complete | null | Nonnegative integer |
| excluded | policy_exclusion | null |
| inapplicable | not_applicable | null |
| partial | incomplete | null |
| failed | execution_failed | null |
| unknown | missing_evidence | null |

Use zero only for a validated complete observation with zero findings.
Do not fabricate required evidence or SARIF support. Expected exclusions
and inapplicability must be independently established. Success requires
completed execution and only complete, excluded or inapplicable coverage.
Partial requires incomplete execution or coverage. Failure has null result;
the caller may inspect available diagnostic output separately.

Artifact references have exactly path, role and analyzer_id (opaque ID or
null). Paths are unique original paths relative to output_root. Roles are
individual_sarif, aggregate_sarif, auxiliary, and diagnostic. Individual
SARIF refers to a known SARIF-supporting analyzer, at most one per analyzer;
a complete SARIF-supporting analyzer requires its individual reference.
Aggregate SARIF has no analyzer ID. Other non-null analyzer IDs must refer
to known records. A reference is not proof of file existence or validity.
The entire tree, including unlisted files, is preserved separately by
trusted publication. Selection does not alter the tree.

## Consumer: consume_sarif and consume_sarif_with_source

Additional request parameters:

| Field | Meaning |
| --- | --- |
| scanner_instance_id | Configured originating scanner instance |
| analyzer_id | Opaque originating native analyzer ID |
| artifact_root | Absolute read-only published tree root |
| artifact | Object with path, sha256 and role |
| bindings | Object with project, context and stream native IDs or null |
| source_workspace | Null for consume_sarif; absolute path for source-requiring operation |

The common instance_id is the destination consumer. Artifact path is original
relative path; sha256 is 64 lower-case hex digits; role must be
individual_sarif. Aggregate and auxiliary reports are not eligible.
The caller selects independently validated compatible evidence and verifies
the published generation, actual artifact digest, coverage, scope and
freshness. The consumer verifies artifact and destination evidence before
confirming a result. For the source-requiring operation, the caller provides
a verified workspace at revision; no retention or source acquisition is
implied. Do not request source for ordinary SARIF consumption.

Bindings correspond generically to project/context/stream (DD Product,
Engagement and Test). Native IDs are opaque nonempty strings, scoped to
the destination. A context requires a project; a stream requires both.
Null entries allow governed provisioning or explicit adoption, not
unrelated name-based reassignment.

Success and partial results add scanner_instance_id, analyzer_id, artifact
(all exact echoes), status and bindings. Success has status confirmed and
all three native binding IDs, preserving existing non-null IDs exactly.
Partial has status indeterminate and null bindings with nonempty common
errors. Do not checkpoint success or blindly retry indeterminate mutations.
Failure has null result. If an attempt may have changed remote state,
even a transport failure or malformed reply requires reconciliation before
replay unless no effect is independently established. No automatic finding
closure or inference of remediation is permitted.

## Lexical and trust boundaries

Instance IDs follow ADR-039 (1–128 lower-case ASCII identifier characters).
Other metadata strings are 1–1,024 characters, without leading/trailing
whitespace or Unicode General Category C characters. Paths are at most 4,096
characters and use POSIX components without empty, dot, parent or backslash
components. Absolute paths cannot be root. These checks do not establish
actual filesystem containment, symlink safety, mounts, permissions or
read-only access. All digests and identities must be independently verified.
Credentials must be provided separately, not embedded in payloads or logs.

## Offline verification

```python
from noctis_lorica.observation_protocol import (
    parse_observation_request,
    parse_observation_response,
)

request = parse_observation_request(request_bytes)
response = parse_observation_response(response_bytes, request=request_bytes)
```

The pure validators reuse the common raw JSON and correlation rules.
They do not execute tools, inspect files, confirm remote effects or establish
authorization. Run `python -I -B tests/run_tests.py` for synthetic contract
tests. Actual integrations and executable conformance remain separate.

## Reference scanner raw execution

[ADR-097](adr/ADR-097-establish-raw-megalinter-executable-boundary.md) defines the
[reference MegaLinter executable](megalinter-scanner.md).
[ADR-106](adr/ADR-106-establish-empirical-megalinter-coverage-classification.md) adds bounded empirical classification after protected
raw execution evidence and confirmed cleanup. No normalized coverage is
asserted from a raw process exit alone. Unsupported required metadata
retains failure/null semantics; complete candidates still require
independent preservation and consumer validation.
