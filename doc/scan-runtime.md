# Independent original-inventory scan runtime

[ADR-154](adr/ADR-154-compose-independently-authorized-original-inventory-scan-runtime.md) composes the protected original
scan selection with the managed scan portfolio through
`noctis_lorica.scan_runtime.ScanRuntime`.

The caller supplies the independently selected phase authority, issuer
observations and configuration, and a trusted current supervision
observer. The selected original discovery run is resumed for evidence
and planning only. The runtime does not execute discovery or consumer
delivery.

## Current supervision observations

The observer accepts a query mapping with these exact keys:

- authority_sha256: raw digest of the independently selected authority.
- scope: the complete selected phase scope.
- supervisor_id: the selected supervisor.
- claim: the exact requested observation.
- project_id, generation, attempt_id, workspace, related_generation:
  the applicable project UUID, generation identity mapping, attempt
  UUID, absolute workspace path and related generation identity mapping;
  null when not applicable.
- execution_identity: the exact selected numeric uid/gid mapping only for
  the execution_identity claim; null for every other claim.

A record contains exactly schema_version (integer 1), query (the
complete query), record_id, observed_at, expires_at and established
(literal true). The canonical UTC interval must be currently valid,
at most five minutes long and end no later than authority expiry.

For the concrete ProtectedScanSupervisor adapter, the independently
selected protected directory must be disjoint from runtime roots.
Each observation file is named with the SHA-256 of the canonical
query JSON followed by .json. Canonical JSON uses sorted keys,
compact separators and ASCII encoding. The external producer publishes
the independently observed records. The runtime only reads them.
For dynamic records, the observer must make the actual current
observation available when requested. There is no implicit wait,
retry, or automatic affirmative observation.

Claim names distinguish run_protection, discovery_contained,
discovery_independence, candidate, admission, active, execution_identity,
quiescent, contained, no_effect, historical and independent. In
particular, active binds actual running intent and workspace before
execution; execution_identity binds the same running attempt and workspace
to the exact independently selected numeric UID/GID and requires the
producer to establish the actual daemon/effective-credential mapping;
Docker Config.User alone is insufficient. Quiescent requires actual
independent former-writer verification before report handling. The
independent claim relates subsequent work to earlier
contained failure. Neither a process exit nor static protected
authority proves these conditions.

A trusted producer must authenticate the supervisor independently,
measure and enforce the applicable controls, withdraw stale or
revoked observations, and prevent runtime modification of its
records. Local protected-file validation does not establish distributed
ownership, daemon fencing or live provider qualification.

## Work and outcome boundaries

The complete original eligible inventory determines obligations.
Current settings, exact checkpoint and historical generation evidence
are checked before execution. A verified completed generation is not
repeated. Missing, blocked and partial obligations remain visible in
the combined result. Only explicitly audited new state or a corroborated
known-no-effect retry can proceed. No implicit recovery or cleanup
occurs; report-run siblings outside the selected evidence prevent
initialization or execution.

The runtime composes bounded portfolio admission, exact revision
checkout, pinned image inspection, credential-free scanner execution,
governed publication and verification of terminal evidence. It does
not infer provider or tool qualification from the synthetic test
fixtures. The eventual CLI boundary is separate.

[ADR-155](adr/ADR-155-expose-independent-discovery-and-scan-cli.md) exposes this runtime through the [independent phase CLI](phase-cli.md).

[ADR-163](adr/ADR-163-compose-independently-authorized-cross-run-rescan.md) adds a separate [cross-run rescan runtime](rescan-runtime.md).
Ordinary scan execution continues to require version-one same-run discovery.

## Supervised offline executable handoff

[ADR-173](adr/ADR-173-establish-independent-offline-scanner-executable-handoff.md) establishes the separate
[prepared executable handoff](offline-scan-handoff.md). The child
independently rereads current authority and issuer records and requires
exact request-bound current observations at preparation, launch and
quiescence. [ADR-174](adr/ADR-174-activate-managed-prepared-intelligence-and-verify-original-provenance.md) enables the fully bound managed profile with independent raw, native and durable provenance verification. Actual deployment qualification remains #459.
