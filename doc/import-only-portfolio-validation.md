# Offline import-only portfolio restart

Task #191 exercises the actual ConsumerPhase, native Test importers,
checkpoint store, source generation reservation and report publication,
stream ordering, and explicit ImportRecovery boundaries under
[ADR-022](adr/ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md),
[ADR-023](adr/ADR-023-establish-idempotent-consumption-and-remote-state-reconciliation.md),
[ADR-024](adr/ADR-024-distinguish-resume-replay-and-rescan-operations.md),
[ADR-144](adr/ADR-144-select-exact-checkpoint-based-retry-work.md),
and [ADR-146](adr/ADR-146-compose-independent-named-consumer-delivery.md).

The deterministic synthetic portfolio contains 100 distinct projects
with exact original successful managed scan checkpoints and published
report trees in one run, using checksummed empirical report sample bytes
rather than invoking MegaLinter. The shared native parents are established
before the delivery scenario. There are 101 expected streams: one per
project, with a second analyzer in project 74. The stateful fake HTTPS
destination validates exact original multipart bytes, native scope and
durable attempt before creating one synthetic native Test and history.
The provider deliberately loses one response before any effect, after 73
projects and one analyzer of project 74 have completed.

Assertions require that the first phase stops with an indeterminate
attempt, that a new phase cannot retry it while unresolved, and that
separate ImportRecovery using the fake provider's conclusive no-effect
record and actual empty-occupancy observation retains the failed attempt.
The next independently selected same-run phase must submit exactly 27
remaining streams across 27 projects, preserving all 74 confirmed
checkpoints and the already delivered analyzer of project 74. A final
selection must make no provider requests. Verify all original scan
checkpoints, original manifests and selected individual bytes remain
unchanged, and that 101 distinct native Test bindings and single history
entries exist without duplicates. The source output used to stage the
reports is removed before execution. Plugin/subprocess invocation is
forbidden by the fixture.

All source identities, observations, administrative authority, native
associations and provider effects are synthetic. The test exercises the
actual phase and recovery boundaries, not the full standalone CLI or
protected issuer-record runtime for a 100-project portfolio; separate
CLI and runtime tests cover those interfaces. No live DD/ML invocation,
live compatibility, production performance, external fencing or
distributed storage qualification is established. See
tests/unit/test_import_only_portfolio.py for the fixture and assertions.
