# ADR-102: Establish Jenkins Deployment Configuration Boundary

Date: 2026-12-04

## Status

Accepted

## Context

Task #201 establishes deployment and scheduling configuration before
implementation of the Jenkins parent and phase jobs. ADR-005 separates
application execution from external orchestration. ADR-046 closes the
version-one application schema; ADR-059 and ADR-089 establish preflight.
ADR-091 reserves immutable run identity, while ADR-100 and ADR-101
govern continuation and required-work outcomes. No operational phase
CLI or qualified live Jenkins deployment is available yet.

## Decision Drivers

- Keep operator scheduling and placement independent of application code.
- Make run identity, storage selection and credential references explicit.
- Preserve standalone execution and independently recoverable phases.
- Prevent configuration from implying authority or empirical compatibility.

## Decision

Define a separately versioned operator-owned Jenkins JSON configuration
with a closed structural schema and a deliberately disabled example.
It contains the deployment reference, independent storage and registry
identities, activation flag, operator-supplied cron and timezone,
distinct full parent/child job names, phase runner labels, and explicit
credential-reference routing metadata. No Jenkins fields enter the
application schema or its original configuration snapshot. Schedule
changes require operator configuration and trigger reconciliation only.
No production values, implicit defaults or live job creation are supplied.

Keep exactly one scheduled parent and independently callable discovery,
scan and consume children. The parent coordinates actual dependencies
and waits without retaining an application runner. Each child selects
an explicit authorized runner and applies phase-local preflight.
Propagate the exact canonical string RUN_ID from the parent to all
children. Allocate a UUIDv4 candidate for new runs and reserve durable
identity under ADR-091 before consequential processing. Recovery uses
the existing explicit identity and independently validated original
inputs; Jenkins build numbers and latest-output selection are invalid.
Actual invocation, inventory and orchestration wiring remain separate.

The application deployment document remains the sole source of
storage.root. Require independent storage and registry identities,
matching deployment identity, trusted paths and no local fallback.
Local checks cannot qualify shared-storage coordination. Preventing
overlap in the parent cannot substitute for ADR-025 application locks.

Maintain an independently protected mapping from exact Noctis credential
reference to Jenkins credential identifier and explicit ADR-057
environment name. These records contain no secret values and do not
grant authority. Bind only current authorized attempt-specific secrets
in trusted scopes; the parent and scanner receive no forge or consumer
credentials. Do not infer names or expose secrets through build
parameters, application snapshots or logs. Existing preflight authority
and minimal subprocess environment requirements remain in force.

Use ADR-100 and ADR-101 for continuation and required-work failure
aggregation. Jenkins must signal FAILURE for incomplete required work,
independent of finding severity. Notification implementation is separate.
Structural validation does not replace actual scheduler, runner,
storage, authority or credential validation.

## Considered Alternatives

- Add Jenkins-specific fields to the application schema: rejected
  because scheduling is external and this changes a closed portable
  configuration contract.
- Hardcode cron, timezone, job names and labels in source: rejected
  because those choices belong to the deployment operator.
- Schedule children independently or chain them: rejected because
  timing and implicit dependencies undermine recovery and coverage.
- Duplicate the persistent storage root in Jenkins settings: rejected
  because divergent configuration can select incorrect durable state.
- Derive credentials or run identity from build names or numbers:
  rejected because neither establishes exact authority or durable
  identity across standalone runs and recovery.

## Consequences

The deployment boundary is inspectable and can be reviewed before
operational job implementation. A separate configuration document must
be protected, validated and kept consistent with the selected application
configuration and independent authority. The structural schema cannot
establish actual scheduler semantics or permissions. POC D and POC E
remain mandatory for their respective storage and credential claims.
The disabled example does not imply deployability.

## Compatibility and Migration

No application schema, CLI, persisted state or plugin contract changes.
The Jenkins document has its own integer schema version; reject
unsupported versions rather than guessing. Other schedulers can use
the same application contracts without consuming this document.

## Open Questions and Follow-Ups

- Implement and validate trusted configuration loading and parent/child
  wiring in their respective approved tasks.
- Verify actual cron/timezone, runner selection, credential scoping,
  cross-runner storage and failure notification in authorized environments.
- Preserve actual dependency boundaries; no placeholder operational
  commands or invented inventory contracts.

## Related Decisions

- [ADR-005](ADR-005-separate-application-execution-from-external-orchestration.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-025](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
- [ADR-091](ADR-091-establish-immutable-durable-run-headers.md)
- [ADR-100](ADR-100-establish-pure-processing-continuation-policy.md)
- [ADR-101](ADR-101-establish-required-work-operational-aggregation.md)
