# ADR-079: Establish Normalized Gitea Discovery and Revision Observations

Date: 2026-12-04

## Status

Accepted

## Context

ADR-010 requires normalized multi-forge discovery with independently
scoped native identities. ADR-044 defines the common executable wire
contract. ADR-072 defines the source-policy predicate, ADR-077 establishes
the GitHub reference adapter, and ADR-078 supplies the independent Gitea
transport over shared HTTPS safeguards. Task #141 adds the corresponding
Gitea reference executable. Gitea exposes explicit empty and internal
repository flags, and its branch payload uses commit.id rather than
GitHub's commit.sha. Self-hosted deployments may use custom URL prefixes.

## Decision Drivers

- Preserve one common normalized wire shape and installation-scoped identity.
- Use only explicit account and namespace routes and approved HTTPS bases.
- Distinguish missing, unresolved and confirmed empty sources.
- Preserve partial observations without claiming complete work.
- Avoid adding vendor selection or REST fields to the application core.

## Decision

Reuse the existing Gitea transport and exact account identity verification.
The trusted caller independently authorizes the configured endpoints,
account, namespace, routes and per-attempt credential. Accept only one
namespace component using the Gitea login grammar. For the authenticated
canonical login, use GET /user/repos; otherwise require an exact organization
name from GET /orgs/{namespace}, accepting the documented legacy username
field when name is absent and rejecting inconsistent simultaneous fields.
Then use GET /orgs/{namespace}/repos. Do not broaden scope through public
user or search endpoints. Reject foreign owners even if the server returns
them, and declare incomplete coverage. Namespace membership and actual
remote permission/completeness remain independently verified conditions.

Normalize positive integral repository IDs directly to bounded decimal
strings, exact owner login, name, canonical path, clone URL beneath the
independently configured server base, and default branch. Require explicit
Boolean archived, fork, private, internal and empty fields. Normalize
private or internal to the common nonpublic flag. Missing flags fail
closed, rather than assuming a repository is public or nonempty. An
explicit object_format_name must be sha1 or sha256; absence selects the
legacy SHA-1 observation contract, never a guessed SHA-256 format.
The adapter never persists raw REST data or emits vendor-specific fields.

Use the common observation validator and the conservative bounded Gitea
pagination contract. Compare normalized repository metadata, empty flag
and object format from the original observation with matching detail reads
before and after branch observation. For a consistently observed explicit
empty flag, emit empty with no revision and do not request branches:
some servers do not expose branch listings for empty repositories.
For nonempty repositories, find the exact default branch using paginated
branch rows; validate commit.id as a full nonzero lower-case object ID
of the declared algorithm. Stop on a matching default branch. A missing
default branch, empty listing for a nonempty repository, missing source,
HTTP failure or incomplete page is not evidence of emptiness. Emit
unresolved listing metadata when revision evidence fails, with partial
coverage; discard observations with detected inconsistent detail metadata.
These checks do not establish a transactional remote snapshot. Explicit
revision resolution repeats the source identity, URL and default-branch
checks and refuses unresolved revisions. Checkout remains separate.

Preserve the ADR-077 bounded normalized response semantics: duplicate
native IDs or canonical paths make the whole response ambiguous, invalid
rows and failed pages make coverage partial, and independently valid rows
can survive incomplete paging. Limit results to 10,000 records and the
common response size. Use one validated correlated response and the
existing disclosure guard. Partial/failure exit one; success exits zero.
Malformed input that cannot safely be correlated yields no raw diagnostics.

Provide a Gitea console entry point and example operator-managed manifest
advertising discovery and revision resolution only. Keep vendor API
normalization in its own adapter, following ADR-077's evidence boundaries.
The shared HTTPS transport remains the shared security-sensitive request
boundary. No automatic installation, credential selection, source mutation,
checkout, core-specific dispatch or policy bypass is introduced.

## Considered Alternatives

- Reuse GitHub field mapping directly: rejected because Gitea's organization,
  visibility, emptiness and revision fields differ materially.
- Infer empty from HTTP 404 or an empty branch list: rejected because a
  missing, inaccessible or nonempty source with inconsistent branch evidence
  must not be interpreted as empty.
- Assume missing internal or empty flags are false: rejected because that
  can misclassify nonpublic or unavailable sources.
- Treat an object ID as SHA-256 by length alone: rejected because an explicit
  format declaration is needed for the nonlegacy format.
- Advertise checkout or embed Gitea-specific behavior in the core: rejected
  because separate tasks govern dispatch, checkout and policy enforcement.

## Consequences

The Gitea and GitHub adapters return the same bounded version-one protocol.
Independent fixture comparison verifies the common metadata shape. Gitea's
explicit empty metadata avoids relying on missing-branch responses.
Strict flag and canonical URL validation may reject responses from older or
differently configured servers; verify those versions before extending the
contract. Repeated detail reads consume API requests and cannot fence
remote changes. Synthetic tests, including the real transport over mocked
HTTPS and count-consistent pagination, do not establish live server
compatibility, actual credential permissions or coverage completeness.

## Compatibility and Migration

No core configuration, registry or wire schema changes. Operators must
install the executable under a trusted plugin root and verify the selected
package, interpreter, endpoints and server version. Legacy responses
lacking mandatory visibility or empty evidence fail closed. SHA-256
normalization is supported only when explicitly declared; actual checkout
support and live compatibility are not established.

## Open Questions and Follow-Ups

- Validate the representative self-hosted Gitea installation with separately
  authorized live integration evidence.
- Implement dispatch, source restrictions, overlapping observation
  consolidation and durable completeness separately.
- Implement exact checkout in #149 and verify object-format compatibility.

## References

- [Gitea authenticated repository listing](https://docs.gitea.com/api/operations/user-current-list-repos/)
- [Gitea organization lookup](https://docs.gitea.com/api/operations/org-get/)
- [Gitea branch listing](https://docs.gitea.com/api/operations/repo-list-branches/)

## Related Decisions

- [ADR-010](ADR-010-normalize-multi-forge-multi-account-repository-discovery.md)
- [ADR-012](ADR-012-adopt-application-owned-uuids-and-external-identity-bindings.md)
- [ADR-031](ADR-031-preserve-deployment-and-organizational-data-isolation.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-072](ADR-072-establish-explicit-repository-source-authorization-policy.md)
- [ADR-077](ADR-077-establish-normalized-github-discovery-and-revision.md)
- [ADR-078](ADR-078-establish-read-only-gitea-rest-transport.md)
