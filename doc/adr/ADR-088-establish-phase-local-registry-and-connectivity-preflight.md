# ADR-088: Establish Phase-Local Registry and Connectivity Preflight

Date: 2026-12-04

## Status

Accepted

## Context

Task #119 extends the local-only checks in ADR-059 with expected registry
integrity, the central scanner configuration path and authorized connectivity.
ADR-061 requires an independently expected registry identity. ADR-047 and
ADR-057 scope processing credentials to exact operations; a deployment
preflight does not have a real repository, generation or analyzer identity.
ADR-076, ADR-078 and ADR-087 supply reference HTTPS transports. DefectDojo
installed-version behavior and permission semantics remain unverified.

## Decision Drivers

- Preserve local-only behavior and phase independence.
- Refuse to proceed on corrupt, missing or uninitialized expected state.
- Check only applicable operator-managed paths and credentials.
- Require independent authority before resolving a probe credential.
- Avoid remote mutation, implicit endpoint selection and unsupported
  claims about integration readiness.

## Decision

Share the existing local check pipeline and its single effective settings
snapshot and storage observation with an explicitly composed extended
preflight. Keep the ADR-059 local-only API unchanged. Run extended checks
only after all required local checks pass. Use the RegistryReader port
and compose the JSON adapter with the independent expected registry UUID.
Read all observed records; uninitialized, missing, corrupt or invalid
state fails without initialization, repair or fallback. Require trusted
stable layout and appropriate reader/writer coordination or operator
quiescence. Preflight does not take a write lock or create registry state;
the storage probe retains its existing disposable operations.

For scan, use a trusted implementation-specific selector for each enabled
scanner's central YAML path. Require an existing canonical absolute,
nonempty, readable regular .yml or .yaml file without group or other
write permission, outside the storage, workspace and declared excluded
roots. Do not infer fields for arbitrary implementations. The reference
example uses config_path; the trusted composition selects its semantics.
Do not read, parse, execute, create or rewrite the YAML. Trusted ancestors,
stable publication, actual scanner interpretation and read-only mounting
remain independent obligations.

Connectivity is disabled by default. A supplied collaborator alone does
not enable it. When explicitly requested after successful registry and
applicable scanner checks, select each effective enabled forge account
for discovery or scan, or each effective enabled allowed consumer for
consume. Do not request scanner credentials, unrelated phases or disabled
accounts. A denied, unavailable or failed requested probe fails the
selected observation; continue independent applicable probes without
fallback or automatic retry. Record fixed diagnostic hints and one-based
instance and optional forge-account ordinals, never metadata or raw
exceptions. Missing probe implementations fail requested checks. Status
zero describes only selected checks, not overall operational readiness.

Define a separate read-only ProbeScope and exact ProbeTarget for trusted
preflight composition. The target identifies the deployment, phase,
configured instance, implementation, credential reference, forge
installation/account where applicable, exact GET URL and expected forge
login/native account identity. This refines ADR-047 and ADR-057 for
preflight only: do not fabricate processing OperationContext values or
reuse operational grants. A dedicated trusted authorization collaborator
must explicitly approve the current target before a dedicated
scope-enforcing resolver retrieves the current credential. Both must
independently enforce the current authorization boundary. Pass only that
credential in a redacted ChildEnvironment to the selected client; never
bind ambient variables, persist values, or provide credentials to scanner
code. The target is a consistency record, not an authorization token.
The production operator binding and CLI presentation remain #120.

Reference composition maps trusted installed plugin IDs to explicit
GitHub, Gitea or DefectDojo implementations; no vendor inference in the
application checks. For forge accounts use the existing identity-verifying
GET user with exact configured login and native ID. For DefectDojo require
an independently selected literal API-relative GET path per consumer;
do not assume an identity route or probe the import endpoints by default.
Use the ADR-087 guarded GET response only as evidence of successful
transport to the selected endpoint, not proof of authenticated identity
or write permission. The existing TLS, scope, response bounds and socket
timeouts apply; the caller must impose a whole-attempt deadline and
egress restrictions. No remote write, discovery inventory, checkout,
scanner execution, consumption or durable intent is performed.

## Considered Alternatives

- Always contact endpoints during local preflight: rejected because
  ordinary offline tests and unrelated phases must not bind credentials.
- Manufacture repository or generation identities for the existing
  operation grants: rejected because that weakens independent authority.
- Guess a DefectDojo identity endpoint or infer write access from a GET:
  rejected pending POC C and because read evidence is not write authority.
- Infer scanner-specific fields in the application or parse YAML:
  rejected because implementation-specific schemas own those semantics.
- Initialize or repair missing state automatically: rejected because a
  wrong mount or lost registry must fail closed.

## Consequences

Operators can detect selected local and remote prerequisite failures
without executing the processing phase. Explicit path and endpoint
selection is required; absent integration composition fails requested
checks. Registry observations do not establish complete historical
membership, distributed coordination or shared-storage durability.
Scanner path observations do not establish scanner compatibility.
Forge identity observations do not establish repository permissions;
DefectDojo GET success does not establish token acceptance by a protected
route, identity or import semantics. Synthetic fixtures exercise these
boundaries without live traffic.

## Compatibility and Migration

The local-only API and exit vocabulary are preserved. Check records gain
an optional one-based account ordinal; no deployment schema change,
third-party dependency or persistent data migration is introduced.
Production credential binding, CLI selection and diagnostics remain
separate from this use case.

## Open Questions and Follow-Ups

- #120 must expose explicit preflight selection and safe operator diagnostics.
- POC C must establish actual DefectDojo compatibility in an authorized
  disposable environment; shared-storage and scanner isolation require
  separate empirical verification.

## Related Decisions

- [ADR-013](ADR-013-establish-persistent-project-registry-and-lifecycle-management.md)
- [ADR-018](ADR-018-delegate-persistent-storage-provisioning-to-the-operator.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-059](ADR-059-establish-phase-aware-local-preflight.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-076](ADR-076-establish-read-only-github-rest-transport.md)
- [ADR-078](ADR-078-establish-read-only-gitea-rest-transport.md)
- [ADR-087](ADR-087-establish-scoped-defectdojo-http-transport.md)
