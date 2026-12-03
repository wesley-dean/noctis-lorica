# ADR-045: Establish Scanner and Consumer Capability Contracts

Date: 2026-12-03

## Status

Accepted

## Context

ADR-011 establishes generic scanner and consumer capability boundaries.
ADR-019 requires trusted preservation of the entire scanner output tree
without transforming or filtering it. ADR-020 requires immutable generations
and provenance; ADR-027 requires persistent destination associations and
reconciliation of indeterminate mutations. ADR-032 distinguishes analyzer
coverage from execution and security posture. ADR-043 establishes the common
executable envelope, and ADR-044 defines exact source revision identity.
Task #102 specifies and validates the observation and consumption payloads
before actual process invocation, storage, scanner or consumer adapters.

## Decision Drivers

- Preserve explicit analyzer coverage and independent useful observations.
- Distinguish verified complete zero findings from unknown or failed analysis.
- Separate scanner-produced output references from trusted preservation and
  artifact selection.
- Correlate consumption to immutable evidence, stream and destination identity.
- Represent ambiguous remote effects without inventing successful imports.
- Allow a later source-dependent consumer without implementing retention
  or claiming support for that consumer.

## Decision

### Common identity and capabilities

Use the ADR-043 envelope and exact operation names `scan`, `consume_sarif`,
and `consume_sarif_with_source` as corresponding manifest capability tokens.
The common instance ID identifies the configured scanner or destination
consumer instance. The scanner instance ID in a consumption request identifies
the originating configured scanner, not the destination. These fields are
references, not grants of authority. Registry selection, scope authorization,
credential injection and operation execution remain independently governed.

The shared operation identity contains the application-owned project UUID,
a distinct immutable generation UUID, and the exact source revision in the
ADR-044 algorithm/object-ID representation. Require canonical lower-case
hyphenated non-nil UUID strings; generation allocation and collision handling
are application responsibilities. Native analyzer IDs are opaque bounded
strings, preserved exactly, including case; never use a slug as their identity.
Scanner instance plus native analyzer ID identifies the scanner stream within
the project. Destination-native IDs are opaque strings scoped to the consumer
instance and the applicable project/context/stream association.

### Scanner operation

The caller provides the shared identity, a source workspace at the exact
revision, a separate output root, an effective configuration SHA-256 digest,
and a nonempty explicit expected analyzer list. The latter is established
from authorized effective configuration and the supported analyzer inventory
before execution, including known policy exclusions. Reject duplicates.
This contract does not resolve the scanner configuration or infer the list
from whatever output appears. If expected coverage cannot be established,
fail explicitly rather than claim successful empty coverage.

For success or partial outcome, echo the shared identity, output root and
configuration digest. Report actual tool name/version and image digest
(or null for non-containerized execution), normalized execution status
(completed or failed), analyzer records and artifact references. For the
containerized MVP the actual image digest is required by ADR-020; the generic
wire shape alone cannot prove container provenance. The adapter must
interpret actual tool behavior, including findings-related exit statuses,
rather than equating nonzero tool exit with operational failure.

Require exactly one coverage record for every expected analyzer. Its status
is complete, excluded, inapplicable, partial, failed or unknown, with the
corresponding fixed reason category documented in the specification.
A complete observation has a nonnegative integer findings count, including
zero. All other states have a null count, not a claimed zero; available
partial evidence remains available for later independent interpretation.
Record known SARIF support explicitly. Do not fabricate a support value or
other required metadata; if trustworthy evidence cannot be represented,
report failure. Excluded and inapplicable states must reflect actual
operator policy or established inapplicability, not a failed analyzer.

Success requires completed execution and only complete, excluded or
inapplicable coverage. Partial requires an incomplete execution or coverage
state and retains structured evidence that can be independently validated.
The common failure response supplies no result; the known caller-allocated
output root may still contain diagnostic evidence requiring trusted inspection.
A complete observation with findings is not an operational failure.
Even a complete declared observation does not prove actual coverage.

Artifact references use original relative paths beneath the output root,
a role and optional native analyzer ID. Roles distinguish individual SARIF,
aggregate SARIF, auxiliary and diagnostic files. Require unique paths and
at most one individual SARIF per analyzer in this initial contract;
individual SARIF must refer to a known SARIF-supporting analyzer, and a
complete SARIF-supporting analyzer must identify its individual report.
Aggregate SARIF is not attributed to an individual analyzer. Incomplete
analyzer output may be retained but is not automatically eligible to import.
The reference array is not the complete tree inventory. Trusted preservation
still copies and validates the entire output directory, including unlisted
files, and records actual checksums in a separate immutable manifest.
Never delete, rename or filter original evidence during selection.

### Consumer operation

Version one consumes one independently validated individual analyzer SARIF
artifact per invocation. The caller selects an appropriate artifact from the
published generation and supplies shared identity, scanner instance, native
analyzer ID, a read-only published artifact root and the relative artifact
path, SHA-256 and role. Aggregate SARIF, auxiliary files and diagnostics are
not eligible for these operations. The caller must verify generation
publication, actual artifact integrity and containment, coverage evidence,
parser support, current authorization, freshness and compatible destination
scope. The consumer must verify the selected artifact and destination
associations; shape validation cannot establish any of these facts.

Supply destination bindings with generic project, context and stream native
IDs (for DD, Product, Engagement and Test). Null permits initial provision
or explicit adoption under ADR-027, not arbitrary name-based association.
A known context requires a known project; a known stream requires both
parents. Do not silently replace existing IDs or recreate missing bound
objects. Existing IDs must match confirmed results. Persist associations
only after confirmed remote evidence, using the separately governed
application registry and checkpoint boundaries.

The ordinary consume_sarif operation requires a null source workspace;
the source-requiring capability requires a caller-provided absolute
workspace independently verified at the exact source revision. This
expresses a requirement, not an implementation of a deferred integration
or guaranteed historical source availability. Do not fetch or retain source
merely because this operation exists. If required source is unavailable,
fail rather than substitute a moving revision.

Success echoes the shared identity, scanner and analyzer identity and
artifact reference, reports confirmed status and all three confirmed
native bindings. Partial reports indeterminate status with null bindings
and nonempty common errors: an operation may have affected remote state
without trustworthy confirmation. Do not advance consumption checkpoints,
infer findings closure, persist new associations or blindly retry; reconcile
the remote outcome first. Failure has null result and represents a known
unsuccessful operation, not proof that a mutation was rolled back.
Any transport, timeout, protocol or other failure after a possibly mutating
request must be treated conservatively as indeterminate unless no effect
is independently established. Retryable flags do not authorize replay.
Disable automatic finding closure initially, as required by ADR-027.

### Validation and trust boundaries

All operation payloads have exact required member sets. The
[protocol specification](../observation-protocol.md) and
[example pairs](../observation-protocol-v1.example.json) define their
version-one shapes. Pure standard-library parsers reuse ADR-043 raw JSON,
correlation, outcome and error rules and reject inconsistent identities,
coverage, artifact roles and destination bindings. The common schemas remain
applicable; these field tables and validators specify the capability layer.
No separate operation JSON Schema or new runtime dependency is introduced.

Paths are lexical POSIX references, with no empty, dot, parent or backslash
components. Absolute workspaces must not be root; source and scan output
roots must not overlap lexically. Actual filesystem isolation, mounts,
symlink safety, source identity, trusted preservation, file hashes and
read-only access require separate checks. No credential values belong in
the envelope, paths or diagnostics; separately scoped environment injection
is mandatory. A syntactically correct declaration is not evidence of safe
execution, actual coverage, correct remote state or secret absence.

## Considered Alternatives

- Deriving expected analyzers from observed files was rejected because
  missing reports would silently disappear from coverage.
- Treating all unknown counts as zero would imply unsupported remediation.
  Explicit null counts and separate statuses preserve uncertainty.
- Passing the entire tree to a consumer as an undifferentiated report
  was rejected because aggregate and auxiliary outputs are not independent
  streams. Preserve the full tree and select validated individual evidence.
- Returning a success on HTTP acceptance alone or retrying ambiguous
  mutations would obscure remote state and risk duplicate objects.
- Using DD-specific field names or implementing future source-dependent
  integrations now would couple the core to product details or introduce
  deferred behavior. Generic scoped bindings and a source-requirement
  capability retain the current extension boundary.
- Treating lexical path validation as filesystem protection would exceed
  the guarantees of a pure data validator.

## Consequences

Plugin developers have explicit scanner and SARIF consumer contracts,
including complete empty observations, incomplete coverage, exact artifact
identity and indeterminate consumption. The initial single individual report
per analyzer and single artifact per invocation are conservative compatibility
choices. A scanner with dynamically unknown coverage or multiple report streams
per native analyzer requires explicit future design review rather than silent
aggregation. Actual adapters must demonstrate conformance to these choices.

## Compatibility and Migration

This is the first scanner/consumer payload contract. Common envelopes,
manifest, forge contracts, discovery, registry and CLI inventory remain
unchanged. No actual MegaLinter, DefectDojo, SonarQube or historical-source
compatibility is claimed. Incompatible field or role changes require reviewed
versioning. No operational invocation, storage or remote mutation is added.

## Open Questions and Follow-Ups

Implement actual scanner configuration/coverage discovery, trusted generation
publication, validated artifact selection, destination reconciliation and
controlled integration evidence in their assigned tasks. Task #103 remains
blocked by Feature 3 task #115. This task does not implement or bypass it;
synthetic executable conformance remains separate.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
