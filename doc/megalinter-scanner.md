# Reference MegaLinter executable adapter

[ADR-097](adr/ADR-097-establish-raw-megalinter-executable-boundary.md) defines the raw-runtime boundary. The
[installation manifest example](megalinter-scanner-plugin.example.json)
declares scan and the docker executable requirement. Install the
console executable and manifest under the existing protected plugin
installation policy. This initial executable does not yet produce
a normalized successful scan; #161 and #162 govern that work.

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
post-attempt YAML comparison. No report traversal or classification
occurs; an empty or present report directory does not establish
coverage. Missing, corrupt or interrupted raw evidence must not
be treated as successful or complete. Preserve the original report
tree separately through the trusted preservation workflow.

The wire response is intentionally failure/null with exit one
until the empirical classifier is implemented. A normal raw exit
with confirmed cleanup and matching configuration uses incomplete.
Do not infer findings, analyzer support, actual version or failure
of analysis from that response. Synthetic tests exercise the
boundary without using a real daemon or scanner.

[ADR-099](adr/ADR-099-establish-bounded-local-scan-worker-admission.md) defines
[local worker admission and supervisor budget](scan-workers.md), including
private attempt allocation and conservative stop on uncertain cleanup.
