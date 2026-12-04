# ADR-095: Establish MegaLinter Instance Configuration and Central YAML

Date: 2026-12-04

## Status

Accepted

## Context

Task #154 defines the initial reference MegaLinter instance schema before
image resolution (#155), the executable adapter (#152) and bounded worker
policy (#164). ADR-089 introduced preliminary preflight validation.
ADR-053 resolves generic execution overrides but does not permit
project or runtime replacement of operator-owned integration settings.
ADR-029 requires central read-only scanner policy and isolation from
untrusted repository configuration. Actual image behavior and isolation
remain unverified pending POC B.

## Decision Drivers

- Preserve the existing image/tag/central path declaration.
- Support reviewed digest-pinned images without ambiguous selectors.
- Express a conservative bounded isolation policy without arbitrary
  container arguments, host mounts or credentials.
- Reuse the authoritative execution limit precedence and common
  phase-local central path observation.
- Keep configuration validation separate from runtime identity and
  enforcement.

## Decision

Define a closed reference MegaLinter configuration object with required
image and config_path and exactly one tag or digest. Image is an
untagged repository name using a conservative lowercase component
grammar and optional explicit registry port. It contains no scheme,
embedded tag, digest, whitespace or shell arguments. Tags use bounded
container-tag syntax and latest is rejected; other tags remain mutable
and require review. Digests are explicit nonzero sha256: followed by
64 lowercase hexadecimal digits. Do not infer a runtime digest from a
tag or assume registry availability. Actual immutable runtime identity,
checksum and version resolution remain #155.

Optional network, mounts and resources fields have explicit conservative
defaults for compatibility with ADR-089 declarations. Network none is
the only supported initial selection. Actual isolation must be enforced
by the later runtime adapter and demonstrated under POC B. Controlled
analyzer egress or cache access may require a new reviewed policy; do
not silently enable it when an analyzer fails offline.

The fixed mount role mapping is source read-only, configuration read-only
and reports read-write. No arbitrary host or container path, extra
mount, Docker socket, privileged mode, environment injection or
repository-local configuration setting is supported. The trusted
execution adapter selects the actual isolated workspace and mount
destinations. Configuration describes requested policy, not enforced
container behavior.

Resources is an optional complete object with cpu_count (1-64),
memory_mib (128-262144) and pids_limit (32-4096). Default to 2 CPUs,
4096 MiB and 256 processes. These are conservative initial declared
limits, not measured optimal values or a guarantee that MegaLinter
will complete. Workers and timeout_seconds remain generic instance
execution fields, resolved according to ADR-053 (1-256 workers and
1-86400 seconds). Do not duplicate them in the integration-specific
object or allow arbitrary project overrides to image or central YAML.
The selected implementation is independently mapped by trusted
composition, and an enabled scanner instance must declare scan.

Use a shared local central YAML observation for preflight and typed
scanner selection. The path must be a literal absolute canonical
nonempty .yaml or .yml path, outside persistent storage, workspace
and declared excluded roots. Reject lexical traversal, symlink paths,
hard-linked or nonregular files, empty files, group/other write access,
special mode bits and unreadable files. Open a readable descriptor
with no final-link following and compare local metadata before closing.
Do not read, interpret or rewrite YAML contents. The operator must
protect ancestors and maintain stable publication; these checks do
not eliminate races or prove container mount visibility. Repository
configuration is neither read nor selected by this boundary. The
runtime adapter must independently prevent repository-local policy
override; that empirical behavior is not established here.

Provide a pure metadata parser and validator, immutable typed effective
policy, and explicit selection against an already resolved
EffectiveConfiguration and independently selected instance/plugin ID.
The generic deployment schema continues to delegate nonempty
integration validation; reference preflight uses the new validator
instead of its preliminary shape. Keep vendor defaults in the typed
policy, not by rewriting the deployment or project snapshot. No image
inspection, Docker invocation, YAML parsing, network access, secret
lookup or scanner execution occurs.

## Considered Alternatives

- Accept arbitrary container arguments or arbitrary mounts: rejected
  because unreviewed settings could bypass ADR-029 isolation.
- Duplicate worker and timeout fields inside the vendor object:
  rejected because that would introduce conflicting override semantics.
- Require every new field immediately: rejected to preserve the
  preliminary image/tag/config_path declaration.
- Enable unrestricted network for analyzer databases: rejected
  pending representative scanner evidence and reviewed egress policy.
- Parse repository-local configuration or resolve YAML relative to
  source: rejected because operator policy is authoritative.

## Consequences

The initial reference adapter receives a bounded, typed and reviewable
candidate policy. Offline scanning may not support every analyzer,
and the initial resource defaults may require adjustment. No scanner
version or actual image compatibility is established. An authorized
POC must demonstrate exact execution, central policy precedence,
resource enforcement, network and mount isolation. Image resolution
and configuration hashing remain separate.

## Compatibility and Migration

Existing explicit reviewed-tag image/config_path objects remain valid
and receive conservative typed defaults. Previously accepted loose
image syntax or latest tags now fail closed. No deployment schema
version or persisted state migration is introduced. No new runtime
dependency is required.

## Open Questions and Follow-Ups

- #155 establishes actual image digest and central configuration checksum.
- #152 and #164 implement runtime invocation and enforced resource policy.
- #161 and POC B establish actual MegaLinter behavior and isolation,
  including the need for controlled analyzer egress.

## Related Decisions

- [ADR-011](ADR-011-establish-scanner-artifact-and-consumer-capability-contracts.md)
- [ADR-017](ADR-017-use-layered-declarative-json-configuration.md)
- [ADR-029](ADR-029-isolate-untrusted-source-analysis-from-trusted-orchestration.md)
- [ADR-036](ADR-036-establish-external-tool-and-dependency-version-management.md)
- [ADR-046](ADR-046-establish-version-one-deployment-configuration-schema.md)
- [ADR-053](ADR-053-establish-layered-configuration-resolution.md)
- [ADR-088](ADR-088-establish-phase-local-registry-and-connectivity-preflight.md)
- [ADR-089](ADR-089-establish-preflight-cli-and-independent-operator-authority.md)
