# Reference MegaLinter executable adapter

[ADR-097](adr/ADR-097-establish-raw-megalinter-executable-boundary.md) defines the raw-runtime boundary. The
[installation manifest example](megalinter-scanner-plugin.example.json)
declares scan and the docker executable requirement. Install the
console executable and manifest under the existing protected plugin
installation policy. [ADR-106](adr/ADR-106-establish-empirical-megalinter-coverage-classification.md) defines the empirical coverage classifier.

Use the standard scan request in the
[observation protocol](observation-protocol.md). The configuration
object is a trusted derived launch envelope with exactly these fields:

| Field | Meaning |
| --- | --- |
| policy | Original ADR-095 scanner-specific settings |
| repository_digest | Original observed sha256: repository digest |
| local_image_id | Original observed sha256: local runtime ID |
| declared_version | Original optional OCI label or null |
| runtime | Absolute executable, socket and config_directory paths |
| storage_root, workspace_root | Independently selected existing canonical roots |
| excluded_roots | Original excluded roots |
| timeout_seconds | Resolved per-attempt execution budget |

The caller independently verifies authorization and exact source
revision, and supplies distinct private source and empty output
siblings inside a unique private attempt directory under workspace.
The daemon must see the same host paths. Runtime selections must be
outside both workspace and storage. Protect central configuration,
runtime installation and all ancestors; do not put secret values in
the YAML or the launch envelope. No ambient Docker credentials,
arbitrary arguments, network or host mounts are forwarded.

The adapter reinspects the repository digest and verifies the actual
local image ID of the created container before start. It selects the
local ID with pulling disabled, and mounts source and central YAML
read-only, only the new megalinter-reports child read-write.
Recursive mounts are disabled. Fixed environment selectors request
central policy, source workspace, report location and no fixes.
The initial resource policy is passed to Docker; actual enforcement,
image-defined user, analyzer behavior and policy precedence are not
qualified. The daemon console log driver is disabled; native report
logs are preserved if generated.

The raw execution budget covers inspect, create, verify, start and
wait. Exact-ID removal has a separate 15-second cleanup budget.
Reserve additional time in the outer plugin supervisor; an outer
timeout or interruption can leave daemon-owned containers running.
Never assume killing the CLI stops the container. If creation has no
trusted returned ID or cleanup is uncertain, use the deterministic
noctis-scan-<generation-uuid> name for independent reconciliation
under authorized operator control. Do not automatically remove by
unverified name. Quarantine uncertain workspaces until daemon
quiescence is established.

The output root can contain megalinter-reports and a separate
raw-execution.json (mode 0600). The latter is transient correlation
and process evidence, not the durable manifest. It records raw exit
code or null, stage, timeout, cleanup, name/ID, report presence and
post-attempt YAML comparison. Raw evidence is written before classification.
Only confirmed removal, an observed exit, unchanged configuration and
present reports permit bounded native interpretation under ADR-106.
Preserve the original report tree separately through the trusted
preservation workflow.

The classifier recognizes only the image revision and Semgrep/Trivy
versions in the five [empirical controls](../tests/fixtures/empirical/megalinter/README.md).
Complete observations require corroborating native logs and attributable
individual SARIF; missing evidence is not zero. Only independently
corroborated complete individual references are candidates. Unknown
applicability and skip reasons are not policy exclusions.
Success/zero requires completed execution and complete expected coverage;
incomplete coverage returns partial/one if representable, or failure/null/one
otherwise. The original numeric process exit remains separately recorded.
The archive regression tests use synthetic runtime exit evidence; no live
daemon, isolation or parser compatibility is qualified.

[ADR-099](adr/ADR-099-establish-bounded-local-scan-worker-admission.md) defines
[local worker admission and supervisor budget](scan-workers.md), including
private attempt allocation and conservative stop on uncertain cleanup.

## Offline isolation regression

Task #218 strengthens the deterministic scanner adapter and managed scan
fixtures. They check the exact Docker creation vector, explicit CLI
environment, absence of ambient forge and consumer credentials in the
synthetic scanner process, protected provenance and fixed diagnostics,
and denial of repository-controlled executable, configuration, mount
and argument overrides. Existing checkout cleanup, changed plugin
identity and uncertain container removal tests remain applicable.
These are synthetic boundary regressions, not evidence of actual daemon,
container, analyzer, filesystem, egress or image isolation. Task #219
requires a separately authorized actual runtime experiment.

## Actual local POC E observations

See the [POC E evidence](../tests/fixtures/empirical/megalinter/POC-E.md).
The original adapter failed with the selected image and private
mount ownership. Separate UID-matched diagnostic runs demonstrated
bounded isolation and an offline Semgrep positive control. Actual
Trivy operation, the corrected adapter and managed supervision remain
unqualified; proposed tasks #457–#459 address the discovered gaps.

## ADR-171 local execution-identity foundation

Task #458 adds the closed numeric UID/GID candidate validator and
a separate corrected-profile argument builder. It checks the selected
identity against the local effective executor and the private attempt,
source, output and already-created report child (0700); it also checks
central YAML readability using the selected numeric owner/group rather
than supplementary groups. The candidate vector adds only explicit
--user UID:GID, HOME=/tmp and XDG_CACHE_HOME=/tmp/noctis-cache.
The exact configured Docker user can be compared separately. None of
these checks proves daemon UID mapping or effective container credentials.

Task #462 activates the corrected profile only when the trusted scanner
policy carries the exact numeric execution identity selected by independent
scan authority. The adapter creates the report child, rechecks local
ownership/readability, dispatches the fixed `--user UID:GID` vector, and
requires the exact created container `Config.User` before start. It records
the selected numeric identity in transient raw execution evidence. Failure
at any identity check is terminal for that attempt; there is no fallback to
the legacy root-based vector.

Docker configuration metadata and local ownership remain corroborating
observations, not proof of actual daemon user-namespace mapping or effective
container credentials. The managed runtime separately requires a current,
independently issued `execution_identity` supervision observation bound to
the exact authority, generation, attempt, workspace, and selected UID/GID
before launch. Actual image path/cgroup qualification and offline
intelligence integration remain #459 work. Historical requests without the
new operator-owned identity remain parseable as configuration history but
are not executable through the corrected adapter profile.

## Prepared offline intelligence candidate

Task #467 adds the dormant [offline intelligence preparation and observation
helpers](megalinter-intelligence.md). The existing active request and execution
paths are unchanged. Independent managed integration remains task #468;
actual Semgrep and Trivy qualification remains task #459.

## Prepared offline executable profile

[ADR-173](adr/ADR-173-establish-independent-offline-scanner-executable-handoff.md) adds a separately supervised reference executable
path using compact intelligence references from ADR-172. See the
[handoff and raw evidence contract](offline-scan-handoff.md).
A prepared request without the explicit independent handoff still
fails closed. [ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) activates the fully bound managed profile; native operational qualification remains #459.
