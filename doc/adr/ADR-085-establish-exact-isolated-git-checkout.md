# ADR-085: Establish Exact Isolated Git Checkout

Date: 2026-12-04

## Status

Accepted

## Context

ADR-020 requires exact source provenance. ADR-028 and ADR-029 separate
checkout credentials, untrusted source and scanner execution. ADR-044
defines the exact revision/workspace wire contract. ADR-074 rechecks
current lifecycle and authorization, and ADR-083 selects an admitted
checkout access reference. Task #149 implements the shared retrieval
boundary and reference adapter checkout capability.

## Decision Drivers

- Fetch the recorded immutable commit even if the default branch advances.
- Independently revalidate native repository identity and actual local HEAD.
- Protect credentials and trusted orchestration from source configuration.
- Make failed workspaces unusable and clean up locally owned temporary data.
- Keep vendor-specific REST verification out of application dispatch.

## Decision

Use the existing checkout operation and selected admitted access reference.
The application context manager owns a private exclusive temporary attempt
directory under an explicitly supplied local scratch root, separate from
the trusted control directory. The scratch root, ancestors, tool path and
installed plugins are operator-controlled. Require canonical private
directories owned by the effective UID. Allocate a fresh source directory
and reserve sibling Git metadata and empty home directories. The caller
must prevent concurrent access and enforce filesystem, process, network
and disk resource isolation. This is not an OS sandbox.

Apply the ADR-074 coordinated current lifecycle/authorization guard to
the exact project, source, selected account and request. Current observed
metadata and access must match the intended source; current configuration
must still name the selected reference. Select the pinned compatible
runtime implementation and obtain a new independently authorized grant
for the full request, including exact revision, URL and allocated workspace.
Callbacks under coordination are trusted local checks, not remote reads.
Invoke once after successful release using the existing runner/provider.
No automatic fallback or credential probing occurs.

The GitHub and Gitea reference adapters authenticate through their existing
scoped REST transports. Validate the exact namespace, native ID, clone
base and repository metadata before and after retrieval. GitHub uses
SHA-1; Gitea accepts the explicitly declared format or legacy SHA-1.
No branch-tip comparison substitutes for the recorded immutable revision.
An observable changed identity or metadata fails the operation. These
checks cannot fence intervening remote changes or prove a transactional
remote snapshot.

Share a Git CLI implementation without a new Python dependency. Require
an operator-approved Git executable on the explicit trusted search path;
advertise git as a reference plugin executable prerequisite. Initialize
fresh bare metadata with no templates and the requested object format.
Fetch the exact full object ID with depth one, no tags, no submodules,
no automatic maintenance and no moving-ref fallback. If the server will
not serve that object, fail; do not broaden retrieval to branch tips.
Require a commit object and detached exact HEAD. Use explicit Git metadata
and worktree paths. Disable system/global config, hooks, credential helpers,
interactive prompts, redirects, proxy discovery, non-HTTPS transports,
replacement objects and automatic maintenance. Do not inherit ambient
Git settings. Use the configured canonical login and selected credential
as HTTP Basic authentication in a fetch-only URL-scoped configuration
environment value, not in arguments, URLs, persistent config or output.
Discard Git diagnostics, bound returned command output, enforce per-command
timeouts and existing whole-plugin process deadline. The operator must
verify the actual TLS trust, egress restrictions, Git installation and
remote protocol behavior; Git subprocesses share the runner's execution
trust boundary.

The application independently verifies actual detached HEAD, commit type,
object format, clean worktree and regular-file/directory-only source before
yielding the workspace. Reject symlinks and special objects; no submodule
content is populated. Remove sibling Git metadata and home before yielding.
On failure and normal or exceptional context exit, clean the entire owned
attempt directory; cleanup failure is operational failure. A verified
checkout is not a claim of byte-identical archive semantics (Git attributes
may affect worktree materialization), full submodule/LFS content, or a
durable capability. Current scanner eligibility, read-only source mount,
resource confinement, no forge credentials and control-plane isolation
remain mandatory separately under ADR-029.

## Considered Alternatives

- Clone or check out the latest default branch: rejected because source
  provenance would silently change after inventory.
- Fetch all refs on an unavailable object: rejected because that broadens
  retrieval and can conceal unavailable exact revisions.
- Put tokens in remote URLs, command-line config or persistent helpers:
  rejected because these can expose credentials through logs and metadata.
- Leave Git metadata in scanner-facing source: rejected because the
  scanner does not need checkout control state or credentials.
- Allow arbitrary worktree links or recurse into submodules: deferred
  until independently reviewed containment and authorization exist.

## Consequences

Exact source retrieval is bounded and vendor-neutral at the core.
Servers refusing direct object fetch, unsupported object formats,
symlink-containing source and unpopulated submodules limit MVP coverage.
Git's actual materialization, egress and resource use require trusted
runtime containment; command output bounds do not bound disk usage.
The private workspace contract assumes a protected local parent, no
concurrent untrusted same-UID writer and trusted plugin/Git execution.
The lifecycle check does not fence in-flight remote work. Offline local
Git fixtures and synthetic invocation checks do not prove live forge
compatibility, scanner isolation or remote least privilege.

## Compatibility and Migration

No wire, deployment or registry schema changes. Reference manifests now
advertise checkout and require Git; update manifests and executables
together. Operators must provision the private scratch root and trusted
Git installation. Git version/object-format and live HTTPS compatibility
must be established before operational acceptance.

## Open Questions and Follow-Ups

- Verify authorized GitHub.com and representative Gitea exact-object fetch,
  actual token permissions and deployed Git version.
- Verify scanner mount/credential isolation and workspace constraints in
  the scanner integration and POC B/E.
- Integrate durable source provenance and run outcomes separately.

## References

- [Git fetch](https://git-scm.com/docs/git-fetch)
- [Git init](https://git-scm.com/docs/git-init)
- [Git checkout](https://git-scm.com/docs/git-checkout)
- [Git configuration](https://git-scm.com/docs/git-config)

## Related Decisions

- [ADR-020](ADR-020-establish-immutable-scan-generations-manifests-and-provenance.md)
- [ADR-028](ADR-028-abstract-credential-resolution-and-enforce-least-privilege.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-044](ADR-044-establish-forge-discovery-and-checkout-contracts.md)
- [ADR-074](ADR-074-establish-current-project-work-eligibility-guard.md)
- [ADR-083](ADR-083-select-current-authorized-checkout-access-deterministically.md)
