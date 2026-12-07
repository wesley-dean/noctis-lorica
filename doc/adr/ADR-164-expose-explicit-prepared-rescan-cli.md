# ADR-164: Expose Explicit Prepared Rescan CLI

## Status

Accepted

## Date

2026-12-06

## Context

ADR-161 reserves independently prepared derived-run provenance.
ADR-163 composes actual authorized cross-run scanning. ADR-155 exposes
ordinary original phases; ADR-024 distinguishes deliberate rescan
from replay and recovery. Task #193 exposes the existing rescan
application boundary without creating additional execution authority.

## Decision

Register noctis rescan only as a separate top-level command. Reuse
the explicit ordinary scan configuration, deployment, storage,
registry, run UUID, header digest, authority path and raw digest,
issuer evidence, supervision directory, schema mapping and nonsecret
override selectors. The UUID and digest select the prepared version-two
scan-only header, not the original run; exact original source run,
revision, inventory and new generation selections remain independently
pinned by ADR-161 and ADR-163. The CLI neither generates identifiers
nor prepares or alters authority. No additional selector can bypass
the independently selected scope. No rescan under resume.

Reuse ADR-155 actual current deployment and UUID project configuration
resolution, actual loader base directory, protected storage observation,
reference schema validation and protected supervisor reader. Compose
RescanRuntime exactly once. The command does not invoke discovery,
consumer delivery, automatic retry or a different revision.

Report a safe version-one JSON or equivalent text result with phase
scan, mode rescan, new run/header, selected scanner, aggregate and
portfolio status, verification/stopped flags, separate historical
source/header/checkpoint/generation/manifest and inventory references,
and the required new project outcome and observed generation/checkpoint
references. Validate exact scope, original provenance and the two
new required obligations (project and portfolio integrity); missing
results remain null. Historical outcomes do not contribute new
success. Never render raw configuration, candidate, workspace,
credential, finding or exception content. Existing ADR-038 status
and fixed diagnostics apply, including nonzero incomplete work.
An inconsistent result requires inspection of durable state.

## Alternatives considered

- Extend ordinary scan or resume to infer derived intent: rejected
  because recovery is distinct from a deliberate new operation.
- Generate a new run or generation after authority issuance: rejected
  because the independent pins would no longer match.
- Duplicate scanner execution or synthesize supervisor observations:
  rejected under ADR-163 and ADR-154.

## Consequences

The operator must independently prepare the header and select protected
authority and live supervision before CLI execution. No new persisted
schema, qualification of external controls or live provider evidence
is introduced. Existing original phase and replay commands are unchanged.

## Verification

Exercise actual CLI and prepared rescan runtime with offline synthetic
Git and scanner execution, distinct configuration/generation and original
byte preservation. Verify unavailable revision, withdrawn protection,
rejected syntax, no implicit resume and safe diagnostics.

## Related decisions

- [ADR-024](ADR-024-distinguish-resume-replay-and-rescan-operations.md)
- [ADR-155](ADR-155-expose-independent-discovery-and-scan-cli.md)
- [ADR-161](ADR-161-establish-immutable-derived-run-provenance-and-publication.md)
- [ADR-163](ADR-163-compose-independently-authorized-cross-run-rescan.md)
