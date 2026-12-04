# Scoped credentials and child environments

[ADR-047](adr/ADR-047-establish-scoped-credential-provider-and-child-environment.md) governs this application-owned
credential boundary. The provider is injected; no concrete backend
or plugin process runner is implemented here.

## Invocation context

Every OperationContext identifies deployment_id, instance_id, kind,
operation and request_id. Use an independently authorized request and
a new request ID for each attempt.

| Kind | Additional fields |
| --- | --- |
| forge | forge_instance_id, account_id, namespace; native_id for resolve_revision and checkout |
| scanner | project_id, generation_id |
| consumer | project_id, generation_id, scanner_instance_id, analyzer_id |

Fields for other kinds are prohibited. Native IDs are opaque and
case-sensitive; application identifiers follow ADR-039 and UUIDs follow
ADR-045. Exact namespaces are literal paths, not wildcard permissions.
The context alone does not confer authority. The trusted caller must
authorize the entire operation, selected executable, source and
destination policy and relevant effective configuration, including
current disable and lifecycle restrictions.

A CredentialGrant pairs the exact operation context with the configured
credential_id. It is a trusted application consistency record, not
a cryptographic proof or policy engine. Forge and consumer operations
require a matching grant, reference and injected provider; scanner
operations prohibit grants and references. No automatic fallback exists.

## Provider interface

The CredentialProvider protocol exposes resolve(credential_id, *,
context). Return the current authorized secret string or None if unavailable
or unauthorized. The caller rechecks current scope and the provider must
enforce its own authorization. The builder does not cache values; it resolves
afresh for each attempt. Provider exceptions become a fixed unavailable
error without raw exception data. The initial secret representation is
nonempty UTF-8, at most 16,384 bytes, with no NUL, CR or LF.

## Environment construction

The only allowed nonsecret names are PATH, HOME, TMPDIR, LANG and LC_ALL.
Every value is supplied explicitly; omission inserts nothing. PATH entries,
HOME and TMPDIR are absolute non-root lexical POSIX paths, with no empty,
dot, parent or backslash components. Locale values match
`[A-Za-z0-9][A-Za-z0-9._@-]*`. Values are at most 4,096 characters without
edge whitespace or Unicode category C characters. All other names fail
closed. Verify path trust and nonsecret contents separately. Omission of
a setting does not prevent child programs from using their own defaults.

After checking authority and nonsecret settings, the builder injects
exactly one resolved value as NOCTIS_CREDENTIAL for forge or consumer
operations. The scanner receives only the permitted nonsecret mapping
and never consults the provider. No inherited environment, arbitrary
secret-name injection, or automatic credential selection is performed.

The returned ChildEnvironment is a sensitive mapping for immediate
subprocess use. Its representation is redacted and direct JSON and pickle
serialization fail. Never explicitly extract values for logs or persisted
data. These defenses are not a sandbox or guaranteed memory erasure.

## Example

This illustrates the application interface, assuming a separately trusted
provider and a grant issued after current authorization. It is not a
working integration or a method for authorizing arbitrary requests.

```python
from noctis_lorica.credentials import build_child_environment

environment = build_child_environment(
    authorized_context,
    nonsecret={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
    credential_id=approved_reference,
    grant=approved_grant,
    provider=trusted_provider,
)
```

Use the mapping only for the intended invocation's child environment.
Never put a credential value into the request JSON, command arguments,
metadata or diagnostics. The process runner must correlate the actual
validated request and selected instance to the authorized context.
On retry, authorize anew and obtain current credentials.

## Verification and scope

Run `python -I -B tests/run_tests.py` for synthetic scope, denial,
rotation, failure, scanner isolation and representation tests. No real
credential is used. The builder verifies local consistency, not actual
remote permissions or isolation. Concrete providers, full diagnostic
and serialization guard coverage, and subprocess execution remain
separate tasks.

## Environment-backed provider

[ADR-057](adr/ADR-057-establish-explicit-environment-credential-bindings.md) establishes an explicit reference-to-variable
mapping supplied by trusted deployment composition. For example:

```python
from noctis_lorica.environment_credentials import EnvironmentCredentialProvider

bindings = {
    "forge-personal": "NOCTIS_SECRET_FORGE_PERSONAL",
    "dd-local": "NOCTIS_SECRET_DD_LOCAL",
}
provider = EnvironmentCredentialProvider(
    grant=authorized_grant,
    bindings=bindings,
    environment=operator_injected_environment,
)
```

The names must use the reserved NOCTIS_SECRET_ prefix, followed by
an uppercase ASCII letter or digit and optional uppercase letters,
digits and underscores, with a total length of at most 255 characters.
Reference IDs must use ADR-039 syntax. Distinct references cannot share
a variable name in the mapping. The operator supplies actual values
outside JSON configuration, command arguments and logs. Standalone
composition may explicitly inject os.environ; no ambient default exists.

Construct a new provider from the independently authorized grant for
each attempt. A mismatched reference or context reads nothing. A matching
request reads only its bound variable, with no cache or fallback. The
existing builder checks the returned value and reports missing or invalid
values using CredentialUnavailableError. Only NOCTIS_CREDENTIAL reaches
the authorized child; scanner work receives no credential from the builder.

Rotation is observed from the injected mapping on a fresh read. Updating
another process's environment does not refresh an existing process. Actual
secret injection, remote permissions and deployment separation remain
operator obligations. The provider's representation is redacted and it
rejects pickling; this is not memory isolation or universal secret detection.
Operational CLI/Jenkins composition and live authentication are not yet
implemented by this adapter.

## Disclosure guards

[ADR-058](adr/ADR-058-establish-bounded-credential-disclosure-guards.md) rejects recognized credential disclosures in
validated request/response and protected snapshot metadata. The runner
checks the current selected credential without acquiring unrelated
values. Known literal substrings, conventional credential fields and
HTTP header/URL credential shapes fail closed. Unknown or transformed
values can evade the guard, and coincidental matches can be rejected.
Do not use it as proof of secret-free data or process isolation.
