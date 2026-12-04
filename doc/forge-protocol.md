# Forge discovery and checkout protocol, version 1

[ADR-044](adr/ADR-044-establish-forge-discovery-and-checkout-contracts.md) governs these operations within the
[common executable protocol](plugin-protocol.md). The
[synthetic example pairs](forge-protocol-v1.example.json) demonstrate every
operation. They are fixtures, not observations from an actual forge.

## Shared identity and scope

Each operation is an exact capability token in the manifest and a common
envelope operation value: `discover_repositories`, `resolve_revision`, or
`checkout`. All common envelope fields, error codes, exit requirements and
transport bounds remain in force. The common configuration object is
integration-specific and must contain only relevant validated nonsecret
settings. The following operation-specific objects have closed field sets.

Every request parameter object includes a scope with exactly:

| Field | Meaning |
| --- | --- |
| forge_instance_id | Stable configured forge installation ID |
| account_id | Explicit configured access identity |
| namespace | Exact slash-separated namespace path, including nested namespaces |

The first two fields use the ADR-039 identifier grammar, 1–128 characters.
The namespace is a literal, not a pattern. The common instance ID identifies
the configured plugin instance, which is distinct from installation identity.
No scope declaration grants authority; the caller must independently validate
the selected instance, installation, account, namespace, endpoint and
credential scope. Authentication occurs within each operation using only
the authorized scoped environment.

Native repository IDs are opaque strings, not numbers. Compare the structured
pair of forge installation ID and native ID exactly. Account IDs identify
access, not projects. Project UUID assignment and deduplication across
observations remain application responsibilities.

## Discover repositories

Request parameters: `scope` only. The adapter enumerates all required pages
for that account and exact namespace, including an empty successful scope.
Do not interpret a failed page sequence as complete discovery.

Success or partial result fields:

| Field | Type and meaning |
| --- | --- |
| scope | Exact echoed scope |
| coverage | complete for success, partial for partial |
| repositories | Array of normalized repository records |

Every repository record contains:

| Field | Type and meaning |
| --- | --- |
| native_id | Opaque native repository ID string |
| namespace | Exact requested namespace |
| name | Single repository name component |
| canonical_path | Exact namespace/name string |
| clone_url | Restricted HTTPS clone URL |
| default_branch | String or null |
| source_state | resolved, empty, or unresolved |
| revision | Exact revision object or null |
| archived | Boolean observed archive attribute |
| fork | Boolean observed fork attribute |
| private | Boolean, true for any non-public visibility |

For resolved source, branch and revision are required non-null. For empty or
unresolved source, revision is null and the branch may be null. Empty means
confirmed empty, not a missing branch or unobserved revision. A complete
discovery can still contain unresolved source; do not scan it until resolved.
Do not invent unknown required flags.

Duplicate native IDs within a single response are invalid. Separate responses
for overlapping accounts may contain the same identity; preserve their access
references for later authorized reconciliation. Preserve array order, but do
not interpret it as priority. Complete empty and partial empty coverage have
different outcomes. Partial discovery can retain independently valid records
but remains incomplete; failure has null result. Missing visibility does not
imply deletion or reactivation.

### Negotiated repository page evidence

[ADR-084](adr/ADR-084-negotiate-page-evidence-and-aggregate-discovery-coverage.md)
extends discovery only when the installed manifest advertises the
discovery_pages_v1 feature and the request explicitly adds coverage_detail
with value pages-v1. The success/partial result then requires page_evidence
with exactly authentication, enumeration, reason and pages. Authentication is
verified or failed; enumeration is complete, incomplete or not_started.
Pages are sequential one-based records with number, outcome, rows and reason.
Received pages have nonnegative row counts; failed/not_attempted terminal
positions have null rows. Reasons are completed, authentication_failed, rate_limited, pagination_failed,
pagination_limit, transport_failed or observation_failed. Success requires
received counts to equal the normalized returned row count. Only normal
exhaustion establishes complete enumeration. Pre-enumeration authentication
or namespace failures may report empty partial evidence; null failures and
legacy responses have unknown page detail. No raw vendor metadata is included.
This extension is not an additional callable operation. Unnegotiated requests
and results retain their original closed field sets.

## Resolve revision

Request parameters: `scope`, `native_id`, `clone_url`, `branch`.
Success result: `scope`, `native_id`, `branch`, `source_state`, `revision`.
Scope, native ID and branch must echo the request exactly. State resolved
requires the exact commit revision; confirmed empty requires null revision.
An unavailable branch or unresolved nonempty source fails the operation.
Partial is invalid.

Revision objects contain exactly `algorithm` and `oid`. Supported lexical
formats are sha1 with 40 lower-case hex digits and sha256 with 64 lower-case
hex digits. All-zero IDs and abbreviated or moving references are invalid.
The adapter must verify actual commit identity and repository membership;
these representations do not prove either.

## Checkout

Request parameters: `scope`, `native_id`, `clone_url`, `revision`,
`workspace`. Success result: `scope`, `native_id`, `revision`, `workspace`,
all exactly equal to their request values. The workspace is allocated by
the caller. The plugin must check out and verify the exact requested commit;
no moving branch fallback. Partial checkout is invalid. Failure has null
result, and incomplete or mismatched workspaces must not be consumed.
No remote source mutation is permitted. Independently verify checkout and
workspace containment before scanning. Never execute repository-local hooks
or treat repository-provided executable settings as trusted configuration.

## Lexical rules

Unless otherwise specified, opaque metadata strings are 1–1,024 characters,
have no leading or trailing whitespace and contain no Unicode General
Category C characters (including controls, format characters, surrogates,
private-use and unassigned characters). No case folding or normalization
occurs. Each namespace/name component is at most 255 characters, is neither
dot nor parent, and contains neither slash nor backslash. Branch names are
metadata; actual Git invocation must independently validate ref syntax.

Clone URLs are at most 4,096 characters. Require literal https scheme, an
ASCII host composed of letters, digits, dots or hyphens, optional nonzero
decimal port within 1–65,535, and a nonempty path with slash-separated
components matching `[A-Za-z0-9._~-]+`. No empty, dot or parent components,
userinfo, query, fragment, percent escapes or backslashes. IPv6 literal,
SSH and encoded URL forms are outside the initial contract. This lexical
check is not a DNS, TLS, endpoint authorization or secret detector.
Workspace strings are at most 4,096 characters: absolute POSIX paths,
not root, without empty, dot, parent or backslash components. Lexical
validation does not establish actual containment or link safety.

Never include credential values in payloads, URLs, arguments or diagnostics.
The adapter must use approved endpoints, TLS verification and separately
scoped credentials. Do not display raw payloads or exception contexts.
Common validators cannot prove arbitrary nested values are secret-free.

## GitHub reference transport

[ADR-076](adr/ADR-076-establish-read-only-github-rest-transport.md)
provides the [GitHub read-only REST client](github-client.md), including
explicit identity verification and bounded pagination. It is adapter-local
and does not itself emit normalized forge responses or establish coverage.

The [GitHub discovery and revision adapter](github-forge.md) implements
these two operations using the reference transport. Checkout is not advertised.

The [Gitea discovery and revision adapter](gitea-forge.md) emits the same
version-one normalized observations using Gitea-specific API semantics.
Checkout is not advertised by either reference forge executable.

## Offline validation

```python
from noctis_lorica.forge_protocol import (
    parse_forge_request,
    parse_forge_response,
)

request = parse_forge_request(request_bytes)
response = parse_forge_response(response_bytes, request=request_bytes)
```

The pure validators reuse the common raw-envelope and correlation rules,
then validate the operation-specific objects. They do not authenticate,
enumerate, resolve or clone repositories, allocate workspaces, reconcile
projects or execute plugins. The common JSON schemas remain applicable;
the field tables and Python validator specify this capability layer.
Run `python -I -B tests/run_tests.py` for the synthetic fixture tests.

[ADR-085](adr/ADR-085-establish-exact-isolated-git-checkout.md) supplies the
[shared checkout implementation](checkout.md) and both reference adapters.
The reference implementations require the caller-owned private attempt
layout; the wire contract is unchanged.
