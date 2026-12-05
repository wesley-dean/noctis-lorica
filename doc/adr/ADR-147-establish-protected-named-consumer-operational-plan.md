# ADR-147: Establish Protected Named-Consumer Operational Plan

Date: 2026-12-05

## Status

Accepted

## Context

Task #398 precedes actual named-consumer runtime composition (#399)
and CLI dispatch (#189). ADR-089 authorizes read-only preflight
probes, not mutation. ADR-146 requires independent trusted coverage,
source, destination, credential, protection, and operation evidence.
Candidate deployment configuration and self-asserted flags cannot
establish those conditions.

## Decision

Add a closed version-one protected operator JSON input for one explicit
deployment, storage, registry, consumer run/header and named consumer.
Require an independently supplied exact file SHA-256 and scope. Use
the existing strict bounded JSON reader and protected-file ownership
and write-permission checks, and existing credential disclosure guard.
The operator protects file selection, ancestry and publication; file
mode and digest alone are not authenticity. Preserve exact input bytes,
including formatting, and return detached copies. Bound the input by
the existing one-MiB configuration limit and 1000 projects, streams or
inventory entries per list. No ambient configuration, environment
enumeration, credential lookup, remote call or storage mutation.

Pin original selected plugin ID and manifest/executable digests,
explicit reference implementation defectdojo, independently observed
supported provider version 3.5.400, full effective vendor settings,
exact credential reference and reserved environment variable name.
Require the current resolved deployment digest, exact original/current
enabled allowed consumer declaration and matching original plugin
fingerprints. No credential value or implicit endpoint authorization.
Current installed bytes and remote provider qualification are separate
evidence claims; this boundary does not observe them.

Declare complete expected ordered stream obligations, required flags,
original source generation and independently retained header,
checkpoint, manifest and artifact digests (or explicit absent
evidence), exact original checkpoint digest or absence, native Type
and existing native association selections. Use exact project and
scanner/analyzer identity; reject duplicates, collisions, conflicting
source references, incompatible native IDs, unknown fields and
unrelated project plans. Keep each project's current normalized source
observation and exact forge discovery context, date interval, native
parent IDs and complete relevant retained title inventory. Unsupported
parser candidates or missing source may remain obligations, without
a mutation or initialization grant. Use existing scope, observation,
native plan and vendor settings validators.

Require independently selected evidence digests for invocation
authority, expected coverage, installation, provider qualification,
protection and containment policy; per-project current source,
native parent scope and complete retained stream inventory; and
per-stream current authority and freshness. Optional explicit
initialization selections are separate evidence references for
checkpoint, ordering, Product and Engagement. Missing state is never
an initialization selection. Reject initialization contradicting
known native binding or prior checkpoint. All evidence references are
scoped to the exact immutable plan and claim path; the same external
record may support multiple claims only when independently verified
for each exact scope.

The select boundary reparses the original bytes, validates the
independently observed original header and fresh resolved deployment,
and requires a separately trusted verifier for every evidence
reference. The verifier must retrieve/authenticate actual external
evidence, compare the reference digest, verify precise claim scope
and substantive current sufficiency; a Boolean in the input or a
digest alone cannot establish these conditions. No default verifier,
grant, network access, credential resolution, mutation or implicit
initialization. Runtime composition remains responsible for actual
evidence integration, current installed identity, local eligibility
and current source observation checks, protected storage and
registry verification, exact per-attempt request and credential
authority, prior-effect absence, live freshness and containment,
and actual receipt correlation and semantic completion. A preexisting
plan cannot establish a future provider effect. External operation
ownership, egress and whole-command deadlines remain independently
enforced. This input is neither an unforgeable token nor a claim of
fencing, complete coverage or operational readiness.

## Considered Alternatives

- Reuse preflight probe authority for imports: rejected because
  ADR-089 deliberately prohibits that expansion.
- Derive a plan or empty history from observed files or configuration:
  rejected because missing evidence and self-authorization cannot
  prove complete work or safe initialization.
- Accept a single confirm-all Boolean: rejected because exact
  independently verified claims are separately necessary.
- Implement all runtime collaborators in this input task: rejected
  to keep the authority contract separately reviewable from execution.

## Consequences

Runtime composition can consume one explicit bounded, independently
selected input instead of inventing default grants. Selection fails
closed if any required evidence cannot be verified. The operator
and subsequent runtime composer must supply substantive independent
evidence and reestablish current safety at actual admission. The
schema adds no provider behavior, changes no persisted run state,
and does not establish production or distributed-storage readiness.

## Compatibility and Migration

No existing deployment, checkpoint, registry, manifest or preflight
schema changes. This is a separate versioned input contract only.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
- [ADR-143](ADR-143-compose-explicit-original-run-resume-and-recovery.md)
- [ADR-144](ADR-144-select-exact-checkpoint-based-retry-work.md)
- [ADR-145](ADR-145-compose-explicit-shared-consumer-parent-readiness.md)
- [ADR-146](ADR-146-compose-independent-named-consumer-delivery.md)
