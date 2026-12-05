# ADR-106: Establish Empirical MegaLinter Coverage Classification

Date: 2026-12-04

## Status

Accepted

## Context

Task #162 implements the analyzer observation contract following POC B
(#161). The five original archives and their recorded provenance are in
[the empirical fixture directory](../../tests/fixtures/empirical/megalinter/README.md).
ADR-032 and ADR-045 distinguish complete, partial, failed and unknown
coverage. ADR-097 deliberately returned failure/null pending this evidence.
The operator controls establish specific native signatures, not qualification
of the reference adapter's container isolation or actual historical exit codes.

## Decision Drivers

- Require independent corroboration of native analyzer observations.
- Preserve useful complete streams during localized failures.
- Reject unsupported identities and ambiguous or unsafe evidence.
- Keep classification distinct from preservation, publication and consumption.

## Decision

Interpret only the reported MegaLinter v10.2.0 image revision
f2fe8c1cba37091848df3e524066c8c23ef353ed, REPOSITORY_SEMGREP 1.182.1
and REPOSITORY_TRIVY 0.76.1. These are the observed native report
identities, not independent authentication of scanner content. The runtime
still verifies the selected repository digest and local image ID under
ADR-096 and ADR-097. Do not substitute a declared OCI label for actual
reported version. If the expected inventory contains an analyzer whose
SARIF support cannot be established, or required version metadata cannot
be represented, return failure/null rather than fabricate Boolean support.
Do not derive expected coverage from generated filenames.

Refine only the ADR-097 post-execution boundary. Write the original raw
evidence before classification. Require observed exit, confirmed exact-ID
removal, no outer timeout, unchanged central YAML and present report root.
Leave all runtime arguments, identity checks, mounts, cleanup and evidence
publication unchanged. Never inspect native report content after uncertain
cleanup. Independent caller-side quiescence verification remains required.

Read only adapter-owned fixed paths using no-follow descriptor-relative
operations, single-link regular files, same-device checks and before/after
metadata comparisons. Limit each native log to four MiB and each individual
SARIF to sixteen MiB. Do not follow arbitrary paths contained in reports.
Unsafe selected filesystem evidence fails classification. These checks
detect observed unsafe objects or changes, not hostile changes restored
between observations, same-device mounts or blocked filesystem operations.
The caller retains exclusive workspace and quiescence responsibilities.
Original bytes and paths are unchanged; no tree publication occurs.

Require corroborated project-mode main-log summary, exact native identity
and version, native log status and generated individual SARIF attribution.
Strip observed ANSI color markers only for interpretation. A supported
SARIF envelope has one attributable SARIF 2.1.0 run and explicit results
array. Reject duplicate JSON members and inconsistent metadata. Require
the observed Semgrep successful invocation; Trivy's observed format
omits invocation metadata. An observed successful native status and empty
results support complete-zero classification; this is a bounded observation
of reported analysis, not proof of applicability or universal absence of
vulnerabilities. The observed Trivy warning signature with one nonblocking
error, corroborating warning counts and matching CVE identities supports
complete positive findings. Count SARIF results rather than linter errors.
Other positive-result signatures are not qualified.

Corroborated Semgrep invalid-option or killed-on-timeout diagnostics with
missing individual SARIF establish failed coverage. Missing SARIF without
that evidence is unknown. Present but inconsistent or unsupported report
semantics are partial. Skipped output cannot establish operator policy
exclusion or native inapplicability; no such inference is made. The existing
contract permits independently established exclusions and inapplicability,
but these controls and request fields do not establish them. All incomplete
coverage counts are null. Malformed local analyzer content does not erase
independently corroborated streams.

Report completed execution only with zero observed outer exit and one
recognized successful overall summary. Nonzero outer exit remains failed
execution because POC B supplied no numeric exit statuses; do not infer a
findings-related outer exit. Retain corroborated analyzer declarations
independently. Return success/zero only with completed execution and all
expected analyzer observations complete. Otherwise return partial/one
when required metadata is available; failure/null/one when it is not.
Use existing ADR-045 fields and fixed diagnostics.

Return individual SARIF references only for complete classified streams,
relative to the caller output root, with original native analyzer identity.
Aggregate SARIF is never a candidate; its contents and other original
evidence remain untouched for ADR-098 preservation. A candidate is not
validated parser compatibility, trusted artifact integrity or authorization
to consume. No finding closure, delivery or durable manifest is performed.

## Considered Alternatives

- Treat outer exit or successful overall summary as proof of complete
  coverage: rejected by both controlled Semgrep failure experiments.
- Treat every warning as failure or every SARIF file as success: rejected
  by the Trivy findings control and the need for corroborating evidence.
- Generalize by analyzer name, major version or file extension: rejected
  because unsupported native semantics can silently erase coverage gaps.
- Infer exclusion or inapplicability from a skip: rejected because the
  request and controls cannot independently establish that distinction.

## Consequences

The reference executable can emit bounded coverage declarations and retain
independently useful streams. Conservative unsupported or contradictory
evidence may prevent otherwise useful results from being classified.
Classification adds bounded local file reads and parsing after raw execution;
the existing outer supervisor budget remains applicable and is not a
guarantee against blocked filesystem calls. The regression suite uses
checksum-verified original archives and synthetic mutations and Docker
responses; it does not execute MegaLinter or validate DefectDojo imports.

## Compatibility and Migration

No wire schema, configuration, dependency or persistent state change.
Previously unconditional failure/null responses can now be structured
success or partial when the bounded evidence supports them. Unsupported
analyzer inventories remain failure/null. No compatibility claim is made
for other versions, positive Semgrep signatures, different Trivy findings
formats, other analyzers, central policy enforcement, or live execution.

## Open Questions and Follow-Ups

- Qualify additional analyzer signatures and actual outer exit behavior
  under separately authorized controlled execution.
- Establish independent applicability and exclusion evidence before
  classifying those outcomes.
- POC C remains subject to disposable DefectDojo authorization.
- Trusted generation inventory, publication, selection and orchestration
  remain separate approved tasks.

## Related Decisions

- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-032](ADR-032-distinguish-complete-partial-and-failed-security-observations.md)
- [ADR-033](ADR-033-separate-operational-execution-status-from-security-posture.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-095](ADR-095-establish-megalinter-instance-configuration-and-central-yaml.md)
- [ADR-096](ADR-096-establish-megalinter-runtime-image-and-yaml-identity.md)
- [ADR-097](ADR-097-establish-raw-megalinter-executable-boundary.md)
- [ADR-098](ADR-098-establish-descriptor-relative-verbatim-report-staging.md)
- [ADR-099](ADR-099-establish-bounded-local-scan-worker-admission.md)
