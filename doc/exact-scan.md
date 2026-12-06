# Exact revision scan composition

[ADR-120](adr/ADR-120-establish-exact-revision-scan-composition.md) defines
noctis_lorica.exact_scan.scan_exact_revision, the single-attempt application
boundary. Supply the admitted ScanJob, fresh caller-owned AttemptWorkspace,
exact planned checkout and scanner ProjectWork requests with separate request
IDs, original consolidated source and selected access, original run plugin
and pinned scanner identities, independent current effective settings and
source observation, and exact current authorization collaborators.

The worker root must satisfy the private scratch policy. Checkout operates
directly in the reserved source sibling, independently verifies the
requested revision and discards Git metadata. The caller-owned attempt
remains intact after any outcome; ordinary standalone checkout keeps its
existing owned temporary cleanup behavior.

The scan guard independently rechecks current project scope, active lifecycle,
authorization and unchanged original effective scanner selection. Build the
request from the checked snapshot and exact workspace/revision. Recheck pinned
image and YAML identity and validate the launch plan after the guard releases.
Invoke only the selected scanner with its governed supervisor budget and
separate credential-free environment. No unchanged-commit shortcut.

ScanAttempt retains the exact job, workspace, scan eligibility and optional
request/validated response or actual invocation failure. It is sensitive
trusted data, not a durable checkpoint or safe log payload. Prelaunch and
checkout failures propagate. Independently verify former-writer quiescence
after each attempt before reading, publishing or removing any report.
Publication, checkpoint integration, cleanup authorization and portfolio
continuation belong to the later orchestration boundary. No consumer
invocation occurs.

[ADR-154](adr/ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md) adds an optional last-mile launch
authorization check after actual pinned image inspection and preparation.
