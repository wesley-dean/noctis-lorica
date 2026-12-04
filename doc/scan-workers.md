# Bounded local scan workers

[ADR-099](adr/ADR-099-establish-bounded-local-scan-worker-admission.md) defines a per-process reference scanner
worker boundary. Supply an independently selected deployment-wide
worker count and deployment-level resolved scanner policy. The local
ceiling is their minimum. Project-resolved jobs can further narrow
admission; they cannot raise the local ceiling.

~~~python
from noctis_lorica.scan_workers import ScanWorkerPool

pool = ScanWorkerPool(
    trusted_workspace_root,
    deployment_id=expected_deployment_id,
    baseline=resolved_deployment_scanner,
    workers=resolved_deployment_worker_count,
)
for outcome in pool.run(
    authorized_scan_jobs,
    operation=trusted_attempt_operation,
    quiescent=independent_writer_quiescence_verifier,
):
    record_local_outcome(outcome)
~~~

Jobs carry original generation identity and resolved reference scanner
policy. The pool consumes bounded waves with at most one lookahead.
It returns each local outcome without accumulating the full run.
A narrower job waits if it cannot join the current wave. All wave
members finish before subsequent admission; this can trade utilization
for predictable bounds. Do not create overlapping pools for the same
budget. Cross-runner and integrated phase orchestration are separate.

Every admitted job receives a fresh private attempt directory with
empty source and output siblings. The operation independently checks
current authorization, performs the exact checkout, and can use
invoke_reference_scan to verify matching request policy and workspace
paths and delegate to the existing credential-free scanner plugin
runner. Per-container resource declarations are enforced by the later
qualified runtime, not by Python threads. The raw timeout is augmented
by 30 seconds for outer supervision, including the 15-second cleanup
allowance. Raw values above 86370 seconds are rejected at this boundary
because the plugin protocol maximum is 86400 seconds. No thread-level
timeout or hard guarantee of cleanup is provided.

Local outcome status is returned, failed, timed_out or blocked.
Returned does not mean a successful observation. The trusted caller
must inspect and preserve evidence and record durable outcomes separately.
The quiescence verifier must establish that no former writer, including
a daemon-owned container, can continue. A local failure with verified
quiescence permits later work. Uncertain quiescence or allocation
failure drains the admitted wave, yields its outcomes, and raises
before further admission. A consumed lookahead might not have started.
No automatic retry, cleanup or forced thread termination occurs.
Retain and reconcile incomplete workspaces under trusted ownership.

Synthetic tests exercise local concurrency and policy forwarding;
actual scanner behavior, enforcement and throughput require POC B.
