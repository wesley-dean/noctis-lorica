# MegaLinter empirical evidence (POC B)

Task [#161](https://github.com/wesley-dean/noctis-lorica/issues/161) is closed.  This record preserves observations from three operator-supplied
report archives received on 2026-12-04, not tests executed by the agent.
See [ADR-032](../../../../doc/adr/ADR-032-distinguish-complete-partial-and-failed-security-observations.md),
ADR-035 and ADR-036.  No classifier or new architectural contract is introduced.

## Original evidence

The operator committed the three unchanged archives next to this README
at commit `017bd0bc0873d17789c43c7b568d38e33f56fef0`.  Verify SHA-256
against SHA256SUMS before use.  The archive names identify the intended
source repositories under the wesley-dean GitHub account:

- noctis-lorica-test-repo-empty: README-only control.
- noctis-lorica-test-repo-clean: benign Bash control.
- noctis-lorica-test-repo-findings: Python import and intentionally vulnerable
  requests 2.31.0 dependency.

Source descriptions are operator context, not independently established
scanned commit identities.  Archive members are evidence, not executable
test inputs; do not install the intentionally vulnerable dependency.
The operator reports verifying SHA256SUMS before committing.  Independent
local SHA-256 and Git blob hash calculations on the uploaded archives
matched the checksum manifest and the GitHub directory entries at the
operator commit.  This establishes byte identity with the supplied archives;
no additional disclosure review is claimed.

All three archives were readable locally and contained the original
megalinter-reports directory with eight regular files: aggregate SARIF,
two individual SARIF files, main log, two analyzer logs, IDE-config.txt
and IDE-config/.vscode/extensions.json.  The individual filenames are
REPOSITORY_SEMGREP.sarif and REPOSITORY_TRIVY.sarif under sarif/.
The aggregate is megalinter-report.sarif.  These observations establish
the supplied archive contents, not completeness of an independent scan.

## Observed identities

The main logs declare MegaLinter v10.2.0, image revision
f2fe8c1cba37091848df3e524066c8c23ef353ed and image creation date
2026-10-31T20:04:01Z.  The individual reports declare SARIF 2.1.0,
Semgrep 1.182.1 and Trivy 0.76.1.  These are reported metadata,
not independently verified image digests or execution dates.

## Operator-supplied execution provenance

The operator added the original [configuration](.mega-linter.yml) and
[runner](run_containerized_megalinter.bash) at commit
`c98cbb48025e2226dd18092a8b319bf9a1ba82e2`.
The exact configuration bytes have SHA-256:

```text
adcfd945c0a60247502310ac074574f79f413bcd8c7218daf635b9f5cfe57118
```

The runner defaults to ghcr.io/oxsecurity/megalinter-security:v10.2.0
and permits an environment override.  The operator supplied the
following local Docker image inventory entry for that tag:

```text
sha256:5e2a790018a560430fcc36ab367f87a99f8e9f9a1f0af968aa9bb6db944fdf1f
```

This records the operator-reported repository digest, not independent
verification of the historical container image ID or per-run digest.
The inventory also reported the short image ID 5e2a790018a5.
The image selector, image revision and repository digest are distinct
provenance fields.

The YAML explicitly enables only REPOSITORY_SEMGREP and
REPOSITORY_TRIVY, enables SARIF_REPORTER and CLEAR_REPORT_FOLDER, sets
DISABLE_ERRORS true and VALIDATE_ALL_CODEBASE false, honors Git-ignored
files and excludes report, megalinter-reports, .git, site and tests.
Other skipped linters are therefore not evidence of native
inapplicability.  The observed Trivy warning and ignored error must
be interpreted in this configured nonblocking context.

The original runner mounts the current directory at /tmp/lint, selects
/entrypoint.sh, requests automatic container removal and pipes Docker
stdout through sed to rewrite path text.  It does not set pipefail or
capture PIPESTATUS; the pipeline status cannot establish Docker's exit
status.  It does not enforce the ADR-097 read-only source, network,
resource, or cleanup boundaries.  These are operator-run empirical
observations, not qualification of the Noctis adapter.

Main log archive-member modification times in UTC are 2026-12-05
00:08:15 (empty), 00:16:47 (findings), and 00:19:13 (clean), consistent
with the reported local execution date of December 4.  These are
file metadata, not independently recorded scan start/end times.

## Observations

| Control | Semgrep results | Trivy results | Trivy log suffix |
| --- | ---: | ---: | --- |
| Empty | 0 | 0 | SUCCESS |
| Clean | 0 | 0 | SUCCESS |
| Findings | 0 | 3 | WARNING |

Both analyzers ran in project CLI lint mode in every main log.
The zero changed-file count describes MegaLinter file discovery, not
the project analyzers' scope.  Native exclusions and applicability
still matter.  The Trivy command explicitly uses fs, vuln and
misconfig scanners, exit-code 1, SARIF output, and excludes .git and
megalinter-reports directories.  The full Semgrep command is truncated
in the main log.  The remaining analyzers were listed as skipped;
the reason for each skip is not independently established.

All three individual Semgrep reports have identical SHA-256
b9932b70239e9e2534137c9fb9ff5aad8291f5f39a200d0077023c7f69244899.
The empty and clean Trivy reports have identical SHA-256
91f4af1972b50834410dfa3b63f6711acd1e542a24d40dacf8ca0aab8967db7b.
The findings Trivy report has SHA-256
839c95a479c3b3a72144e5ff02cb88b4f031c2dfc7aee34604617fe5292bc5bd.

The findings Trivy report includes CVE-2024-35195, CVE-2024-47081
and CVE-2026-25645 for requests 2.31.0.  The main log records one
nonblocking error and three nonblocking warnings; its overall summary
reports successful linting with ignored errors.  The individual Trivy
WARNING log begins with an ERROR marker.  These counts and markers
cannot alone distinguish analyzer failure from findings.  No process
exit status was supplied.

Semgrep's SARIF run declares executionSuccessful true.  Trivy's
runs omit invocations altogether.  Both report
properties.megalinter.linterKey and linterVersion; the aggregate
contains both analyzer runs.  The main logs record SARIF formatter
fallback to raw output, which does not by itself establish invalidity.
JSON parsing succeeded for all supplied SARIF files; full schema and
DefectDojo parser compatibility have not been verified.

Identical zero-result reports cannot distinguish no applicable input
from successful analysis of applicable input.  The logs label the
two analyzers successful in the empty and clean controls, but these
observations do not prove complete coverage or universal absence of
vulnerabilities.  Retain unknown classifications where evidence is
insufficient.

## Controlled analyzer failures

The operator added two archives at commit
`a85b24e8466cf3c3e9c14eaa2e2275d46d377cdd`.
The revised runner enables `set -euo pipefail`.  This propagates pipeline
failure but does not record the individual Docker or sed exit status.
Neither exact modified YAML nor numeric process status was supplied for
these executions.  The effective experimental conditions are evidenced
by the actual analyzer logs.

| Control | Semgrep outcome | Trivy outcome | Aggregate runs |
| --- | --- | --- | --- |
| Empty failure | Invalid option; no SARIF | Success; zero results | Trivy only |
| Empty timeout | One-second timeout; no SARIF | Success; zero results | Trivy only |

The failure log records Semgrep rejecting
`--noctis-poc-invalid-option`.  The timeout log explicitly reports
`REPOSITORY_SEMGREP_TIMEOUT_SECONDS=1` and that Semgrep was killed.
This is evidence of an analyzer-level timeout, not a container-level
timeout or independently verified daemon cleanup.

Both archives contain a Semgrep WARNING log with an ERROR marker and
no individual Semgrep SARIF.  MegaLinter records one nonblocking
error and one nonblocking warning for Semgrep in each case, yet reports
successful linting with ignored errors.  The aggregate SARIF remains
valid JSON and contains only Trivy's zero-result run.  Trivy has an
individual SARIF and SUCCESS log in both cases.  Each archive contains
seven regular files, compared with eight in each original control.
The aggregate report is 1369 bytes and the individual Trivy report
is 848 bytes in both experiments.

The observed missing SARIF is evidence of failed analysis in these
specific cases because corroborating diagnostics are available.
Missing SARIF without such evidence remains unknown.  An analyzer
warning or ignored error is not itself a sufficient failure signal:
the original findings control exhibits such diagnostics with valid
vulnerability results.  Aggregate presence and overall success do
not establish that all required analyzer streams completed.

## Evidence boundaries and follow-up

The five archives and checksum manifest are reusable offline fixtures.
Their observed contents support bounded, version-specific
characterization, not general scanner compatibility.  The original
operator-supplied YAML, runner and image inventory are recorded above.
The modified runner is preserved as supplied; the original runner is
available at the earlier provenance commit.

- Actual historical Docker exit statuses, scanned source commit SHAs,
  exact per-run image IDs, full experimental YAMLs and exact execution
  times remain unknown.
- The supplied controls do not establish native inapplicability or
  unsupported-output semantics for all analyzers.  Configuration
  exclusions are distinct from native inapplicability.
- An analyzer failure and analyzer timeout are observed; an outer
  container timeout, daemon cleanup and the ADR-097 isolation boundary
  have not been qualified.  Independent nonzero-finding continuation
  during a different analyzer's failure is not directly demonstrated.
- No full SARIF schema or DefectDojo parser qualification is claimed.
  No additional disclosure review is claimed beyond operator publication.
- Keep classifications without sufficient evidence conservative.
  The classifier is separately governed by [ADR-106](../../../../doc/adr/ADR-106-establish-empirical-megalinter-coverage-classification.md); synthetic missing,
  corrupt and contradictory evidence tests do not expand the empirical
  compatibility claim.

The individual original SARIF files are candidates for authorized POC C.

## Separate local isolation experiment

[POC E](POC-E.md) records subsequent operator-run isolation and
preservation observations, including incompatibilities in the
original adapter and the separate candidate launch policy.
