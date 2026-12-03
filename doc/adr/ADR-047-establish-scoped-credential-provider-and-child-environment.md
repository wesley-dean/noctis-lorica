# ADR-047: Establish Scoped Credential Provider and Child Environment

Date: 2026-12-03

## Status

Accepted

## Context

ADR-003 assigns credential resolution to an application-owned port.
ADR-009 and ADR-028 require independently executed plugins to receive only
operation-authorized credentials through a minimal child environment.
ADR-031 separates deployment and organizational authority. ADR-043 defines
the per-attempt request identity and prohibits credentials in envelopes.
ADR-044 and ADR-045 define the forge and observation operation scopes.
ADR-046 declares external credential references on forge accounts and
consumer instances, with no scanner credential field.

Task #115 establishes the port and the environment builder, not a concrete
credential backend, full authorization engine or process runner. The owner
explicitly authorized #108 and #115 to unblock Feature 2.

## Decision Drivers

- Resolve current externally managed secrets without making the application
  depend on Jenkins or integration-specific APIs.
- Bind resolution to an exact deployment, configured instance, operation and
  authorized access scope, rather than a globally usable credential name.
- Prevent scanner credential injection and ambient parent-environment copying.
- Make accidental disclosure less likely while acknowledging that a process
  environment is not a sandbox or protected secret store.
- Permit deterministic offline verification without real credentials.

## Decision

### Operation context and grants

Define immutable OperationContext and CredentialGrant records in the
application-owned credentials module. A context identifies a deployment,
configured instance, plugin kind, supported operation, and the unique
request ID for one invocation attempt. The supported operations are those
established by ADR-044 and ADR-045; unknown operation/kind combinations
fail closed.

Forge contexts require installation ID, account ID and exact namespace.
Revision resolution and checkout additionally require the opaque native
repository ID; discovery does not accept a repository ID. Scanner and
consumer contexts instead require project and generation UUIDs. Consumers
also require the originating configured scanner instance and opaque native
analyzer ID, so different streams remain distinct. Reject fields belonging
to another kind. Application identifiers follow ADR-039; native IDs retain
their original case and representation. UUIDs use the ADR-045 form.
Namespaces are literal exact paths with valid nonempty components, not
wildcard authorization patterns.

The trusted application authorization boundary must establish current
authority for the entire request, including effective configuration, enabled
state, actual selected instance, source scope, lifecycle, exact revision,
approved endpoints, artifact and destination policy as applicable. It then
issues a grant pairing the operation context and configured credential
reference. The builder requires an exact grant/context/reference match.
A grant is a consistency record, not cryptographic proof, a security
capability that untrusted code can be permitted to construct, or a policy
engine. The invocation layer must bind it to the actual validated request,
executable selection and independently authorized settings. A request ID
does not by itself establish replay protection; issue a fresh context and
grant for each retry and recheck current authorization.

### Provider port

Define CredentialProvider.resolve(credential_id, *, context) returning
the current secret string, or None when unavailable or unauthorized.
Implementations must enforce their own reference and context authorization;
there is no fallback to another account, destination or ambient value.
A provider can raise an ordinary exception on failure. The builder
converts ordinary provider failures to a fixed unavailable category without
reflecting exception text or retaining the provider exception as its
implicit cause. Process-control exceptions are not intercepted.

Each authenticated forge or consumer attempt requires one configured
reference, its matching grant, and an injected provider. Resolve afresh
only after all environment and authority checks pass. There is no cache.
A scanner cannot construct a credential grant, supply a reference, or
receive a credential from this builder. Even if a provider is supplied,
it is not consulted for scanner work.

The initial provider value is an opaque, nonempty UTF-8 string of at most
16,384 encoded bytes, without NUL, carriage return or newline. Preserve
the value exactly; do not trim, parse or normalize it. This is a
transport representation for initial token-based integrations, not
support for every credential format or authentication mechanism.
Missing, invalid or inaccessible credentials fail affected work with
a fixed application error. No credential value is placed in a request,
CLI argument, configuration, manifest, checkpoint or diagnostic.

### Minimal environment

Construct a fresh mapping from explicitly supplied nonsecret values,
never from inherited parent variables. The initial allowed names are
PATH, HOME, TMPDIR, LANG and LC_ALL. All are optional; no ambient or
built-in values are inserted. Paths must be absolute non-root lexical
POSIX paths without empty, dot, parent or backslash components; each PATH
component is subject to the same rule. Locale names use a restricted
ASCII token form. Each supplied value is nonempty, at most 4,096
characters, has no edge whitespace, and excludes Unicode category C
characters. Reject other names, including loader, shell-startup, language
runtime and arbitrary credential variables. Actual path ownership,
containment, executable resolution, and approved nonsecret contents remain
caller obligations. Lexical checks cannot detect secrets placed in
otherwise permissible values.

Expose the single resolved credential under the fixed environment name
NOCTIS_CREDENTIAL for authenticated forge and consumer invocations only.
There is no caller-selected secret name and no direct injection via the
nonsecret mapping. Adapters read that single value and are responsible
for appropriate operation-scoped authentication without placing it in
URLs, child command arguments or other unauthorized environments.
Additional credential slots or nonsecret environment names require
reviewed extension of this contract, not unrestricted passthrough.
An omitted PATH or HOME does not guarantee that a child runtime will
avoid its own default search or configuration mechanisms.

Return a sensitive ChildEnvironment mapping suitable for immediate
subprocess use. Its representation is fixed and redacted, it is not
directly JSON serializable, and pickling is rejected. The mapping copies
its inputs and does not offer public mutation. Explicit access necessarily
reveals its values to trusted process construction; a caller can still
extract or disclose them. Do not log it, convert it to persisted data,
or retain it beyond the attempt. This is defense against accidental
disclosure, not memory isolation, zeroization, or protection against
malicious Python callers or plugins.

### Boundaries and failure handling

Separate invalid authority, unavailable credential, and invalid explicit
environment errors. All use fixed diagnostics and application-owned
error categories under ADR-038. Do not include raw reference values,
provider output, environment values or chained causes in operator messages.
Broader serialization guards and safe diagnostics remain #117.
Concrete environment-injected provider integration remains #116.
Process launch, bounds, request correlation, child cleanup and actual
environment passing remain #103. Trusted plugins can read the secrets
they receive; deployment isolation and least-privilege external
credential permissions remain essential. No actual remote authority or
OS-level isolation is established by these records and tests.

## Considered Alternatives

- Inheriting the parent environment and removing known secret names was
  rejected because new or unexpected variables would escape a denylist.
- Resolving a credential solely by its reference was rejected because
  names do not establish deployment, account, destination or operation
  authority.
- Permitting arbitrary secret variable names or multiple credential
  values would weaken inspection and separation before a demonstrated
  integration requirement exists.
- Embedding credentials in JSON or argv would violate the established
  transport and persistence boundary.
- Implementing a Jenkins-specific provider or a complete policy engine
  in this task would cross the approved task and architecture boundaries.
- An ordinary publicly mutable dictionary would invite accidental
  logging and serialization. A minimal sensitive mapping provides
  additional defense in depth while preserving process interoperability.

## Consequences

The application has a vendor-independent credential port and an
explicitly scoped environment builder. Offline tests can establish
that mismatched grants fail before resolution, current values are
requested per attempt, and scanner environments do not receive provider
credentials or unrelated parent values. The initial narrow environment
and single-value credential format are compatibility choices; actual
adapters must demonstrate their sufficiency. Real credential handling,
authorization and process isolation require independently verified
implementation and deployment controls.

## Compatibility and Migration

This is the first credential-provider and child-environment contract.
It does not change deployment configuration or plugin JSON wire formats.
The initial environment name and provider signature are new contracts.
Any incompatible change requires review. No new runtime dependency,
imported standards change, or ruleset modification is introduced.

## Open Questions and Follow-Ups

After #115 merges, resume Feature 2 #103 and verify actual subprocess
environment isolation and cleanup. Complete concrete provider and
serialization guard work in #116 and #117 when authorized. Review
adapter-specific authentication, trusted paths and least-privilege
permissions through controlled integration evidence.

## Related Decisions

- [ADR-003](ADR-003-adopt-clean-architecture-and-a-plugin-based-microkernel.md)
- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-045](ADR-045-establish-scanner-and-consumer-capability-contracts.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
