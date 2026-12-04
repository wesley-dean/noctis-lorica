# ADR-080: Establish Scoped Multi-Forge Discovery Dispatch

Date: 2026-12-04

## Status

Accepted

## Context

ADR-007 and ADR-009 establish operator-installed executable plugins.
ADR-010 requires independently scoped multi-forge and multi-account
discovery. ADR-026 requires continuing independent safe work after
localized failures. ADR-044 defines the common normalized forge contract,
ADR-047 defines exact credential grants, and ADR-071 establishes typed
configuration selection. ADR-077 and ADR-079 supply reference forge
implementations. Task #143 composes these boundaries without introducing
a vendor-specific switch in the application core.

## Decision Drivers

- Invoke each explicitly configured installation, account and namespace
  independently using the existing runtime registry and runner.
- Require independently current authority for each exact request.
- Preserve distinct observations and localized failures.
- Avoid automatic retries, credential fallback, and ungoverned persistence.

## Decision

Provide an in-memory discovery dispatcher over a current validated
effective ForgeConfiguration, trusted runtime registry, previously
captured or verified run plugin identity, explicit control directory,
nonsecret environment, credential provider and independent authorizer.
Require deployment identity agreement before processing any attempt.
Expose validated deployment identity and the deployment timeout from
the existing configuration snapshot. Resolved per-instance timeouts take
precedence. The caller must use current effective settings and maintain
consistent trusted registry and configuration snapshots.

Traverse configured forge instances, accounts and literal namespaces
in declaration order. Generate a fresh opaque request identifier for each
attempt. Use one sequential invocation per exact scope; disabled
deployment or instance declarations yield explicit exclusions without
selection, grant issuance, provider lookup or process launch. Do not
enumerate unconfigured accounts or namespaces, infer access from other
accounts, or automatically retry.

For an enabled scope, select the configured account through ADR-071
and the exact instance through the runtime registry. Require declared
capabilities plus discover_repositories, match the selected implementation
to the configured implementation, and verify its recorded run identity
before obtaining authority. Construct the existing version-one request
with only the selected integration configuration and exact scope.
The trusted authorizer receives the exact context, a copy of the full
nonsecret request and the configured credential reference. It must
independently verify current endpoint, namespace, account and invocation
authority before returning a matching CredentialGrant. A missing or
mismatched grant fails the scope without resolving credentials. The
existing invocation runner independently checks identity, request
correlation, limits, disclosure and exact credential provider scope;
do not assemble a second environment or invoke arbitrary executables.

Retain one scoped result per attempt with fixed reason codes. Success
and partial responses retain independent validated repository rows;
failure never becomes complete empty inventory. Keep observations
associated with the exact context, which is an access reference and
not a reusable grant. Do not store credentials, grants, raw vendor
payloads or arbitrary exception details in the dispatch result.
Do not deduplicate or merge access references here. Disabled
declarations are exclusions; absent authorization and localized
application failures fail the affected attempt while subsequent
independent scopes proceed. A configuration/implementation mismatch,
run identity failure, process cleanup failure or unexpected trusted
composition exception stops dispatch rather than risking other
executions. The function has no durable journal; a shared fatal
failure does not return a normal aggregate. Later run orchestration
must preserve safe evidence through its governed persistence boundary.

A dispatch is complete only when all enabled attempts report success.
This is an invocation outcome, not proof of account/namespace coverage,
permission to retain metadata or current repository eligibility. The
caller must apply current policy and authorization before consequential
work or durable retention. Preserve per-account observations for later
restriction, consolidation and checkout selection. The dispatcher
does not implement full coverage accounting, registry reconciliation,
or run status persistence. Execution is sequential; the existing
worker settings are not a mandate for parallelism. A future concurrency
policy must preserve independent credentials and process ownership.

## Considered Alternatives

- Hardcode GitHub and Gitea dispatch: rejected because runtime capability
  selection is authoritative and future implementations must not require
  application-core changes.
- One attempt for all namespaces visible to an account: rejected because
  it broadens scope and obscures individual failure and authority.
- Retry with another credential after a denial: rejected because access
  must be independently selected and authorized for each attempt.
- Treat all errors as local or stop all work on any failure: rejected
  because ADR-026 distinguishes independently safe work from shared
  integrity failures.
- Persist or consolidate results in this task: rejected because those
  decisions belong to later approved technical tasks.

## Consequences

Arbitrary compatible runtime implementations can serve multiple
installations and accounts through the same dispatch path. Sequential
execution trades throughput for clear scope and process ownership.
A caller must refresh authority before each grant and preserve protected
configuration and run identity; the dispatcher does not prove actual
endpoint permissions or prevent remote changes. Synthetic subprocess
fixtures exercise multiple installations, distinct account credentials,
partial results and failure isolation; reference adapter fixtures
remain part of the offline suite. No live compatibility follows.

## Compatibility and Migration

No deployment, registry or wire schema change. Existing configuration,
credential, registry and runner interfaces remain compatible. No new
CLI, dependency or automatic plugin installation.

## Open Questions and Follow-Ups

- #145 applies repository restrictions and records exclusions.
- #146 and #147 consolidate observations and select authorized access.
- #150 and #151 establish durable completeness and run outcomes.
- Verify representative authorized live forge behavior and permission
  boundaries separately.

## Related Decisions

- [ADR-007](ADR-007-discover-operator-installed-plugins-at-runtime.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-071](ADR-071-establish-typed-forge-configuration-and-scoped-selection.md)
- [ADR-077](ADR-077-establish-normalized-github-discovery-and-revision.md)
- [ADR-079](ADR-079-establish-normalized-gitea-discovery-and-revision.md)
