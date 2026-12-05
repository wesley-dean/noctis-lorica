# Exclusive immutable generation publication

[ADR-117](adr/ADR-117-establish-exclusive-atomic-generation-publication.md) defines GenerationPublisher.
Use its report-run lock for staging and manifest construction, release
that lock, then invoke publish with the exact private stage, canonical
manifest bytes, independent expected digest, current exact authority
and quiescence guards. The caller establishes provenance, protected
ancestry and ownership independently. The operator provisions locks
and the report-run parent. No global registry or destination lock
may span publication.

The publisher verifies all staged evidence, exclusively writes and
flushes manifest.json beside megalinter-reports, verifies the exact
layout and tree again, then calls Linux renameat2 RENAME_NOREPLACE.
An existing destination of any type blocks; there is no weaker
fallback. Flush and independently re-open and verify the result
before returning. The returned manifest is observed verified evidence,
not checkpoint success or remote delivery authorization.

Pre-rename rejection retains staging. Attempted rename followed
by any failure is indeterminate; inspect the exact namespace and
independently verify any purported published evidence. Do not blindly
retry, roll back, or overwrite. The reconcile method reports only
observed stage/generation/quarantine presence under the same lock.
Explicit authorized quarantine moves an abandoned stage to
.noctis-abandoned-<staging UUID> without replacement or deletion.
No sweeping or automatic retention cleanup occurs.

The local Linux tests exercise exclusive atomic namespace behavior.
The actual shared filesystem must support no-replace directory rename,
cooperative locking and required durability; POC D remains separate.

## Incomplete scan diagnostic preservation

[ADR-119](adr/ADR-119-establish-incomplete-scan-diagnostic-preservation.md) composes original report staging,
manifest construction and exclusive publication for incomplete attempts.
Use noctis_lorica.diagnostic_preservation.preserve_incomplete_scan with
exact identities, original request, independently observed provenance
and validated partial/failure response. If a real invocation failed
without a trustworthy response, supply response=None and the actual
application failure. Invalid supplied response bytes are rejected,
not silently discarded. Establish former-writer quiescence, including
daemon-owned containers, before entering the boundary.

The exact request output root must be protected and disjoint from
persistent storage. Safely observed absent or empty original report
roots yield no_report_root or empty_report_root; no synthetic manifest
or SARIF is written. A nonempty original tree is retained completely,
with partial coverage or explicit unknown coverage for failed/null or
absent responses. Missing declared artifacts, unsafe objects and
missing provenance reject publication.

The returned DiagnosticPreservation separately retains scan_outcome,
diagnostic_code and preservation state. Published includes a verified
manifest; rejected and indeterminate require conservative integrity
assessment or explicit reconciliation. All outcomes remain incomplete.
No raw exception message, retry, repair, overwrite or delivery occurs.
The caller records durable outcomes and independently determines
continuation and delivery eligibility; #165 owns operational composition.
