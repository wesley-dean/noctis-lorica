# ADR-057: Establish Explicit Environment Credential Bindings

Date: 2026-12-03

## Status

Accepted

## Context

ADR-028 requires external credential references, independent CLI deployment
support and scoped current-value resolution without Jenkins dependencies.
ADR-047 defines the application port, exact per-attempt grants and minimal
child environment. Task #116 implements a concrete environment provider
without broadening that contract or adding operational CLI commands.

## Decision Drivers

- Make secret injection explicit and independent of the orchestrator.
- Prevent collisions and accidental reads of unrelated environment variables.
- Preserve exact operation scope and deny before looking up credentials.
- Support rotation without caching or persisting secret values.
- Keep diagnostics and ordinary representations free of sensitive data.

## Decision

Supply a trusted deployment-local mapping of credential reference IDs
to parent environment variable names. Reference IDs follow ADR-039.
Each name must match NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]* and be at most
255 characters. Distinct reference IDs in the supplied mapping cannot
share one variable name. No automatic normalization, inferred name,
default token or lookup fallback is permitted. The operator must ensure
that bindings identify distinct authorized accounts and destinations as
appropriate; distinct names alone cannot prove distinct underlying secrets.

Compose a new EnvironmentCredentialProvider for each independently
authorized attempt. Require the exact CredentialGrant from ADR-047,
the explicit binding metadata and a live environment mapping injected
by trusted composition code. Select and retain only the bound variable
name from the metadata. Validate metadata without accessing environment
values. Standalone composition may explicitly supply os.environ;
the provider never imports it or chooses it implicitly. A deployment
must protect the environment source and binding metadata from untrusted
mutation and must not share an unauthorized mapping across deployments.

Resolve only if both the complete OperationContext and credential
reference exactly match the grant and a binding exists. Do not read
anything on mismatch or absent binding, including scanner operations.
Use one keyed environment lookup, without iteration, copying the
environment or reading unrelated values. Return the current string or
None on missing, non-string, denied or ordinary lookup failure. Do not
reflect exceptions or values. The existing builder validates transport
values and translates missing/invalid values into CredentialUnavailableError.
It exposes only the selected credential under NOCTIS_CREDENTIAL to
the authorized child. Do not pass the parent variable names or environment
through to subprocesses. The scanner path does not consult the provider.

The provider does not cache values. Reauthorize and construct a new
grant and provider for each retry. Changes in the injected mapping can
be observed on subsequent reads; a separately launched process cannot
rotate an already-running process's environment by changing its own
environment. Real Jenkins injection or secret refresh remains an
operator/composition responsibility. No claim is made about secret
revocation at the remote endpoint.

Use a constant redacted representation and reject ordinary pickle
serialization. The provider is not ordinary JSON data. This prevents
some accidental disclosure, not malicious introspection or memory
isolation. The injected mapping and returned string remain sensitive;
never persist them or convert them to diagnostic data.

No secret values or mapping are added to the deployment JSON schema,
run snapshots or CLI arguments. The explicit mapping is supplied at
the trusted composition boundary. Operational commands, Jenkins-specific
bindings, external authentication, authorization policy and broader
serialization guards remain separate work.

## Considered Alternatives

- Automatically converting reference IDs to uppercase names risks
  collisions and implicit binding to an unexpected credential.
- Resolving arbitrary variable names could expose PATH or unrelated
  process settings, or bypass scoped secret injection.
- Enumerating or copying the environment would unnecessarily expose
  unrelated credentials and retain stale values.
- A universal provider keyed only by reference would weaken the exact
  per-attempt context checks in ADR-047.
- Direct Jenkins API dependence would couple the core to one orchestrator.

## Consequences

A standalone composition boundary can inject environment-backed
credentials without altering the port or child environment builder.
Offline tests establish explicit scope, current-value reads, missing
reference failures and redacted diagnostics. Actual injection,
permissions, rotation, isolation and endpoint behavior require controlled
deployment evidence. The provider is not an independent authorization
engine; trusted grant issuance and current policy checks remain mandatory.

## Compatibility and Migration

The existing deployment JSON and credential-provider contracts are
unchanged. This defines the initial external environment binding
convention. Other secret providers may implement the same port without
using this convention. Incompatible changes require explicit review.

## Related Decisions

- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
