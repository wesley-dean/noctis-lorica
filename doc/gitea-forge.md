# Gitea normalized discovery and revision adapter

[ADR-079](adr/ADR-079-establish-normalized-gitea-discovery-and-revision.md)
governs the reference executable. Use the
[Gitea transport settings](gitea-client.md) and the
[example manifest](gitea-forge-plugin.example.json). Install the generated
noctis-gitea-forge console script under bin/noctis-gitea-forge with the
manifest copied to plugin.json in a trusted installation directory.
The operator manages installation and the trusted Python interpreter;
see [plugin discovery](plugin-discovery.md).

The adapter reads one version-one forge request and emits a single
correlated response. Only the exact authenticated personal namespace or
an explicitly verified organization is supported. No broad enumeration,
public-user fallback or nested Gitea namespace is inferred. Use the
configured server/API URLs, including approved custom port and prefix,
and the selected scoped credential. Every observed owner and clone URL
must match the requested namespace and configured clone base.

Native repository IDs are preserved as decimal strings. Explicit archived,
fork, private, internal and empty Boolean fields are required; private
or internal is nonpublic. Missing flags or unsafe metadata fail closed.
The empty flag must agree with matching current detail observations before
empty is emitted. Nonempty repositories require an observed matching
default branch and full commit.id; an absent branch or failed read is
unresolved, not empty. An explicit SHA-256 object format uses a 64-digit
OID; legacy omitted format requires SHA-1. Discovery and revision resolution
perform no Git object checkout. Repository metadata and relevant Gitea flags are checked around
revision reads, which cannot establish atomic remote state.

Count-consistent paging and normalized record limits apply. Invalid rows,
missing revisions and incomplete paging produce partial coverage; duplicate
identities invalidate the response. Current authorization, core repository
patterns and actual remote permission/coverage remain separate boundaries.

Run `python -I -B tests/run_tests.py` from the repository root. Offline
fixtures compare vendor-normalized observations, distinguish empty and
unresolved states, exercise changes and missing flags, preserve large IDs
across installation scopes and compose actual paging over synthetic HTTPS.
Live compatibility and source object verification remain outstanding.

## Exact checkout

The [shared checkout boundary](checkout.md) now supplies the checkout
capability under ADR-085. Install the updated executable and manifest
together; the reference plugin requires Git. Exact recorded objects are
retrieved without moving branch fallback. Live compatibility remains unverified.
