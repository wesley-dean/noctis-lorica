# ADR-089: Establish Preflight CLI and Independent Operator Authority

Date: 2026-12-04

## Status

Accepted

## Context

Task #120 exposes the phase-local checks from ADR-059 and ADR-088 at the
existing console boundary. ADR-038 defines status and diagnostic rules.
ADR-047 and ADR-057 require independent scoped credential resolution.
Deployment configuration alone cannot authorize its own destinations.
No production scanner, DefectDojo compatibility or shared-storage
deployment has been empirically verified.

## Decision Drivers

- Preserve local-only defaults, explicit phase selection and stable statuses.
- Provide actionable text and versioned machine-readable observations.
- Separate operator-approved endpoints and credential bindings from
  candidate deployment settings.
- Prevent unrelated credential access, implicit endpoint selection and
  argument or exception disclosure.

## Decision

Register noctis preflight with one explicit phase (discovery, scan or
consume), configuration path, independently expected storage and registry
UUIDs, repeatable trusted executable directories, text or JSON output,
and the existing optional nonsecret configuration overrides. No phase
execution, initialization or repair occurs. Operators supply trusted
storage and registry read conditions, including quiescence or applicable
coordination. Help and parser failures access no application resources.

Connectivity requires an explicit flag and a separate protected operator
authority JSON file. The file may also be supplied for offline schema
selection. Read it through the existing bounded strict JSON reader;
require root or effective-user ownership and no group/other write.
The operator controls ancestors, publication, file selection and
administrative authority. File mode and exact comparison do not establish
authenticity against a malicious owner or process. Do not accept secrets
as arguments or persist them in this policy.

Version one has closed top-level fields schema_version, implementations,
defectdojo_paths and probes. Map trusted plugin IDs explicitly to github,
gitea, defectdojo or megalinter. Map consumer instance IDs to independently
selected literal GET paths. Each probe record contains the exact phase,
deployment, instance, plugin, kind, credential reference, applicable
forge installation/account, HTTPS GET URL, expected forge login/native ID
and one reserved environment variable name. Consumer-only null fields
remain explicit. No wildcard or fallback is permitted. Reject duplicate
scope or ambiguous reference/variable ownership. The same exact account
may reuse its binding across discovery and scan. The authority file is
independent of the deployment document and is not a processing grant.

The composition selects only explicitly mapped reference schema validators.
Unmapped implementations may use empty settings; no permissive schema
bypass exists for nonempty settings. The initial MegaLinter preflight
schema is intentionally limited to image, tag and absolute config_path;
it validates lexical metadata only and selects the central YAML under
ADR-088. Actual scanner schema, image compatibility and isolation remain
Feature 6 work. Other inspection commands remain unchanged.

After explicit connectivity opt-in, use ADR-088 ReferenceConnectivity.
Authorize and resolve by exact comparison against the independently
loaded policy, then retrieve only the selected current environment
variable. No environment enumeration, cache, fallback, variable
inference or fabricated operational scope occurs. No scanner credential
is selected. Offline mode does not construct a connectivity probe.
The existing recognized nonsecret override variables are distinct.
Require externally enforced whole-command deadline and authorized
network egress for live use; HTTP socket timeouts alone do not suffice.

Render the fixed check records, including instance/account ordinals.
Text is the default. Version-one JSON contains phase, passed, exit_status,
connectivity and checks. Connectivity is not-requested, not-reached or
checks-reported; the last describes reported checks, not proof that all
network attempts occurred. Return ADR-038 statuses; a failed completed
report remains available on stdout (including JSON) with a fixed stderr
diagnostic. Invalid arguments use status two, configuration errors
status three, and other failed required checks status one. Errors before
a report exists use the existing safe CLI boundary; no promise of JSON
in those cases. Never render raw configuration, authority metadata,
credential values, paths, endpoint values or raw errors.

## Considered Alternatives

- Let the deployment settings authorize their own credential access:
  rejected because endpoint modification could redirect credentials.
- Accept token values or inferred environment names in arguments:
  rejected because of disclosure and authority ambiguity.
- Always contact endpoints: rejected because local checks and help must
  remain independent of external services and unrelated secrets.
- Treat omitted or unreachable checks as successful connectivity:
  rejected because incomplete required checks cannot imply readiness.
- Introduce a universal plugin schema and scanner runtime validation:
  rejected as beyond this CLI task and without empirical evidence.

## Consequences

The operator can inspect applicable checks without live integrations
and request explicit read-only probes using independent bindings.
This adds one operator policy file and requires explicit reference schema
selection for nonempty settings. It does not certify actual credentials'
remote permission scope, DefectDojo identity, scanner compatibility,
registry completeness or shared-storage durability. Tests exercise
synthetic HTTP and local filesystem state only. Actual network deadline
enforcement is delegated to the external supervisor.

## Compatibility and Migration

No existing command or deployment JSON schema changes. The CLI adds
preflight and a separately versioned operator authority and report
contract. No new runtime dependencies or persistent-state migration.

## Open Questions and Follow-Ups

- POC C and shared-storage/scanner POCs remain necessary for deployment
  claims. Later scanner tasks may refine the preliminary schema.
- Deployment packaging and supervised invocation remain separate.

## Related Decisions

- [ADR-004](ADR-004-establish-independently-executable-processing-phases.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-051](ADR-051-establish-bounded-deployment-configuration-loading.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
- [ADR-059](ADR-059-establish-phase-aware-local-preflight.md)
- [ADR-061](ADR-061-establish-read-only-json-project-registry.md)
- [ADR-088](ADR-088-establish-phase-local-registry-and-connectivity-preflight.md)
