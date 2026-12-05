# ADR-116: Establish Bounded Individual SARIF Selection

Date: 2026-12-04

## Status

Accepted

## Context

Task #175 connects ADR-106 scanner classification, ADR-115 complete
inventory verification and ADR-107 bounded DefectDojo parser evidence.
ADR-019 retains original aggregate and auxiliary outputs, while ADR-027
limits consumption to individual independent analyzer observations.
ADR-114 requires verified immutable original bytes for later multipart
transport. Atomic publication and historical retrieval remain separate.

## Decision Drivers

- Preserve original bytes and exact generation and analyzer identity.
- Distinguish complete empty evidence from missing or incomplete output.
- Exclude aggregate, auxiliary, unsupported and inconsistent reports.
- Avoid path-based reopening between selection and later transport.
- Do not infer universal parser compatibility from limited controls.

## Decision

Expose a read-only select_individual_sarif operation for one exact
independently selected native analyzer and published generation. Require
trusted composition to independently establish current destination
authority, installed DefectDojo version, selected MegaLinter implementation,
actual image/configuration/source provenance, immutable publication,
protected ancestry and coordination. The current publication/authority
guard is independently bound to the selected generation and stream.
The guard is checked before and after selection. A verified hash or
generation-shaped directory alone does not establish publication.
Do not accept private stages, latest aliases or arbitrary paths.

Require version 3.5.400 and the observed MegaLinter v10.2.0 report
identity under ADR-106. Admit only REPOSITORY_SEMGREP 1.182.1 and
REPOSITORY_TRIVY 0.76.1 candidate identities. Independently validate
actual source, image and configuration provenance; the reported version
and native report structure do not authenticate scanner origin. A
manifest may omit unavailable analyzer version metadata, but any
declared version must agree with the observed candidate.

Require independently obtained exact canonical manifest bytes and
expected SHA-256, and use ADR-115 to verify the entire selected
generation. Require success or partial structured outcome and exact
complete, SARIF-supporting analyzer coverage. Do not infer failure or
success for other analyzers from the selected stream. A failed outer
execution can retain a complete independently corroborated stream in a
partial observation; absent, failed or unknown coverage cannot be
substituted by an empty report.

Require the single individual_sarif reference to be exactly
sarif/<native analyzer ID>.sarif. Do not discover candidate artifacts
by glob, extension, title or filename alone. The manifest must record a
regular file with positive size at most the existing 16 MiB SARIF
bound and exact digest. The root aggregate and auxiliary JSON and
other files remain preserved but never selected. Other structural
candidate names, including Trivy SBOM, are unsupported.

Re-observe native coverage under ADR-106 for the selected analyzer.
Require exact complete status and matching findings count. Use protected
descriptor-relative no-follow reads, same-device checks, single-link
regular files, before/after metadata comparisons and exact size and
digest comparison of the bounded original bytes. Recheck the complete
inventory after the selected read, so changes to corroborating evidence
also block selection. Caller-established quiescence remains necessary;
these observations cannot defeat a hostile writer, same-device bind
mount or subsequent replacement.

Recheck the bounded strict SARIF 2.1.0 single-run envelope, exact native
driver and analyzer attribution/version, invocation semantics and
explicit results count using ADR-106. Empty Semgrep and Trivy and
positive Trivy vulnerability observations are candidate shapes from
POC C. Positive Semgrep remains unsupported. For positive Trivy require
the observed CVE warning shape, corresponding rule ID/index, nonempty
message, single physical location with artifact URI/base ID and integer
region coordinates. Never open, resolve, or alter report-supplied URIs.
These checks are a conservative candidate shape, not full SARIF schema
validation or proof every matching report will import. Actual remote
completion remains independently verified under ADR-107.

Return an immutable SelectedSarif carrying exact original bytes,
generation, manifest digest, analyzer ID, report-root relative path,
artifact digest, source revision algorithm/object ID, observed parser
label and findings count. The result is sensitive trusted-process
evidence; do not log bytes, errors, filenames or finding text. Direct
construction is not proof of selection. Later delivery independently
checks current authorization, scope, freshness, intended attempt and
exact bytes/digest; no path reopening or transformation is required.
Selection alone cannot authorize mutation or advance delivery state.
Fail with a fixed diagnostic on rejected, absent, inconsistent or
unsupported evidence. Do not modify, repair or remove original files.

## Considered Alternatives

- Enumerate every .sarif filename: rejected because filenames do not
  establish analyzer attribution, coverage or parser compatibility.
- Pass a verified path to a later uploader: rejected because reopening
  introduces another unverified byte-selection boundary.
- Use only manifest hashes: rejected because integrity does not
  independently establish parser semantics or truthful coverage.
- Require the entire scan to succeed: rejected because independently
  complete streams can survive localized failures under ADR-106.
- Transform reports or resolve their location URIs: rejected because
  the consumer contract requires exact original bytes.

## Consequences

Later transport can use bounded original bytes with immutable
provenance and a narrow parser candidate. Full-tree verification
before and after selection adds I/O, with no new aggregate quota or
filesystem deadline. Selection is per stream and does not establish
production compatibility, publication, authorization or delivery.
Offline tests use the existing checksummed empirical controls plus
explicit synthetic provenance and negative fixtures. The older
eleven-candidate tree is not present in the current repository
fixture directory; exercise eleven structural names using two
original reports and nine synthetic additions, not as a claim
that the older tree or all eleven parsers were qualified.

## Compatibility and Migration

No existing manifest, wire, registry, checkpoint or storage schema
changes. The adapter-local selector supports only the bounded initial
version/report candidates; other versions and signatures require
reviewed evidence. No runtime dependency, API request, publication,
CLI or automatic delivery is introduced.

## Related Decisions

- [ADR-019](ADR-019-preserve-complete-scanner-output-directories-verbatim.md)
- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-027](ADR-027-establish-persistent-defectdojo-product-engagement-and-test-associations.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-106](ADR-106-establish-empirical-megalinter-coverage-classification.md)
- [ADR-107](ADR-107-establish-empirical-defectdojo-identity-and-completion-contract.md)
- [ADR-114](ADR-114-select-scoped-native-defectdojo-multipart-transport.md)
- [ADR-115](ADR-115-establish-complete-report-inventory-construction-and-verification.md)
