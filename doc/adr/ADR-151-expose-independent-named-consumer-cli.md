# ADR-151: Expose Independent Named-Consumer CLI

Date: 2026-12-05

## Status

Accepted

## Context

ADR-004/005 require independently executable phases; ADR-038 governs
safe diagnostics and exit status. ADR-147 through ADR-150 establish
the actual independently authorized named-consumer runtime. Task #189
exposes that runtime through the console, not a separate operation.

## Decision

Register noctis consume with required explicit deployment, storage,
registry, original run UUID, original header digest, named configured
consumer, configuration file, independent protected plan path/digest,
independent protected authority path/digest, and issuer directory.
No default, latest, ambient authority or probe-policy reuse.
Require absolute control-plane paths. Observe the configured root with
the existing read-only storage identity boundary; do not initialize or
probe storage. Reload validated resolved configuration at every current
observation, applying existing nonsecret override rules. Use only
known local reference schema validators; select the named consumer
schema from the independently pinned plan and allow explicit repeatable
PLUGIN=SCHEMA selections for other reference implementations. These
selections validate syntax and policy declarations, not compatibility,
credentials or operational authority. Unknown nonempty settings fail
closed. Never execute an unrelated plugin or read unrelated credentials.

The optional project UUID is a consistency constraint on a complete
independent single-project plan, not a post-authorization filter. It
cannot drop other expected obligations or bypass named checkpoint
coverage. To select a subset, the operator must independently establish
a valid complete original plan for that scope; existing run coverage
rules remain authoritative. No alias/name matching or implicit narrowing.

Invoke ConsumerRuntime once using the existing current evidence and
native transport boundaries. No discovery, source request, checkout,
scan, other consumer, retry of unknown effects or implicit recovery.
JSON is the default; optional text displays equivalent safe fields.
Only version, phase, run and consumer identity, header digest, overall
status, stopped flag and ordered per-stream project/scanner/analyzer,
fixed disposition/reason, checkpoint digest/state are emitted. Guard
the complete projection before output. No raw checkpoint, native
receipt, findings, path, configuration, credential or arbitrary error.
Completed reports use status zero, incomplete reports status one;
invalid syntax remains two and invalid required configuration/plan
selection remains three. Runtime evidence or execution failure without
a trustworthy complete result emits only the fixed diagnostic and
nonzero status under ADR-038. Neither zero nor a result indicates
security posture or external control qualification.

## Alternatives

- Use preflight authorization as a processing grant: rejected.
- Infer scope or allow arbitrary project filtering after plan selection:
  rejected because independent complete coverage is required.
- Provide a placeholder command or invoke scan implicitly: rejected.
- Serialize raw runtime objects: rejected at the diagnostic boundary.

## Consequences

The CLI can invoke the actual independently authorized named consumer
without an existing source workspace. The operator still independently
establishes the issuer/supervisor trust and external controls described
by ADR-148/150. Offline verification does not qualify a live provider.
Other phase commands and aggregate summaries remain separate.

## Compatibility

Preserve existing CLI status meanings and unrelated commands. Update
the root help and empty-command diagnostic to reflect the new command.
No persistent schema or plugin protocol change.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-147](ADR-147-establish-protected-named-consumer-operational-plan.md)
- [ADR-148](ADR-148-establish-independent-consumer-evidence-and-current-authority.md)
- [ADR-149](ADR-149-bind-native-consumer-credentials-and-actual-submission-receipts.md)
- [ADR-150](ADR-150-compose-independently-authorized-named-consumer-runtime.md)
