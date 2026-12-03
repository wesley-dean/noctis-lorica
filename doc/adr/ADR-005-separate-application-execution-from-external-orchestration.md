# ADR-005: Separate Application Execution from External Orchestration

Date: 2026-12-02

## Status

Accepted

## Intent and Documentation Posture

This records an architectural decision for Noctis Lorica.  Acceptance occurs through review and merge; implementation and empirical validation are separate.  The [historical planning handoff](../noctis-securitas-architecture-handoff.md), sections 13.4; 5.1, and its section 17 decision 004 provide the source and rationale.  The provisional number in the handoff is not the repository ADR number.

## Context

Jenkins is the initial execution environment and nightly scheduling is central to the use case. Operators must also be able to use Noctis directly. The discussion considered scheduling jobs at offsets or having downstream jobs triggered by their predecessors, which would make recovery and runtime dependencies difficult to inspect.

## Decision Drivers

- One operator-configured nightly entry; explicit dependency and failure aggregation.
- External orchestration should be a thin, replaceable integration.
- Phase-scoped credentials and independent recovery across runners.

## Decision

- Keep the application an installable CLI independent of Jenkins. It must not require the Jenkins API, credentials store, or executor lifecycle to operate.
- Use one externally scheduled nightly orchestration entry, with independently callable discovery, scan, and DD consumption jobs or equivalent direct phase execution. The orchestrator supplies the run ID, coordinates dependencies, and collects outcomes without needlessly holding an executor while waiting.
- Collect child outcomes without immediately aborting independent safe work. If required work remains incomplete, return FAILURE and notify externally. Do not implement guessed offsets or child-to-child chaining.
- Jenkins manages scheduling, runner assignment, appropriate secret bindings, and notifications; application state and coordination remain portable and durable.

## Considered Alternatives

- Multiple timed jobs were considered to separate phases but rely on estimated durations and can consume stale or absent output.
- Chaining children reduces explicit orchestration and makes standalone recovery unclear. Putting Jenkins calls in the core would couple behavior to one deployment.

## Consequences

### Positive and expected outcome

Independent CLI and scheduled workflows can share the same contracts and recovery model.

### Costs and risks

Wrapper and application must agree on exit status, run identity, and concurrency; Jenkins parent concurrency alone does not protect independent CLI operations.

## Compatibility and Migration

An alternate scheduler can call the same CLI. Existing Jenkins infrastructure is a deployment choice, not an application dependency. Any later scheduler change must preserve phase and checkpoint semantics.

## Open Questions and Follow-Ups

Prototype dynamic credential binding, runner selection and actual Jenkins failure notifications. Schedule/timezone, job names, start/stop controls and notification channel are operator choices; the earlier cron example is not approved.

## Related Decisions

- [ADR-000](ADR-000-capability-scope-and-epistemic-honesty.md) and [ADR-001](ADR-001-adopt-shared-coding-standards.md) remain governing.
- [ADR-004: Establish Independently Executable Processing Phases](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-006: Distribute the Application as an Installable Python Package](ADR-006-distribute-the-application-as-an-installable-python-package.md)
- [ADR-022: Support Checkpointed Execution and Independent Phase Recovery](ADR-022-support-checkpointed-execution-and-independent-phase-recovery.md)
- [ADR-025: Establish Bounded Concurrency and Coordinated Registry Mutations](ADR-025-establish-bounded-concurrency-and-coordinated-registry-mutations.md)
- [ADR-026: Continue Independent Work While Reporting Incomplete Runs as Failures](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028: Abstract Credential Resolution and Enforce Least Privilege](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
