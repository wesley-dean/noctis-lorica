# ADR-058: Establish Bounded Credential Disclosure Guards

Date: 2026-12-03

## Status

Accepted

## Context

ADR-028 prohibits credentials in request, response, diagnostic and
persisted metadata. ADR-038 and ADR-049 establish fixed diagnostic
categories and discard raw subprocess diagnostics. ADR-047 and ADR-057
restrict current credential access to independently authorized attempts.
ADR-054 distinguishes protected snapshots from redacted inspection.
Task #117 adds defense in depth without claiming that arbitrary strings
or raw report evidence are secret-free.

## Decision Drivers

- Reject recognized disclosures rather than silently change evidence.
- Preserve fixed actionable diagnostics and validated nonsecret metadata.
- Compare only credential values already available to authorized callers.
- Keep credential acquisition and storage independent of diagnostics.
- Bound additional validation and state its detection limits.

## Decision

Introduce a decoded JSON guard for bounded, already schema-validated
metadata. Reject literal substrings matching explicitly supplied current
credential strings in values or member names. At most 64 nonempty strings
of up to 16,384 characters may be supplied as a tuple. Never enumerate
providers or environment variables to collect credentials for checking.
Reject conventional secret-bearing object keys, including authorization,
proxy_authorization, cookie, set_cookie, x_api_key, x_auth_token, token,
access_token, refresh_token, password, secret, api_key, private_key and
client_secret. Compare keys case-insensitively with dash-to-underscore
normalization. External credential_id references remain valid metadata.

Reject conventional credential-bearing HTTP header lines at the start
of a string or following a line break. Inspect HTTP/HTTPS URL substrings
for userinfo and named sensitive query or fragment parameters, including
the above names and signature, x_amz_signature and x_amz_credential.
Inspect URL percent escapes once for known literal values and parameter
names. Do not return the inspected input or an extracted credential in
error messages. Bound traversal to one million visited nodes and depth
64, including object member names. This is not a replacement for existing
JSON type, numeric, size and schema validation.

In the invocation adapter, check decoded request metadata before resolving
a credential; after the builder returns, check again against the selected
current value before launch. Check the validated response against that
same value and the conventional structural checks before returning it.
Scanner invocations use the structural checks without acquiring any
credential. Translate rejections into the existing request/response
protocol failure categories. A rejected response does not establish
absence of remote effects. Preserve raw stderr discard, bounded process
transport, and fixed exception diagnostics.

Apply the guard to the complete protected snapshot document before
canonical encoding. Callers may supply already-known credential values
explicitly; the snapshot never resolves credentials itself. Rejection
is a configuration snapshot failure rather than a partially redacted
record. Preserve canonical bytes and digest for accepted records and
retain the separate redacted inspection projection.

Optional diagnostic context remains caller-approved metadata. When a
caller supplies known values, suppress the entire context if the guard
rejects it. Retain fixed codes and messages, never sanitize raw exception
text for reporting. Do not serialize sensitive attempt responses as
diagnostics. No new wire protocol, secret acquisition, persistence or
raw report processing is introduced.

## Considered Alternatives

- Pattern-replacing arbitrary text could miss transformed secrets or alter
  evidence without an explicit failure.
- Reading every secret to check a record would violate least privilege.
- Removing known matches from a protected snapshot would change the
  effective input and break provenance.
- Treating all URLs or opaque identifiers as unsafe would remove legitimate
  metadata needed for reproducibility and downstream operations.

## Consequences

Recognized disclosures fail closed. Literal substrings may also reject
coincidental matches, particularly with short credential values. Unknown
credentials, alternative encodings, split strings, arbitrary HTTP header
names, non-HTTP URLs and other unrecognized credential representations
may evade detection. A successful guard is not proof of secret absence,
and does not replace trusted schema/endpoint validation or isolation.
The check is not applied to raw scanner evidence; protection of that
evidence and actual live secret injection remain operator obligations.
No claim is made about memory zeroization or malicious installed plugins.

## Compatibility and Migration

Accepted nonsecret documents retain the existing version-one shape and
canonical encoding. Previously accepted credential-shaped metadata may
now fail, intentionally. Caller-supplied known-value checking is
optional for snapshots and diagnostic context, and does not grant
permission to obtain additional secrets. No new runtime dependencies.

## Related Decisions

- [ADR-009](ADR-009-execute-plugins-as-independent-processes.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-038](ADR-038-establish-cli-exit-status-and-diagnostic-boundary.md)
- [ADR-047](ADR-047-establish-scoped-credential-provider-and-child-environment.md)
- [ADR-049](ADR-049-establish-normalized-plugin-diagnostics-and-attempt-outcomes.md)
- [ADR-054](ADR-054-establish-protected-configuration-snapshots-and-redacted-inspection.md)
- [ADR-057](ADR-057-establish-explicit-environment-credential-bindings.md)
