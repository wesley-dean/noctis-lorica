# MegaLinter empirical evidence (POC B)

Task [#161](https://github.com/wesley-dean/noctis-lorica/issues/161) remains
incomplete.  This record preserves observations from three operator-supplied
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

The runner mounts the current directory at /tmp/lint, selects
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

## Remaining experiments

- Obtain original scanned source commit SHAs and actual Docker exit
  statuses if recorded; otherwise document them as unknown.  The supplied
  configuration, runner, image inventory and file timestamps are recorded
  above.  Historical per-run image identity and exact execution times
  remain unverified.
- Exercise a genuine analyzer failure and timeout under controlled
  conditions, preserving raw process and cleanup evidence.
- Establish actual unsupported/inapplicable and missing report
  semantics; synthetic missing or corrupt report tests can support
  regression coverage but cannot substitute for empirical evidence.
- Confirm report disclosure review and run the canonical offline suite.
  Archive availability and byte identity have been verified.

Do not claim task completion, implement classification under this
task, or treat these reports as DefectDojo compatibility evidence.
The individual original SARIF files are candidates for authorized POC C.
