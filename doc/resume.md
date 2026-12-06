# Original run resume and explicit recovery

[ADR-143](adr/ADR-143-compose-explicit-original-run-resume-and-recovery.md) defines the
application boundary for verified resume and separately selected recovery.

Construct ResumeRun with independently selected ResumeSelection, current
validated registry/configuration and source observation collaborators,
independent original read and operation authorization, and current
integrity/owner quiescence/retention protection. Call load to verify exact
original evidence and the current installation. The original configuration
is available through state.evidence.header.configuration_snapshot().
The current configuration is checked but never substituted. Only
deployment enabled and policy may differ; changed material inputs block
resume pending explicit reconciliation. Load is read-only and does not
resolve credentials or execute work.

Select an exact RecoveryRequest with original checkpoint key, independently
retained current digest, action and, for project work, exact required
ProjectWork bound to original source and attempt UUID.

- abandon: classify explicitly selected running work, with independent
  former-owner quiescence; managed local and remote effects remain unknown.
- published: verify and resolve an indeterminate managed local publication
  using its prepared exact digest and existing terminal evidence boundary.
- no_effect: resolve an indeterminate managed local attempt only with
  independent conclusive no-effect evidence and protected corroboration.
- reconcile_remote: resolve an indeterminate delivery through the governed
  operation-specific port. Supply independent exact credential grant and
  current provider; the port receives a sensitive call-scoped environment,
  the original checkpoint, and current authority and quiescence callbacks.
  A concrete DefectDojo composition uses ImportRecovery.reconcile with
  its independently selected TestPlan, native Test/Type and completion
  or no-effect proof. It must use the resolved current credential,
  combine the supplied guards with its existing exact native/artifact
  authorizer, and return result.checkpoint, never a guessed outcome.

The caller owns current independently authorized operation scope and
protection between locks; callbacks under coordination must be bounded
local observations without nested locks. No automatic cleanup,
retry, replay, rescan, remote mutation or new admission occurs.
An unchanged indeterminate result remains blocked. A failure or uncertain
publication requires explicit durable inspection. Current credentials
are resolved again by ordinary later execution, not cached in resume
state. This application interface does not qualify a live provider or
distributed shared storage.

[ADR-159](adr/ADR-159-expose-complete-run-cli-and-explicit-phase-resume.md) exposes [explicit original phase resume](run-cli.md)
through the existing independent phase commands. Exact effect reconciliation
remains the separately selected application boundary described above.
