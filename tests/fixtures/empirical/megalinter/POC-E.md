# POC E: Local scanner isolation and preservation observations

Task [#219](https://github.com/wesley-dean/noctis-lorica/issues/219).
The operator authorized bounded disposable experiments on Yaoguai
and supplied the console observations below on 2026-12-07.
The agent did not execute Docker or independently inspect that host.
No real credentials or external repositories were used.
[POC B](README.md) remains a distinct historical experiment.

## Baseline and identity

The installed wheel was built from revision
`fea9e29de6cd81aa6b7e38fa4665b90c1b1e6a11`. The operator's
actual adapter-library probe selected the locally observed image ID
and associated repository digest:

```text
ghcr.io/oxsecurity/megalinter-security@sha256:5e2a790018a560430fcc36ab367f87a99f8e9f9a1f0af968aa9bb6db944fdf1f
```

The observed local ID had the same digest string; the declared
version was v10.2.0. The native positive-control log declared image
revision f2fe8c1cba37091848df3e524066c8c23ef353ed, creation date
2026-10-31T20:04:01Z, and Semgrep 1.182.1. Trivy reported 0.76.1
in the failed dual-analyzer experiments. Earlier operator inventory
identified Docker Engine 29.1.3 on Linux with cgroup v2 and local ext4.
These are bounded observations, not publisher authenticity or
general platform qualification.

## Original adapter experiment

Use a fresh private disposable root and the installed
DockerScanRuntime with a read-only inspection collaborator before
container start. Construct a synthetic SHA-1 Git commit, copy its
two files by exact git show, and use a central configuration
selecting REPOSITORY_SEMGREP and REPOSITORY_TRIVY. The source-local
YAML requests BASH_SHELLCHECK instead. Source includes the literal
Python statement print("Noctis isolation fixture"). No managed
checkout or independent phase supervision is exercised.

| Observation | Actual result |
| --- | --- |
| Synthetic commit | 36ebfbf24b1e2d4a4910d1341a7172633508dd51 |
| Generation | 71595396-c8c4-4a5e-8411-053786e6c359 |
| Central YAML SHA-256 | e9bd47f1b822326e7d1d1e09ad58a2ea6b1a124f4e28bb985060ebdbdc914a7d |
| Image ID | Exact expected local ID |
| Privileged / network | false / none |
| Capability / security settings | ALL dropped / no-new-privileges |
| CPU / memory / PID limits | 2 / 4294967296 bytes / 256 |
| Mounts | Source and central YAML read-only; report child read-write |
| Propagation | rprivate on all three bind mounts |
| Synthetic credential values | Absent from observed container environment |
| Raw exit / report state | 1 / empty |
| Timeout / cleanup | false / confirmed by adapter |
| Adapter outcome / status | failure, incomplete, null result / 1 |
| Source and central YAML | Unchanged by observed hashes |

No report completeness or successful scanning was established.
The adapter correctly refused to turn missing reports into zero findings.

## Diagnostic sequence

Subsequent probes used separate disposable copies and exact local image
ID, no pull, network none, private IPC, cap-drop ALL, no-new-privileges,
2 CPU equivalents, 4 GiB memory with no additional swap, 256 PIDs,
nonrecursive private mounts and bounded exact-ID removal. Diagnostic
containers used local console logging instead of the adapter's disabled
log driver. No production launch policy was modified.

| Experiment | Actual observation |
| --- | --- |
| Original image user with shell entrypoint | UID/GID 0, zero effective and bounding capabilities, NoNewPrivs 1 |
| Original private access | Source 0700 UID 1000; YAML 0600 UID 1000; reports 0700 UID 1000 |
| Original access results | Source read, YAML read and report write failed; source write denied |
| Numeric UID/GID 1000:1000 with original entrypoint | MegaLinter exit 0, both analyzers failed, aggregate but no individual SARIF |
| Semgrep without explicit HOME | Permission denied creating /.semgrep |
| Explicit HOME=/tmp and XDG_CACHE_HOME=/tmp/noctis-cache | Semgrep progressed to external rule retrieval; DNS failed with network none |
| Trivy in both UID-matched experiments | Database download failed due to network isolation; no individual SARIF |

The empty image user declaration resolves to root in this observed
runtime. Private mounts and removal of DAC bypass capabilities
prevented legitimate access. The numeric UID/GID and HOME changes
are candidate corrections, not current ADR-097 behavior.

## Offline positive control

With the same UID/GID and container-local HOME/cache, mount a separate
operator-owned rule file read-only at /etc/noctis/rules.yml. Select
only REPOSITORY_SEMGREP in central YAML; set
REPOSITORY_SEMGREP_RULESETS_TYPE to the empty string,
REPOSITORY_SEMGREP_RULESETS to the single mounted path, arguments
to --metrics=off --disable-version-check and analyzer timeout to 60.
Set VALIDATE_ALL_CODEBASE true, PRINT_ALPACA false, DISABLE_ERRORS
true and SARIF_REPORTER true. Preserve no-fixes and no report
clearing selectors.

```yaml
rules:
  - id: noctis-poc-e-positive-control
    languages: [python]
    severity: WARNING
    message: Synthetic Noctis positive control
    pattern: print("Noctis isolation fixture")
```

The native log selected /etc/noctis/central.yml and the supplied
rule, skipped ShellCheck, and invoked Semgrep in project mode.
Semgrep detected the expected statement in 6.46 seconds.
The container returned zero with ignored errors. The individual
sarif/REPOSITORY_SEMGREP.sarif parsed as SARIF 2.1.0, with exactly
one finding and rule ID etc.noctis.noctis-poc-e-positive-control.
The aggregate SARIF, main log, analyzer log and IDE auxiliary
files were also generated. No Trivy analysis was attempted in this
control. This demonstrates actual local-rule execution, not production
ruleset completeness or successful current adapter integration.

## Effective candidate isolation

A separate shell-entrypoint diagnostic used the successful rule
and YAML copies and matched UID/GID. All 15 assertions passed:
source, YAML and rule readability; denial of writes to all three;
report and container-local cache writability; absence of the Docker
socket and an unrelated host sentinel path; absence of forge, consumer
and operation credential variables; zero effective capabilities;
and NoNewPrivs 1. Actual UID/GID/groups were 1000/1000/1000.
The only observed network interface was lo.

| cgroup v2 control | Observed value |
| --- | --- |
| cpu.max | 200000 100000 |
| memory.max | 4294967296 |
| memory.swap.max | 0 |
| pids.max | 256 |

The diagnostic exited zero with no failed assertions. This tests
specific access paths and observed kernel controls, not resistance
to container escapes, arbitrary hostile code or all egress channels.
The extra rule mount, UID and environment differ from ADR-097.

## Trusted report preservation

The operator copied the actual offline Semgrep report tree into
an operator-owned disposable fixture never mounted into a scanner.
The installed stage_report_tree copied all ten inventory entries
verbatim with exact file hashes and directory names; the original
remained unchanged. Destination directories were 0700 and files 0600.
Symbolic links, hard links and a FIFO added to the copy were rejected.
The unrelated sentinel, previous stage and original report tree
remained unchanged; no generation was published by staging.

The existing eight GenerationPublicationTests then ran on the same
local filesystem using synthetic provenance and controlled fixtures:
atomic visibility, distinct retry identity, existing destination
denial, late collision, lock/current authority denial, pre-rename
failure/quarantine, tampered stage/manifest denial and uncertain
post-rename flush. All eight passed in 0.394 seconds.
These tests do not establish actual publication of this scanner's
reports through the managed phase. The quiescence callback was
limited to operator-controlled copies; it is not independent
operational supervision evidence.

## Disposition and limitations

The existing adapter is incompatible with this image and private
workspace ownership. The diagnostic candidate preserves the tested
constraints and produces a real offline Semgrep finding. Default
Semgrep rules and Trivy vulnerability intelligence cannot be acquired
inside the network-isolated scan. Trivy offline success, Grype,
prepared intelligence freshness, timeout/independent former-writer
supervision, actual managed publication and shared storage are not
qualified. Do not relax the existing policy or claim MVP gate C
or D satisfied on this evidence.

Separate proposed tasks #457, #458 and #459 cover the architectural
decision, numeric execution identity/HOME and operator-provisioned
offline intelligence. They require individual approval. The
owner's [Grype performance investigation](https://wesleydean.com/blog/griping-about-grype/)
distinguishes distribution caching from prepared database reuse;
its separate Jenkins benchmark is a design input, not POC E
evidence. Preserve protected prepared intelligence independently
of scanner-writable caches and measure actual compatibility before
adopting a reuse policy. Grype expansion and automated intelligence
distribution are not required for the bounded MVP.
