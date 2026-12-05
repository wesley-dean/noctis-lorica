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
