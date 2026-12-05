# Single-generation managed scan

[ADR-122](adr/ADR-122-establish-single-generation-managed-scan-composition.md) defines
noctis_lorica.managed_scan.execute_managed_scan. Bind the independently
admitted original job to the governed exact-revision execution port and
provide a fresh isolated workspace, original header and exact checkpoint
digest (or explicit exclusive creation). The caller establishes original
inventory/selection, current authority, initialized generation order,
protected existing report-run parent, exclusive operation ownership,
retention exclusion and independently verified integrity.

The operation persists running/started before invoking the exact scan.
The attempt UUID is the private staging UUID. After independently verified
former-writer quiescence, stage the entire original report tree and
construct the canonical manifest. Both successful and incomplete
preservation anchor its digest through running/prepared after releasing
the stage lock and before exclusive publication. finish_scan independently
verifies the complete generation against the anchored digest and
persists subordinate analyzer outcomes. No-effect failure requires
independent containment and proof plus safely observed absence.

The returned ManagedScanOutcome carries fixed diagnostic and conditional
continuation disposition, the retained workspace and last positively
observed checkpoint. Unknown integrity stops further deployment
admission; the last observed checkpoint may differ from current state
after an uncertain write. Do not retry or delete it automatically.
Running/prepared remains a recovery barrier. Confirmed successful work
is not repeated; failed work requires explicit fresh retry authorization.
All admitted work is treated as required, including subsequent denial.
No consumer, CLI, scheduling or cleanup occurs in this use case.

Local tests use a synthetic exact-revision process port and real protected
filesystem publication, not live scanner or distributed storage qualification.

[ADR-123](adr/ADR-123-establish-bounded-managed-scan-portfolio-integration.md) composes this boundary into [bounded portfolio execution](scan-portfolio.md) without changing the durable checkpoint contract.
