# Complete application run orchestration

[ADR-158](adr/ADR-158-compose-independently-authorized-complete-application-run.md) establishes
`noctis_lorica.run_orchestration.RunOrchestrator` for a single explicitly
selected new run. It composes the existing discovery, original-inventory
scan, and named DefectDojo consumer runtimes without Jenkins.

The caller supplies a new-discovery PhaseScope with an independently
preselected run UUID and no header digest, a PhaseSelection (authority
path, separately retained raw digest and issuer directory), the exact
scanner and named consumer, trusted configuration and project loaders,
storage identity, configuration base directory, schema validator,
keyed environment and scan supervision observer.

The separate trusted selectors have these application interfaces:

- select_scan(scope, evidence) returns a PhaseSelection.
- select_consumer(scope, offers, evidence) returns a ConsumerSelection,
  which includes an explicit protected plan path and digest plus a
  separate PhaseSelection for its authority.
- authorize_handoff(phase, evidence, offers) independently verifies
  admission, containment and dependency independence at each phase
  boundary. Phase is discovery, scan, consume or summary. Before
  discovery, evidence is None; offers is empty except at consumption.
- verify_plan(evidence, expectations) independently corroborates full
  expected historical checkpoint coverage.

The caller also supplies independent original header, inventory and
generation read authority, current shared integrity and independent
writer/retention protection. The underlying runtimes still require
their exact independent issuer records and enforce their own current
operation authority and protection. Selectors must be bounded, operate
outside application locks, obtain genuinely independent current
observations, and never manufacture authority by echoing offered
evidence. The application does not automatically wait for an issuer.
Protection callbacks used inside existing read locks must remain
bounded local observations without additional application locks.

Discovery creates the original header and verifies the published
inventory. Scanning selects that exact original evidence. Only
verified successful same-run scan generations contribute delivery
offers, consisting of an exact CheckpointKey and ArtifactReference.
A failed or partial source scan does not contribute offers. Other
successful projects may be delivered under separate independent
containment and authority. A stopped or unverified scanner portfolio
prevents consumer admission. The consumer plan must match every
offer and cannot introduce a different source or prior checkpoint.
An empty offered set requires a verified independent empty plan.

Call execute once. The RunResult retains the run UUID, observed header
digest when available, separate phase statuses (not_started, success,
failure), stopped flag, overall operational status and historical
RunSummary when available. A successful consumer phase does not
erase partial discovery or scan failure. A missing or unverified
summary cannot establish complete success. If protected evidence is
unavailable, summary is None. Inspect original durable state before
selecting separate recovery; do not infer no effects.

No additional aggregate invocation record is persisted. Existing
phase records preserve attempts, and original invocation status
remains unknown to historical inspection where not independently
retained. The initial use case is one scanner and one named consumer;
[ADR-159](adr/ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md) exposes the [complete-run CLI](run-cli.md) and
explicit single-phase resume. External issuer,
supervisor, provider and distributed-storage qualification remain
deployment prerequisites.
