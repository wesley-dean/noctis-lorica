# ADR-044: Establish Forge Discovery and Checkout Contracts

Date: 2026-12-03

## Status

Accepted

## Context

ADR-010 requires common multi-forge, multi-account discovery semantics,
explicit authorization and coverage, and exact source revisions. ADR-012
separates application-owned project UUIDs from forge-scoped native IDs.
ADR-039 and ADR-041 establish plugin implementation and configured-instance
identities; ADR-043 establishes the common executable protocol. Task #101
defines the forge-specific payload contract and pure validation before actual
forge adapters, credential scoping, reconciliation or checkout exist.

The historical handoff illustrates possible operation names and normalized
metadata, but is not a released contract. Accounts may overlap in visibility;
a repository may be empty, moved, archived, private, a fork, or have an
unresolved revision. None of these observations alone establishes eligibility,
authorization, lifecycle changes, or successful security analysis.

## Decision Drivers

- Preserve source identity independently of account, name and location.
- Constrain discovery to explicitly authorized account and namespace scopes.
- Distinguish complete empty discovery, incomplete discovery, and empty source.
- Bind checkout to an immutable revision and a caller-allocated workspace.
- Keep vendor behavior, credentials, remote mutations and filesystem execution
  outside the common data validator.

## Decision

### Identity and authorization

Define version-one forge capabilities and operations `discover_repositories`,
`resolve_revision`, and `checkout`. Use their exact names in the ADR-043
operation field and manifest capability declarations. Do not introduce
standalone authentication or namespace-enumeration operations in this task;
each operation authenticates as needed with its separately authorized
account. Explicitly selected namespace scopes are the discovery inputs.
A future namespace-discovery capability must not implicitly authorize
new namespaces.

The common envelope instance ID identifies the configured plugin instance.
Each operation additionally carries a scope object with stable
`forge_instance_id`, `account_id`, and exact `namespace`. The forge
installation ID scopes native repository IDs regardless of account or
plugin implementation. The account ID references a configured access
identity; the namespace is a literal slash-separated path, potentially
nested, not a wildcard expression. Account and installation identifiers
use the ADR-039 identifier grammar. The selected plugin, installation,
account, endpoint, credential scope and namespace must be cross-checked
against resolved operator authorization before invocation. Visibility and
a matching scope object are not authorization grants.

Normalize native repository IDs to opaque strings and compare them exactly.
Do not coerce them to integers, case-fold them, or identify a repository by
its path. The structured pair of installation ID and native ID is the
external identity; account references identify access, not projects.
Application UUID assignment, conflict reconciliation, eligibility filtering,
exclusion precedence and deterministic account selection belong to their
governed application tasks. No lifecycle changes are inferred from these
documents.

### Discovery and coverage

One discovery invocation observes one explicit account and exact namespace.
The adapter owns authentication, namespace membership, pagination, and
provider-specific metadata normalization. The request parameters consist of
the scope. Successful and partial results echo that scope, report complete
or partial coverage respectively, and contain normalized repository records.
The common failure outcome has no result.

Each record includes native ID, namespace, name, canonical path, safe
clone URL, default branch, source state, revision, and archived, fork and
private flags. The namespace must match the requested namespace exactly,
and the canonical path must be the namespace followed by a slash and
the repository name. The flags are Boolean observations, not eligibility
decisions; private is true for non-public visibility, including restricted
internal visibility. Unknown required attributes must not be invented.
The [forge protocol specification](../forge-protocol.md) gives exact fields
and lexical constraints. Preserve record ordering without assigning meaning
to it. Reject duplicate native IDs within one discovery response. Equal
native IDs across accounts on the same installation remain separate access
observations of the same external identity; across installations they are
different identities. Cross-response deduplication is not performed here.

Only report complete coverage after all required pages and observations for
the requested scope have been obtained. A completed scope may return no
repositories. A failed page sequence can return partial coverage with
independently trustworthy records, including an empty record array; it must
not claim a successful empty inventory. A failure supplies no result.
The core must still independently check authorization, reconcile conflicts,
and aggregate coverage across all required scopes. Do not infer deletion
or reactivation from absence, failed authentication or incomplete visibility.

Source state is separately declared: resolved requires a default branch
and exact revision; empty requires a null revision and evidence of an
actually empty repository; unresolved requires a null revision and means
a revision has not been established. Empty and unresolved records may
carry an observed default branch or null. Successful repository enumeration
does not establish revision resolution or scan eligibility. A missing
branch is not by itself evidence that a repository is empty.

### Resolution and checkout

Revision resolution accepts an explicit scope, native ID, clone URL and
branch. A successful result echoes scope, native ID and branch, and reports
either a resolved exact revision or a confirmed empty repository with no
revision. An unavailable branch or unresolved nonempty source is a failure.
A partial response is invalid for this operation.

A revision is an object containing an explicit Git object-format algorithm
(sha1 or sha256) and the full lower-case hexadecimal object ID of the commit,
40 or 64 characters respectively, not all zero. It is never an abbreviated
hash, branch, tag, or moving reference. Lexical validity does not establish
object existence, commit type or repository membership. SHA-256 is a wire
representation choice, not a claim of deployed forge compatibility.

Checkout accepts scope, native ID, safe clone URL, exact revision, and an
absolute caller-allocated workspace. A successful result echoes scope,
native ID, exact revision and workspace. The adapter must verify the
authorized repository identity and the actual checked-out commit; do not
fall back to a branch tip or another repository. No partial checkout is
accepted. The caller must independently verify the actual workspace and
revision before scanning, isolate source from the trusted control plane,
and discard unusable partial workspaces. No remote repository mutation,
push, tag, branch creation, settings change or other write authority is
needed or permitted. Local writes are limited to the allocated workspace
and separately approved temporary resources. Do not run repository-provided
hooks or other executable configuration.

### Lexical and trust boundaries

Use a deliberately narrow version-one HTTPS clone URL representation:
ASCII hostname or IPv4-shaped host, optional valid nonzero port, and
nonempty slash-separated ASCII path components using letters, digits, dot,
underscore, tilde and hyphen. Reject userinfo, query, fragment, percent
escapes, backslashes, empty and dot components, and non-HTTPS schemes.
This excludes SSH, IPv6 literals and encoded clone paths from the initial
contract; extension requires reviewed justification. The lexical check
does not verify DNS, TLS, actual endpoint ownership, path authorization,
redirects or credential absence in otherwise legal strings. Adapters must
use controlled endpoints with TLS verification and avoid credential-bearing
URLs or redirects outside authorization. A syntactically safe URL is not
permission to access it.

Workspace paths are absolute POSIX paths, not the filesystem root, without
empty, dot, parent or backslash components. Caller-side allocation,
containment, link checks and isolation are separate requirements under
ADR-029. Names and branch metadata are data, not command arguments;
actual Git adapters must validate ref syntax and use safe explicit arguments.

Keep vendor-specific configuration inside ADR-043's configuration object,
subject to plugin-specific schema and operator policy. All operation-specific
parameter and result member sets are closed. No credentials belong in
payloads, URLs, arguments or diagnostics. Only authorized scoped environment
values are supplied by the independently governed credential boundary.
Common protocol outcome, exit, byte, timeout and diagnostic rules apply;
the forge validator does not launch processes or establish those properties.

## Considered Alternatives

- Combining all account observations into one invocation would require
  multiple credential scopes and make per-account failures harder to
  attribute. One account and namespace per operation allows independent
  bounded work and coverage aggregation.
- Treating native IDs as global numbers, names, or account-scoped identities
  would break renames, cross-installation isolation, or overlapping access.
- Treating empty repositories, missing pages, or unavailable branches as
  identical would falsely imply complete discovery or usable source.
- Allowing branch-based checkout fallback would invalidate exact revision
  provenance on retries or concurrent source changes.
- Supporting arbitrary Git transports or caller-supplied clone arguments
  would broaden the initial security surface without an MVP requirement.
  The narrower HTTPS representation is an explicit compatibility tradeoff.
- Embedding vendor-specific API responses would couple the core to forge
  products. Normalize at the adapter boundary and keep common data portable.

## Consequences

Forge developers have three explicit operation contracts and independently
testable data validation. Multiple access observations can be preserved
without inventing additional source identities. Empty and partial outcomes
remain distinguishable, while checkout must report the exact requested
revision and workspace.

The policy requires explicit namespace enumeration by the caller and
may exclude installations using other transports or URL forms. Actual
authorization, coverage, Git revision verification, credential isolation,
project reconciliation and filesystem containment are not established by
pure validation. Large inventories remain subject to ADR-043 response bounds.

## Compatibility and Migration

This is the first forge-specific payload contract. The common envelope,
manifest format, registry and CLI inventory are unchanged. Future changes
to operation shapes, URL transport policy or identity semantics require
reviewed compatibility treatment. No actual GitHub, Gitea or other forge
compatibility is claimed.

## Open Questions and Follow-Ups

Implement and verify authorized GitHub and Gitea adapters, account selection,
namespace policy, pagination, exact-revision workspace creation and project
reconciliation in their approved tasks. Validate actual URL, TLS and
credential behavior against the deployed integrations. Task #103 remains
blocked by Feature 3 #115; this contract does not implement or bypass it.
The synthetic executable conformance slice remains separate.

## Related Decisions

- [ADR-008](ADR-008-establish-versioned-language-independent-plugin-contracts.md)
- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-026](ADR-026-continue-independent-work-while-reporting-incomplete-runs-as-failures.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-039](ADR-039-establish-version-one-plugin-manifest-contract.md)
- [ADR-041](ADR-041-establish-plugin-registry-and-instance-selection.md)
- [ADR-043](ADR-043-establish-common-executable-plugin-protocol.md)
