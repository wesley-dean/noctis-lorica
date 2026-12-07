# GitHub normalized discovery and revision adapter

[ADR-077](adr/ADR-077-establish-normalized-github-discovery-and-revision.md)
governs the reference executable. The existing
[GitHub client](github-client.md) settings and scoped credential environment
apply unchanged. The [manifest example](github-forge-plugin.example.json)
advertises discovery, revision resolution and exact checkout.

Install the generated noctis-github-forge console script in an operator
controlled plugin installation under bin/noctis-github-forge, with the
example manifest copied to plugin.json. Ensure its interpreter and package
installation are trusted and compatible; see [plugin discovery](plugin-discovery.md).
Nothing is installed or discovered automatically by this adapter.

The executable accepts one version-one forge request on stdin, and emits
one correlated response on stdout. The caller independently authorizes
the exact account, namespace, endpoint and credential. The authenticated
user's exact canonical namespace uses owner enumeration; other namespaces
must identify as organizations. Nested GitHub namespaces and unrelated
personal namespaces are rejected.

Repository native IDs are decimal strings, not common-envelope integers.
Owner, full name and clone URL must agree exactly with the requested
namespace and configured server base. Internal visibility is nonpublic.
Repository metadata is checked around branch reads. A matching default
branch yields the full commit SHA; only a complete empty branch listing
establishes empty. A missing or unavailable default branch is unresolved.
Explicit revision resolution checks the requested native ID, URL and
default branch again. Discovery and revision resolution do not check out or mutate source.

Partial results retain independent valid observations and explicitly
signal incomplete work. Duplicate normalized identities invalidate the
response. The adapter does not evaluate core repository patterns, infer
permission to retain/export evidence, establish complete remote account
coverage or guarantee atomic remote snapshots. Strict pagination may
reject canonicalized server links; actual compatibility remains unverified.

Run the offline suite using `python -I -B tests/run_tests.py`. Fixtures
exercise normalization, large IDs, identity changes, empty/unresolved
branches, unsafe metadata and partial paging. Live GitHub.com behavior
requires separate authorized validation.

## References

- [GitHub repository REST endpoints](https://docs.github.com/en/rest/repos/repos?apiVersion=2022-11-28)
- [GitHub branch REST endpoints](https://docs.github.com/en/rest/branches/branches?apiVersion=2022-11-28)

## Exact checkout

The [shared checkout boundary](checkout.md) now supplies the checkout
capability under ADR-085. Install the updated executable and manifest
together; the reference plugin requires Git. Exact recorded objects are
retrieved without moving branch fallback. Live compatibility remains unverified.

## Bounded live GitHub.com observations

Task #225 records the [December 7 empirical evidence](../tests/fixtures/empirical/github/README.md)
for the installed reference adapter, repeated discovery, exact repository
policy selection and verified checkout of three designated public repositories.
The result does not establish managed-runtime or multi-account qualification.
